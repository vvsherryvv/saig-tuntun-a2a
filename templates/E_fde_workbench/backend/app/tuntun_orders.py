"""Owner-scoped local order queries and pending-card operations."""
from backend.app.tuntun_timeout import WAIT_RULE

import json
import re

from fastapi import HTTPException

from backend.app.db import utc_now_iso
from backend.app.tuntun_card import public_fields
from backend.app.tuntun_engine import make_msg_id, match_top_candidates, parse_task_card
from backend.app.tuntun_intent import parcel_policy, PARCEL_REPLIES
from backend.app.tuntun_kb import version_of

PENDING = "awaiting_owner_confirm"
ACTIVE = (PENDING, "negotiating", "frozen", "disputed")
STATUS = {
    PENDING: "待确认，尚未托管",
    "negotiating": "正在协商，积分已托管。" + WAIT_RULE,
    "frozen": "已接单",
    "released": "已完成",
    "cancelled": "已取消，未托管",
    "disputed": "争议复核中",
    "expired_refunded": "超时已退回",
    "resolved_refund": "仲裁已退回",
    "resolved_release": "仲裁已放款",
    "resolved_split": "仲裁已拆分",
}


def draft_version(row):
    return version_of(
        [
            row[k]
            for k in (
                "id",
                "requester_id",
                "status",
                "item_desc",
                "reward_points",
                "pickup_loc",
                "dropoff_loc",
                "deadline_text",
            )
        ]
    )


def select_order(conn, uid, *, oid=None, code=None):
    if not oid and not code:
        return None
    return conn.execute(
        """SELECT * FROM help_orders WHERE requester_id=? AND is_historical=0
                           AND (? IS NULL OR id=?) AND (? IS NULL OR code=?)""",
        (uid, oid, oid, code, code),
    ).fetchone()


def delivery_status(conn, row):
    if row["status"] == "frozen":
        events = conn.execute(
            """SELECT msg_type,payload_json FROM a2a_messages WHERE order_id=?
                               AND msg_type IN ('task.arrived','task.location_update') ORDER BY id DESC""",
            (row["id"],),
        ).fetchall()
        if any(event["msg_type"] == "task.arrived" for event in events):
            return "已送达，等待确认收货"
        if events:
            stage = json.loads(events[0]["payload_json"]).get("stage")
            return {"picked_up": "已取货", "en_route": "配送途中"}.get(stage, "已接单")
    return STATUS.get(row["status"], "状态待核对")


def order_progress(conn, uid, text, oid, code):
    if oid or code:
        row = select_order(conn, uid, oid=oid, code=code)
        rows = [row] if row else []
    else:
        column = "helper_id" if "接的单" in text else "requester_id"
        sql = f"SELECT * FROM help_orders WHERE {column}=? AND is_historical=0"
        params = [uid]
        if re.search("进行中|历史|已结束", text):
            sql += " AND status " + ("IN" if "进行中" in text else "NOT IN") + " (?,?,?,?)"
            params.extend(ACTIVE)
        named = conn.execute(
            sql + " AND item_desc <> '' AND instr(?, item_desc)>0 ORDER BY id DESC LIMIT 5",
            [*params, text],
        ).fetchall()
        rows = named or conn.execute(sql + " ORDER BY id DESC LIMIT 5", params).fetchall()
    lines = []
    for row in rows:
        helper = ""
        if row["helper_id"]:
            st = conn.execute("SELECT * FROM students WHERE id=?", (row["helper_id"],)).fetchone()
            if st and "nickname" in public_fields(st):
                helper = " · 接单人 " + st["nickname"]
        lines.append(
            f"{row['code']} · {row['item_desc']} · {row['reward_points']:g} 积分 · {delivery_status(conn, row)}{helper}"
        )
    return "\n".join(lines) or "未找到你名下的对应订单。"


