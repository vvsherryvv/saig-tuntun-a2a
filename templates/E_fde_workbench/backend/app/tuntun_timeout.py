"""Unaccepted invitations expire on the server, independently of the UI and LLM."""

from typing import Any
import asyncio
from contextlib import asynccontextmanager
import logging
import sqlite3

from fastapi import HTTPException
from .db import utc_now_iso
from .tuntun_engine import reconcile_escrow

WAIT_SECONDS = 30
WAIT_RULE = (
    f"从首次确认冻结积分并发出邀约起，满 {WAIT_SECONDS} 秒仍无人接单，"
    "系统自动全额退回可用余额，无需申请。扩圈不重新计时，已接单不适用此规则。"
)
TIMEOUT_NOTE = f"首次邀约后满 {WAIT_SECONDS} 秒无人接单，托管积分已全额原路退回。"

# Confirmation writes FREEZE and all first-round offers atomically at the same
# instant. Neither draft creation nor subsequent rounds change this timestamp.
DEADLINE = "strftime('%Y-%m-%dT%H:%M:%SZ', MIN(l.created_at), ?)"
OFFSET = f"+{WAIT_SECONDS} seconds"


def deadline(conn, oid):
    return conn.execute(
        f"SELECT {DEADLINE} FROM escrow_ledger l WHERE order_id=? AND tx_type='FREEZE'",
        (OFFSET, oid),
    ).fetchone()[0]


def expire_locked(conn, oid, now=None):
    """Recheck after obtaining the SQLite write lock. Never settle accepted orders."""
    if not conn.in_transaction:
        raise RuntimeError("Expiration requires an active write transaction")
    row = conn.execute(
        """SELECT id FROM help_orders WHERE id=? AND is_historical=0
        AND status='negotiating' AND helper_id IS NULL AND helper_confirm_accept=0""",
        (oid,),
    ).fetchone()
    due = deadline(conn, oid) if row else None
    if due and due <= (now or utc_now_iso()):
        refund(conn, oid, note=TIMEOUT_NOTE)
        conn.execute(
            "UPDATE a2a_messages SET human_decision='expired' WHERE order_id=? AND msg_type='task.offer' AND human_decision='pending'",
            (oid,),
        )
        return True
    return False


def reject_late_action(conn, oid):
    if expire_locked(conn, oid):
        # The request will fail with 409. Commit the due refund before the
        # request context rolls back, and before any other mutation occurs.
        conn.commit()
        raise HTTPException(409, TIMEOUT_NOTE)


def sweep(db):
    with db.connect() as conn:
        due = conn.execute(
            f"""SELECT o.id FROM help_orders o JOIN escrow_ledger l ON o.id=l.order_id
            WHERE o.status='negotiating' AND o.is_historical=0 AND l.tx_type='FREEZE'
              AND o.helper_id IS NULL AND o.helper_confirm_accept=0
            GROUP BY o.id HAVING {DEADLINE} <= ?""",
            (OFFSET, utc_now_iso()),
        ).fetchall()
    for row in due:
        try:
            with db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                expire_locked(conn, row[0])
        except Exception:
            logging.exception("Unable to settle overdue invitation %s", row[0])


def timeout_lifespan(db, enabled):
    @asynccontextmanager
    async def lifespan(app):
        if not enabled:
            yield
            return
        await asyncio.to_thread(sweep, db)
        stop = asyncio.Event()

        async def monitor():
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), timeout=1)
                except asyncio.TimeoutError:
                    try:
                        await asyncio.to_thread(sweep, db)
                    except Exception:
                        logging.exception("Invitation timeout scan failed")

        worker = asyncio.create_task(monitor())
        try:
            yield
        finally:
            stop.set()
            await worker

    return lifespan


def refund(
    conn: sqlite3.Connection, order_id: int, *, note="超时退回虚拟积分"
) -> dict[str, Any]:
    o = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
    if not o:
        raise HTTPException(status_code=404, detail="互助单不存在")
    if o["status"] not in ("negotiating", "frozen"):
        raise HTTPException(status_code=400, detail="当前状态不可触发超时退款")
    req = conn.execute(
        "SELECT * FROM students WHERE id=?", (o["requester_id"],)
    ).fetchone()
    amt = float(o["reward_points"])
    now_iso = utc_now_iso()
    conn.execute(
        "UPDATE students SET balance_frozen = balance_frozen - ?, balance_available = balance_available + ? WHERE id=?",
        (amt, amt, req["id"]),
    )
    conn.execute(
        "UPDATE help_orders SET status='expired_refunded', resolution_note=?, updated_at=? WHERE id=?",
        (note, now_iso, order_id),
    )
    conn.execute(
        """
        INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
        VALUES (?, ?, 'REFUND_TIMEOUT', 'ESCROW_POOL', ?, ?, ?, ?)
        """,
        (order_id, o["code"], req["code"], amt, f"{note} {amt:g} 积分", now_iso),
    )
    recon = reconcile_escrow(conn)
    return {"order_id": order_id, "status": "expired_refunded", "reconciliation": recon}
