"""Owner-only support routing. The model never selects the order or amount."""
from backend.app.tuntun_timeout import WAIT_RULE, expire_locked

import re
from datetime import datetime, timedelta, timezone

from backend.app.db import utc_now_iso


def expired(order):
    start = datetime.fromisoformat(order["created_at"]).astimezone(timezone(timedelta(hours=8)))
    deadline = order["deadline_text"].strip()
    if deadline == "半小时内":
        due = start + timedelta(minutes=30)
    elif m := re.fullmatch(r"(\d+)(小时|分钟)内", deadline):
        due = start + timedelta(minutes=int(m[1]) * (60 if m[2] == "小时" else 1))
    elif m := re.fullmatch(r"(?:今天)?([01]?\d|2[0-3])[:：]([0-5]\d)前?", deadline):
        due = start.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
        if due <= start:
            return False
    else:
        return False
    return datetime.now(timezone.utc) >= due


def support(conn, uid, text, intent, order_id, refund, dispute):
    conn.execute("BEGIN IMMEDIATE")
    rows = conn.execute(
        "SELECT * FROM help_orders WHERE requester_id=? AND is_historical=0 ORDER BY id DESC", (uid,)
    ).fetchall()
    code = re.search(r"TT-\d+-\d+", text.upper())
    active = [r for r in rows if r["status"] in ("negotiating", "frozen")]

    def answer(message, row=None):
        return {
            "kind": "support",
            "reply": message,
            "badge": "人工复核" if intent == "human" else "积分售后",
            "order_id": row["id"] if row else None,
        }

    if code and order_id is not None and not any(r["id"] == order_id and r["code"] == code[0] for r in rows):
        return answer("订单编号不一致，请核对。")
    if code or order_id is not None:
        order = next((r for r in rows if (r["code"] == code[0] if code else r["id"] == order_id)), None)
        if not order:
            return answer("未找到你名下的这笔订单，请核对订单号。")
    elif len(active) > 1 and intent != "human":
        return answer("有多笔托管订单，请带上订单号再申请退款，例如「" + active[0]["code"] + " 申请退款」。")
    else:
        order = active[0] if len(active) == 1 else rows[0] if rows and not active else None

    if order and order["status"] == "cancelled":
        return answer(f"订单 {order['code']} 已取消，未托管积分，无需退款。", order)
    if intent == "human":
        oid = order["id"] if order else None
        if order and order["status"] == "frozen":
            dispute(conn, oid, "发起方通过聊天申请人工复核")
        ticket = conn.execute(
            "SELECT id FROM support_tickets WHERE requester_id=? AND order_id IS ? AND status='pending'",
            (uid, oid),
        ).fetchone()
        tid = (
            ticket[0]
            if ticket
            else conn.execute(
                "INSERT INTO support_tickets(requester_id,order_id,created_at) VALUES(?,?,?)",
                (uid, oid, utc_now_iso()),
            ).lastrowid
        )
        detail = f"关联订单 {order['code']}。" if order else ""
        if order and order["status"] in ("frozen", "disputed"):
            detail += "积分继续托管，等待仲裁。"
        result = answer(f"工单 #{tid} 已进入平台人工复核队列。{detail}目前还没有客服接入。", order)
        if not ticket or order and order["status"] == "frozen":
            result["state_changed"] = ["orders", "wallet"]
        return result
    if not order:
        return answer("当前没有可查询的互助订单，未扣除积分。")
    status, oid = order["status"], order["id"]
    prefix = f"订单 {order['code']} "
    amount = f"{order['reward_points']:g}"
    if status in ("expired_refunded", "resolved_refund"):
        return answer(prefix + f"已退回 {amount} 积分到可用余额，无需重复申请。", order)
    if status == "awaiting_owner_confirm":
        return answer(prefix + "还未托管积分，无需退款。", order)
    if status == "disputed":
        return answer(prefix + "正在人工复核，积分仍在托管中。", order)
    if status not in ("negotiating", "frozen"):
        return answer(prefix + "已结算。如对结果有疑问，请回复「转人工」。", order)
    if status == "negotiating":
        if expire_locked(conn, oid):
            return dict(answer(prefix + f"无人接单，{amount} 积分已原路退回可用余额。", order),
                        state_changed=["orders","wallet"])
        return answer(prefix + f"仍托管 {amount} 积分。" + WAIT_RULE,order)
    if intent == "refund" and expired(order):
        arrived = conn.execute(
            "SELECT 1 FROM a2a_messages WHERE order_id=? AND msg_type='task.arrived'", (oid,)
        ).fetchone()
        if not arrived:
            refund(conn, oid)
            return dict(
                answer(prefix + f"已超时，{amount} 积分已原路退回可用余额。", order),
                state_changed=["orders", "wallet"],
            )
        return answer(prefix + "已有到达记录，无法自动退款。如未收到，请回复「转人工」。", order)
    return answer(
        prefix
        + f"仍托管 {amount} 积分，约定时间为「{order['deadline_text']}」。尚未核实超时，可回复「转人工」申请复核。",
        order,
    )