def preview(conn, student, text, *, category="", expand=False, explain=False, index=0):
    dest = student["building"]
    if re.search("快递|包裹|外卖|带饭|咖啡|奶茶|打印|充电宝|借书|带份", text):
        card = parse_task_card(text, dest)
        issue = parcel_policy(text, card["category"], card["item_desc"], card["dropoff_loc"])
        if issue and issue != "ownership_unknown":
            return {
                "kind": "privacy_blocked",
                "reply": PARCEL_REPLIES[issue],
            }
        category, dest = card["category"], card["dropoff_loc"]
    rows = match_top_candidates(conn, student, category, dest, limit=3)
    if expand:
        rows = match_top_candidates(conn, student, category, dest, limit=3,
                                    exclude_ids={row["student_id"] for row in rows})
    lines = []
    for i, row in enumerate(rows, 1):
        helper = conn.execute("SELECT * FROM students WHERE id=?", (row["student_id"],)).fetchone()
        name = helper["nickname"] if "nickname" in public_fields(helper) else f"候选同学 {i}"
        reason = "愿意接这类互助" if category in json.loads(helper["willing_tags_json"]) else "在线且愿意帮忙"
        parts = row["breakdown"]
        lines.append(f"{i}. {name} · {reason} · 综合 {row['score']:g} 分"
                     f"（距离 {parts['distance']:g}，空闲 {parts['schedule']:g}，"
                     f"意愿 {parts['willingness']:g}，信用 {parts['credit']:g}）")
    if index and not explain:
        lines = [lines[index-1]] if 1 <= index <= len(lines) else ["当前候选名单没有这一位同学。"]
    if explain and len(rows)>1:
        first, second = rows[:2]
        gap = first["score"] - second["score"]
        if gap:
            weights = {"distance":("距离",.35),"schedule":("空闲",.30),"willingness":("意愿",.20),"credit":("信用",.15)}
            best = max(weights,key=lambda k: (first["breakdown"][k]-second["breakdown"][k])*weights[k][1])
            lines.insert(0,f"首位领先第二位 {gap:g} 分，贡献差距最大的是{weights[best][0]}。")
        else:
            reason = "模拟距离更近" if first["distance_m"]!=second["distance_m"] else "距离相同，按同学编号升序"
            lines.insert(0,f"前两位同分。首位排在前面的原因是{reason}。")
    return {
        "kind": "chat",
        "context": {"kind": "topic", "topic": "expand" if expand else "match", "category": category},
        "_ai_generated": True,
        "reply": ("若首轮全拒绝，排除首轮后再选至多 3 位。以下为模拟第二轮。\n" if expand else "")
                 + "按距离 35%、空闲 30%、意愿 20%、信用 15% 加权降序，同分先看距离再看编号。\n"
                 + "附近顺路预览（按本人楼栋估算，未派单、未扣分）\n" + ("\n".join(lines) or "暂无合适的同学。"),
    }


def cancel_pending(conn, uid, oid, version=None):
    row = select_order(conn, uid, oid=oid)
    if not row:
        raise HTTPException(404, "未找到你名下的订单。")
    if row["status"] == "cancelled":
        return False
    if version is not None and version != draft_version(row):
        raise HTTPException(409, "草稿已变化，未取消，请重新核对。")
    now = utc_now_iso()
    result = conn.execute(
        """UPDATE help_orders SET status='cancelled',updated_at=?,candidate_ids_json='[]'
                           WHERE id=? AND requester_id=? AND is_historical=0 AND status='awaiting_owner_confirm'""",
        (now, oid, uid),
    )
    if result.rowcount != 1:
        raise HTTPException(409, "只能取消待确认心愿单，已托管的订单请查询售后。")
    conn.execute(
        """UPDATE a2a_messages SET human_decision='rejected'
                    WHERE order_id=? AND msg_type='human.approval_request' AND human_decision='pending'""",
        (oid,),
    )
    conn.execute(
        """INSERT INTO a2a_messages(order_id,msg_id,msg_type,from_agent,to_agent,round_no,summary,
                    payload_json,human_gate_required,human_decision,created_at)
                    VALUES (?,?,'human.approval_response','主人','豚豚',1,'主人已取消，未托管积分。',
                    '{"approved":false,"reason":"owner_cancelled"}',1,'rejected',?)""",
        (oid, make_msg_id(), now),
    )
    return True


def edit_dropoff(conn, student, row, dest):
    if row["status"] != PENDING:
        raise HTTPException(409, "只能修改待确认的心愿单。")
    if not re.fullmatch(
        r"[\u4e00-\u9fffA-Za-z0-9]{0,20}(?:入口|门口|广场|前台|北门|南门|东门|西门|大厅|楼下|图书馆|栋|号楼)", dest
    ) or re.search(r"\d{3}|宿舍门口|寝室门口|室|门牌|宿舍内|然后|公开|取消|退款|拉黑", dest):
        raise HTTPException(400, "请指定楼下、大厅或校门等公共交接点。")
    if dest.endswith(("栋", "号楼")):
        dest += "楼下"
    issue = parcel_policy(
        row["raw_prompt"],
        row["category"],
        row["item_desc"],
        " ".join((row["pickup_loc"], dest, row["deadline_text"])),
    )
    if issue:
        raise HTTPException(400, PARCEL_REPLIES[issue])
    candidates = match_top_candidates(conn, student, row["category"], dest)
    conn.execute(
        "UPDATE help_orders SET dropoff_loc=?,candidate_ids_json=?,updated_at=? WHERE id=? AND requester_id=? AND status=?",
        (
            dest,
            json.dumps([c["student_id"] for c in candidates]),
            utc_now_iso(),
            row["id"],
            student["id"],
            PENDING,
        ),
    )
    for m in conn.execute(
        "SELECT id,summary,payload_json FROM a2a_messages WHERE order_id=? AND msg_type IN ('task.request','human.approval_request')",
        (row["id"],),
    ):
        payload = json.loads(m["payload_json"])
        payload["dropoff_public"] = dest
        conn.execute(
            "UPDATE a2a_messages SET summary=?,payload_json=? WHERE id=?",
            (m["summary"].replace(row["dropoff_loc"], dest), json.dumps(payload, ensure_ascii=False), m["id"]),
        )
