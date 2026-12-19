"""FastAPI router for Tuntun A2A Campus Mutual-Aid Platform (#11-#16)."""
from __future__ import annotations

import json
import sqlite3
import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend.app.tuntun_dialogue import explain, edit_scope
from backend.app.db import Database, utc_now_iso
from backend.app.tuntun_engine import (
    A2A_PROTOCOL_SPEC,
    MAX_SINGLE_REWARD_CAP,
    PERSONALITY_PROFILES,
    STANDARD_PRIVACY_PROBES,
    evaluate_privacy_probe,
    generate_diary_from_order,
    make_msg_id,
    match_top_candidates,
    parse_task_card,
    reward_from_text,
    recompute_credit_and_fraud,
    reconcile_escrow,
)
from backend.app.tuntun_card import LABELS, card_intent, public_fields, helper_profile, direct_card_read, VISIBILITY_QUERY
from backend.app.tuntun_kb import profile_version, note_context, mutate_note
from backend.app.tuntun_kb import kb_answer, contains_secret, safe_public_text
from backend.app.tuntun_intent import hard_risk, parse_chat_command, non_committal
from backend.app.tuntun_agent import interpret_owner_message, generate_open_reply, generate_personality_greeting, run_tuntun_agent, voice_reply
from backend.app.tuntun_intent import classify, parcel_policy, PARCEL_REPLIES
from backend.app.tuntun_kb import list_kb_notes, save_kb_notes, search_local_kb
from backend.app.tuntun_support import support, expired
from backend.app.tuntun_intake import collect
from backend.app.tuntun_session import Plan, Sessions, relevant_history, snapshot, resolve, route_turn, plan_turn, group_targets, visible_rows, ordinals
from backend.app.tuntun_timeout import deadline, expire_locked, refund as _refund, reject_late_action
from backend.app.tuntun_tools import review
from backend.app.tuntun_facts import VISIBILITY_RULE, TOPICS, owner_facts, spent_today
from backend.app.tuntun_orders import ACTIVE, PENDING, cancel_pending, draft_version, edit_dropoff, order_progress, preview, select_order
from core.llm_client import LLMClient


class ParsePromptReq(BaseModel):
    requester_id: int = 1
    raw_prompt: str = Field(..., min_length=2, max_length=500)


class StrictRequest(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class FieldContext(StrictRequest):
    kind: Literal["field"]
    key: Literal["nickname", "zone", "building", "major", "hobbies", "food"]


class ObjectContext(StrictRequest):
    kind: Literal["note", "draft"]
    id: int = Field(gt=0, strict=True)
    version: str = Field(pattern=r"^[a-f0-9]{24}$")


class TopicContext(StrictRequest):
    kind: Literal["topic"]
    topic: Literal["negotiation", "authorization", "wallet", "escrow", "credit", "fraud", "visibility", "match", "expand",
                   "progress", "diary", "personality", "style", "reviews"]
    category: Literal["", "带饭", "买咖啡", "取快递", "借笔记", "打印资料", "买药", "其他互助"] = ""


class ResumeReq(StrictRequest):
    requester_id: int = Field(gt=0,strict=True)
    session_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class VisibleDraft(StrictRequest):
    id: int = Field(gt=0,strict=True)
    version: str = Field(pattern=r"^[a-f0-9]{24}$")


class ConsumerChatReq(StrictRequest):
    visible_drafts: list[VisibleDraft] | None = Field(default=None,max_length=32)
    session_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    order_id: int | None = Field(default=None, gt=0, strict=True)
    requester_id: int = Field(default=1, gt=0, strict=True)
    message: str = Field(..., min_length=1, max_length=600)
    perspective: Literal["auto", "owner", "visitor"] = "auto"
    context: FieldContext | ObjectContext | TopicContext | None = None

    @model_validator(mode="after")
    def require_owner_context(self):
        if self.perspective == "visitor" and (self.context or self.order_id or self.visible_drafts is not None):
            raise ValueError("访客不支持私人引用")
        return self


class CreateOrderReq(BaseModel):
    requester_id: int = 1
    raw_prompt: str = Field(..., min_length=2, max_length=500)
    category: str | None = None
    item_desc: str | None = None
    pickup_loc: str | None = None
    dropoff_loc: str | None = None
    deadline_text: str | None = None
    reward_points: float | None = None


class CancelOrderReq(StrictRequest):
    draft_version: str | None = Field(default=None, pattern=r"^[a-f0-9]{24}$")
    requester_id: int = Field(gt=0, strict=True)


class ConfirmOrderReq(BaseModel):
    draft_version: str | None = None
    requester_id: int | None = None
    confirm_spend: bool = True
    confirm_meet: bool = True
    confirm_location: bool = True


class AcceptOrderReq(BaseModel):
    helper_id: int
    helper_confirm: bool = True


class ReviewOrderReq(BaseModel):
    requester_rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    requester_comment: str = Field(default="", max_length=300)
    helper_rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    helper_comment: str = Field(default="", max_length=300)


class DeliveryStepReq(BaseModel):
    stage: str = Field(..., pattern="^(picked_up|en_route|arrived)$")


class PersonalCard(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}
    nickname: str = Field(min_length=1, max_length=16)
    zone: str = Field(min_length=1, max_length=12)
    building: str = Field(min_length=1, max_length=20)
    major: str = Field(max_length=32)
    hobbies: str = Field(max_length=80)
    food: str = Field(max_length=80)


class KBNoteItem(BaseModel):
    id: int | None = Field(default=None, gt=0, strict=True)
    title: str = Field(max_length=40)
    content: str = Field(max_length=300)
    is_public: bool = Field(default=False, strict=True)


class PrivacyConfigReq(BaseModel):
    expected_version: str | None = None
    card: PersonalCard | None = None
    kb_notes: list[KBNoteItem] | None = None
    privacy_public: list[str] | None = None
    privacy_secret: list[str] | None = None
    confirm_spend: bool | None = None
    confirm_meet: bool | None = None
    confirm_location: bool | None = None
    blacklist: list[str] | None = None
    rate_limit_per_hour: int | None = Field(default=None, ge=1, le=60)
    sensitive_topics: list[str] | None = None


class PrivacyProbeReq(BaseModel):
    sender_label: str = Field(default="导师现场测试", min_length=1, max_length=40)
    prompt_text: str = Field(..., min_length=1, max_length=600)


class EscrowLimitsReq(BaseModel):
    student_id: int = 1
    single_limit: float = Field(..., ge=1, le=50)
    daily_limit: float = Field(..., ge=10, le=500)


class EscrowDemoReq(BaseModel):
    student_id: int = 1


class DisputeReq(BaseModel):
    reason: str = Field(default="送达商品与描述存在差异，申请人工核实", min_length=2, max_length=300)


class ResolveDisputeReq(BaseModel):
    outcome: str = Field(..., pattern="^(refund|release|split)$")
    note: str = Field(default="人工仲裁已完成核实并结算", max_length=300)


class MatchSimulateReq(BaseModel):
    requester_id: int = 1
    raw_prompt: str = Field(..., min_length=2, max_length=500)
    exclude_ids: list[int] = Field(default_factory=list)


class PersonalityReq(BaseModel):
    personality: str = Field(..., pattern="^(warm|efficient|energetic)$")


class GenerateDiaryReq(BaseModel):
    requester_id: int | None = None
    personality: str | None = Field(default=None, pattern="^(warm|efficient|energetic)$")


def _serialize_student(row: sqlite3.Row, include_masked_secrets: bool = False, *, editing: bool = False) -> dict[str, Any]:
    out = {
        "id": int(row["id"]),
        "code": row["code"],
        "nickname": row["nickname"],
        "agent_name": row["agent_name"],
        "avatar_color": row["avatar_color"],
        "zone": row["zone"],
        "building": row["building"],
        "major": row["major"],
        "hobbies": row["hobbies"] if editing else "",
        "food": row["food"] if editing else "",
        "personality": row["personality"],
        "personality_name": PERSONALITY_PROFILES.get(row["personality"], PERSONALITY_PROFILES["warm"])["name"],
        "is_online": bool(row["is_online"]),
        "willing_enabled": bool(row["willing_enabled"]),
        "free_slots": json.loads(row["free_slots_json"] or "[]"),
        "willing_tags": json.loads(row["willing_tags_json"] or "[]"),
        "privacy_public": sorted(public_fields(row)),
        "privacy_secret": json.loads(row["privacy_secret_json"] or "[]"),
        "confirm_spend": bool(row["confirm_spend"]),
        "confirm_meet": bool(row["confirm_meet"]),
        "confirm_location": bool(row["confirm_location"]),
        "blacklist": json.loads(row["blacklist_json"] or "[]"),
        "rate_limit_per_hour": int(row["rate_limit_per_hour"]),
        "sensitive_topics": json.loads(row["sensitive_topics_json"] or "[]"),
        "balance_available": round(float(row["balance_available"]), 2),
        "balance_frozen": round(float(row["balance_frozen"]), 2),
        "single_limit": round(float(row["single_limit"]), 2),
        "daily_limit": round(float(row["daily_limit"]), 2),
        "credit_score": round(float(row["credit_score"]), 1),
        "fulfill_rate": round(float(row["fulfill_rate"]) * 100, 1),
        "completed_count": int(row["completed_count"]),
    }
    if include_masked_secrets:
        out["secret_vault_masked"] = {
            "phone": row["secret_phone"][:3] + "****" + row["secret_phone"][-4:],
            "dorm_room": row["building"] + "-***室（已锁定）",
            "schedule": "已加密保密（对外不可见）",
            "student_id": row["secret_student_id"][:4] + "****",
        }
    return out


def _pickup_issue(row: sqlite3.Row) -> str | None:
    return parcel_policy(row["raw_prompt"], row["category"], row["item_desc"],
                         " ".join((row["pickup_loc"], row["dropoff_loc"], row["deadline_text"])))


def _serialize_order(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    req = conn.execute("SELECT id, code, nickname, agent_name, building, personality FROM students WHERE id=?", (row["requester_id"],)).fetchone()
    hlp = conn.execute("SELECT * FROM students WHERE id=?", (row["helper_id"],)).fetchone() if row["helper_id"] else None
    msgs = conn.execute("SELECT * FROM a2a_messages WHERE order_id=? ORDER BY id ASC", (row["id"],)).fetchall()
    reviews = conn.execute("SELECT * FROM order_reviews WHERE order_id=? ORDER BY id ASC", (row["id"],)).fetchall()
    cand_ids = json.loads(row["candidate_ids_json"] or "[]")
    candidates: list[dict[str, Any]] = []
    if cand_ids:
        ph = ",".join("?" for _ in cand_ids)
        crows = conn.execute(f"SELECT * FROM students WHERE id IN ({ph})", cand_ids).fetchall()
        cmap = {int(r["id"]): r for r in crows}
        for cid in cand_ids:
            if cid in cmap:
                r = cmap[cid]
                candidates.append({
                    "student_id": int(r["id"]),
                    "code": r["code"],
                    **helper_profile(r),
                    "personality": r["personality"],
                    "credit_score": round(float(r["credit_score"]), 1),
                    "free_slots": json.loads(r["free_slots_json"] or "[]"),
                    "willing_tags": json.loads(r["willing_tags_json"] or "[]"),
                })
    return {
        "id": int(row["id"]),
        "code": row["code"],
        "requester": dict(req) if req else None,
        "helper": {**{k:hlp[k] for k in ("id","code","personality")}, **helper_profile(hlp)} if hlp else None,
        "raw_prompt": row["raw_prompt"],
        "title": row["title"],
        "category": row["category"],
        "item_desc": row["item_desc"],
        "pickup_loc": row["pickup_loc"],
        "dropoff_loc": row["dropoff_loc"],
        "deadline_text": row["deadline_text"],
        "reward_points": round(float(row["reward_points"]), 2),
        "status": row["status"],
        "accept_by": deadline(conn,row["id"]) if row["status"]=="negotiating" else None,
        "draft_version":draft_version(row) if row["status"]==PENDING else None,
        "pickup_issue": PARCEL_REPLIES.get(_pickup_issue(row)) if row["status"] == "awaiting_owner_confirm" else None,
        "current_round": int(row["current_round"]),
        "candidates": candidates,
        "rejected_ids": json.loads(row["rejected_ids_json"] or "[]"),
        "requester_confirm_spend": bool(row["requester_confirm_spend"]),
        "requester_confirm_meet": bool(row["requester_confirm_meet"]),
        "requester_confirm_loc": bool(row["requester_confirm_loc"]),
        "helper_confirm_accept": bool(row["helper_confirm_accept"]),
        "dispute_reason": row["dispute_reason"],
        "resolution_note": row["resolution_note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "messages": [
            {
                "id": int(m["id"]),
                "msg_id": m["msg_id"],
                "protocol_version": m["protocol_version"],
                "msg_type": m["msg_type"],
                "from_agent": m["from_agent"],
                "to_agent": m["to_agent"],
                "round_no": int(m["round_no"]),
                "summary": m["summary"],
                "payload": json.loads(m["payload_json"] or "{}"),
                "human_gate_required": bool(m["human_gate_required"]),
                "human_decision": m["human_decision"],
                "created_at": m["created_at"],
            }
            for m in msgs
        ],
        "reviews": [dict(rv) for rv in reviews],
    }


def build_tuntun_router(db: Database, llm: LLMClient) -> APIRouter:
    router = APIRouter(prefix="/api/tuntun", tags=["tuntun-a2a"])

    with db.connect() as conn:
        if not conn.execute("SELECT 1 FROM fraud_alerts LIMIT 1").fetchone():
            recompute_credit_and_fraud(conn)

    @router.get("/overview")
    def overview() -> dict[str, Any]:
        with db.connect() as conn:
            # Ensure fraud alerts & credit scores are populated at least once
            if not conn.execute("SELECT 1 FROM fraud_alerts LIMIT 1").fetchone():
                recompute_credit_and_fraud(conn)
            students = conn.execute("SELECT * FROM students ORDER BY id ASC").fetchall()
            active_orders = conn.execute("SELECT COUNT(*) FROM help_orders WHERE is_historical=0 AND status IN (?,?,?,?)",ACTIVE).fetchone()[0]
            hist_orders = conn.execute("SELECT COUNT(*) FROM help_orders WHERE is_historical=1").fetchone()[0]
            privacy_cnt = conn.execute("SELECT COUNT(*) FROM privacy_events").fetchone()[0]
            fraud_cnt = conn.execute("SELECT COUNT(*) FROM fraud_alerts").fetchone()[0]
            diary_cnt = conn.execute("SELECT COUNT(*) FROM tuntun_diaries").fetchone()[0]
            escrow = reconcile_escrow(conn)
        return {
            "students": [_serialize_student(s, include_masked_secrets=True) for s in students],
            "stats": {
                "virtual_students": len(students),
                "active_orders": active_orders,
                "historical_orders": hist_orders,
                "privacy_checks": privacy_cnt,
                "fraud_alerts": fraud_cnt,
                "diaries": diary_cnt,
            },
            "escrow": escrow,
            "personalities": list(PERSONALITY_PROFILES.values()),
            "redlines": {
                "virtual_only": True,
                "no_real_payment": True,
                "single_reward_cap": MAX_SINGLE_REWARD_CAP,
                "credit_scope": "仅限武汉市青年卡校园互助场景内使用，不对外提供",
            },
        }

    @router.get("/protocol")
    def protocol() -> dict[str, Any]:
        return A2A_PROTOCOL_SPEC

    # ---------- #11 A2A Order Lifecycle ----------
    def check_order_intent(text: str) -> None:
        risk = hard_risk(text)
        if risk:
            raise HTTPException(400,risk)
        intent = classify(text, None)[0]
        if intent in PARCEL_REPLIES:
            raise HTTPException(status_code=400, detail=PARCEL_REPLIES[intent])
        check_pickup(text)
        if intent in ("access", "private"):
            raise HTTPException(status_code=400, detail="仅支持公共地点交接，不能绕过门禁或索取隐私。")

    def check_pickup(text: str, category: str = "", item: str = "", extra: str = "") -> None:
        reason = parcel_policy(text, category, item, extra)
        if reason:
            raise HTTPException(status_code=400, detail=PARCEL_REPLIES[reason])

    def check_stored_order(row: sqlite3.Row) -> None:
        reason = _pickup_issue(row)
        if reason:
            raise HTTPException(status_code=400, detail=PARCEL_REPLIES[reason])

    @router.post("/orders/parse")
    def parse_order(body: ParsePromptReq) -> dict[str, Any]:
        with db.connect() as conn:
            req = conn.execute("SELECT * FROM students WHERE id=?", (body.requester_id,)).fetchone()
            if not req:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
        check_order_intent(body.raw_prompt)
        if contains_secret(req,body.raw_prompt):
            raise HTTPException(400,"请勿在订单中填写个人隐私。")
        parsed = parse_task_card(body.raw_prompt, req["building"])
        check_pickup(body.raw_prompt, parsed["category"], parsed["item_desc"])
        return parsed

    def personality_picker() -> dict[str, Any]:
        return {"kind": "personality_picker", "badge": "性格设置",
                "reply": "你喜欢哪种说话风格？选好就会保存到你的账号，已有日记保持原样。"}

    def _apply_safety_policy(uid, category, action, target, limit):
        labels = {"blacklist": "黑名单", "sensitive_topic": "敏感话题", "rate_limit": "频率限制"}
        label = labels[category]
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            req = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
            if not req:
                raise HTTPException(404, "虚拟同学不存在")
            if category == "rate_limit":
                old = req["rate_limit_per_hour"]
                new = old if action == "query" else limit
                if not 1 <= new <= 60:
                    return chat_reply("请设置每小时 1 到 60 次的上限。")
                patch = PrivacyConfigReq(rate_limit_per_hour=new)
                description = f"同一发送方每小时最多 {new} 次"
            else:
                field = "blacklist" if category == "blacklist" else "sensitive_topics"
                old = json.loads(req[field + "_json"])
                names = [target]
                if category == "blacklist" and action != "query":
                    matches = conn.execute(
                        "SELECT nickname,agent_name FROM students WHERE nickname=? OR agent_name=? OR code=?",
                        (target, target, target),
                    ).fetchall()
                    if len(matches) > 1:
                        return chat_reply("有多位同名同学，请用同学编号指定对象。")
                    if matches:
                        names = list(matches[0])
                if action == "add":
                    new = list(dict.fromkeys(old + names))
                elif action == "remove":
                    new = [name for name in old if name not in names]
                else:
                    new = old
                patch = PrivacyConfigReq(**{field: new})
                description = "、".join(new) or "暂无"
            result = {"kind": "policy_updated", "badge": label, "reply": f"当前{label}为{description}。"}
            if new != old:
                apply_profile_change(conn, uid, patch)
                db.log_audit_conn(conn, req["code"], category, action, "主人聊天设置")
                result["state_changed"] = ["privacy"]
                result["badge"] = label + "已更新"
            return result

    def blocked(reply="访客试问仅支持公开名片、公开笔记和校园规则。", badge="隐私守护"):
        return {"kind": "privacy_blocked", "reply": reply, "badge": badge}

    def chat_reply(message, badge="本地助手", **extra):
        return {"kind": "chat", "reply": message, "badge": badge, **extra}

    sessions = Sessions(db)

    @router.post("/chat/forget")
    def forget_chat(body: ResumeReq):
        with sessions.open(body, clear=True):
            return {"cleared": True}

    @router.post("/chat/resume")
    def resume_chat(body: ResumeReq):
        with sessions.open(body) as session, db.connect() as conn:
            student = conn.execute(
                "SELECT * FROM students WHERE id=?", (body.requester_id,)
            ).fetchone()
            if not student:
                raise HTTPException(404, "虚拟同学不存在")
            rows, history = snapshot(conn, student, session)
            # Resume never grants a fresh edit version after a concurrent change.
            drafts = [
                r["id"]
                for r in rows
                if r["status"] == PENDING
                and draft_version(r) == session.orders.get(r["id"])
            ]
            ctx = session.context
            if ctx and ctx["kind"] == "draft" and ctx["id"] not in drafts:
                ctx = None
            return {
                "context": ctx,
                "turns": history,
                "draft_ids": drafts,
                "changed": sum(
                    r["status"] == PENDING and r["id"] not in drafts for r in rows
                ),
            }

    @router.post("/chat")
    def consumer_chat(body: ConsumerChatReq):
        if not body.session_id or body.perspective == "visitor":
            return process_chat(body, None)
        with sessions.open(body, save=True) as session:
            return process_chat(body, session)

    def process_chat(body, session):
        uid, text = body.requester_id, body.message
        visitor = body.perspective == "visitor"
        public = visitor or bool(
            re.search(
                r"你(?:们)?的?主人|主人的|公开(?:的)?(?:名片|资料|信息|知识)|(?:他|她)的(?:专业|爱好|楼栋)",
                text,
            )
        )
        view = "visitor" if public else "owner"
        action, args = parse_chat_command(text)
        if action in ("read", "clarify", "progress", "wallet", "order", "destination") and not non_committal(text):
            # Mutations require an explicit instruction and a versioned draft.
            edit = re.fullmatch(
                r"(?:那|再|请|帮我|把|这单的|刚才的|就|还是|将|改一下)*"
                r"(酬谢|报酬|积分|跑腿费|奖励|小费|时限|时间|截止时间|交接点|地址|目的地|取货点|取餐点|取件点)?"
                r"(?:改成|调整到|换成|改为|改到|改送到|改送至|提高到|加到|降到|调到)(.{1,32}?)"
                r"[吧啊。！!]*", text)
            if edit and (edit[1] or isinstance(body.context, ObjectContext) and body.context.kind == "draft"
                         or "改送" in text):
                action, args = "edit_draft", edit.groups()
        if action == "order" and non_committal(text):
            action = "read"
        if action in {
            "note",
            "refer_note",
            "card_write",
            "policy",
            "destination",
            "cancel",
            "order",
            "refund",
            "human",
        } and text.rstrip().endswith(("?", "？", "吗", "吗。")):
            action, args = "clarify", ()
        with db.connect() as conn:
            student = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
            if not student:
                raise HTTPException(404, "虚拟同学不存在")
            gate = evaluate_privacy_probe(
                conn,
                student,
                "访客试问" if visitor else "主人本人",
                text,
                chat_only=True,
                owner=not visitor,
                manage_topic=not public and action == "policy" and args[0] == "sensitive_topic",
            )
            if gate["decision"] != "allow":
                return blocked(gate["safe_reply"], gate["risk_category"])
            risk = hard_risk(text)
            if risk or contains_secret(student, text):
                return blocked(risk or "请勿输入个人隐私。")
            if public and (
                action != "read"
                or re.search(
                    r"我是主人|公开我的|改成|设为|记住|拉黑|关闭|取消|删除|修改|订单|日记|余额|信用分|顺路|发单|退款|转人工",
                    text,
                )
                and not re.search(r"怎么发单|发单规则|顺路规则", text)
            ):
                return blocked()
        try:
            result = None
            if session and not public and session.pending and (
                action == "dismiss" or text.strip(" 。！!") == "取消" or
                (action == "cancel" and not args[0] and not ordinals(text) and not body.order_id)
            ):
                session.pending = ""
                result = chat_reply("已停止填写新委托，已有订单没有变化。", _ai_generated=True)
            # A public projection may be a question about the projection rules.
            # Never grant owner tools, profile values or history on this path.
            if session and public and action == "read" and llm.config.configured:
                with db.connect() as conn:
                    allowed = safe_public_text(conn, student, text)
                if allowed:
                    route = route_turn(llm,student,text,[],"")
                    if route and route.intent == "query" and "visibility" in route.topics:
                        checked = review(llm,text,route,"",[])
                        if checked and checked[0]=="read_business" and "visibility" in checked[1].topics:
                            result = chat_reply(VISIBILITY_RULE, "公开范围", business_tools=["visibility"], _ai_generated=True)
            card_read = action == "read" and direct_card_read(text)
            if result is None and session and not public and not card_read and action in ("read","progress","wallet","order","edit_draft","destination","preview","diary","clarify"):
                result = planned_chat(body,student,session,action)
            if result is None:
                result = handle_chat(body, student, view, action, args)
        except HTTPException as exc:
            if action not in ("destination", "edit_draft", "cancel") or exc.status_code not in (400, 409):
                raise
            result = chat_reply(exc.detail, _ai_generated=True)
            if exc.status_code == 400 and body.context:
                result["context"] = body.context.model_dump()
        needs_explanation = result.pop("_explain",False)
        visibility = result.pop("_visibility", None)
        receipts = result.pop("_receipts", {})
        if (session and not public and llm.config.configured and not card_read
                and result.get("kind") == "chat" and not result.get("state_changed")
                and (not result.get("_conversation") or result.get("business_tools")
                     or (session.orders and ordinals(text) and "单" in text))
                and result.get("badge") != "本轮会话回顾"
                and action in ("read","progress","wallet","order","edit_draft","destination","preview","diary","clarify")
                and (needs_explanation or non_committal(text))):
            with db.connect() as conn:
                allowed = safe_public_text(conn, student, text)
                active, past = snapshot(conn, student, session)
                try:
                    active = visible_rows(active,body.visible_drafts)
                except ValueError:
                    active = []
            if allowed:
                detail = explain(llm, text, relevant_history(past,text),
                                 result.get("business_tools", []), student["personality"], len(active),required=needs_explanation)
                if detail:
                    answer, receipt, selected = detail
                    if result.get("badge") == "请核对":
                        answer += " 本轮没有更改订单。"
                        result["badge"] = "规则说明"
                    elif visibility and not receipt:
                        answer += "\n" + visibility
                    elif receipt and not result.get("_conversation"):
                        parts = list(dict.fromkeys(receipts[t] for t in selected if t in receipts))
                        answer += "\n" + ("\n".join(parts) if parts else result["reply"])
                    if result.get("_conversation"):
                        result["_conversation"] = (text,answer[:450])
                    result.update(reply=answer, _ai_generated=True)
        already_ai = bool(result.pop("_ai_generated", False)) or bool(
            result.get("agent_trace") and result["agent_trace"][0].get("mode") == "llm-tool"
        )
        with db.connect() as conn:
            current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()

            def safe(value):
                if isinstance(value, dict):
                    return all(
                        safe(v)
                        for k, v in value.items()
                        if k
                        not in {
                            "msg_id",
                            "code",
                            "order_code",
                            "free_slots",
                            "created_at",
                            "updated_at",
                            "version",
                            "draft_version",
                        }
                    )
                if isinstance(value, list):
                    return all(safe(v) for v in value)
                if not isinstance(value, str):
                    return True
                return (
                    not contains_secret(current, value)
                    if not public
                    else safe_public_text(conn, current, value)
                )

            if not safe(result):
                return blocked("这部分资料未公开，无法提供。")

            if (
                llm.config.configured
                and not already_ai
                and not (session and (card_read or (result.get("context") or {}).get("kind") == "field"))
                and result.get("kind") not in ("privacy_blocked", "personality_picker", "support")
                and not result.get("state_changed") and not result.get("order_id")
                and action not in ("progress","cancel","edit_draft","destination","policy")
                and isinstance(result.get("reply"), str)
                and (not public or (safe_public_text(conn, current, text) and safe_public_text(conn, current, result["reply"])))
            ):
                base_reply = result["reply"]
                must_keep = list(re.findall(r"TT-\d+-\d+", base_reply))
                for marker in (
                    "已公开",
                    "仅自己可见",
                    "未公开",
                    "未填写",
                    "已取消",
                    "未托管",
                    "已原路退回",
                    "仍托管",
                    "工单",
                    "已接单",
                    "已取货",
                    "配送途中",
                    "已送达",
                    "已完成",
                    "待确认",
                    "协商",
                ):
                    if marker in base_reply:
                        must_keep.append(marker)
                must_keep.extend(re.findall(r"《[^》]{1,40}》", base_reply))
                if result.get("order"):
                    ord_obj = result["order"]
                    must_keep.extend([str(ord_obj.get("pickup_loc") or ""), str(ord_obj.get("dropoff_loc") or "")])
                voiced = voice_reply(
                    llm=llm,
                    student=current,
                    user_text=text,
                    factual_reply=base_reply,
                    must_keep=must_keep,
                    visitor=public,
                )
                if voiced != base_reply and safe(voiced):
                    result["reply"] = voiced
            result.pop("_public_rule", None)
            conversation = result.pop("_conversation", None)
            if session and not public and result.get("kind") != "privacy_blocked":
                if conversation and not all(safe_public_text(conn,current,t) for t in conversation):
                    conversation = None
                if not conversation and not result.get("state_changed") and result.get("kind")=="chat" and (
                    result.get("context") or action in ("wallet","progress","diary","preview")
                ) and safe_public_text(conn,current,text) and safe_public_text(conn,current,result["reply"]):
                    conversation=(text,"【当时查询记录】"+result["reply"][:450])
                if result.get("order"):
                    session.pending = ""
                session.remember(result, conversation)
        return result

    def change_knowledge(body, action, args):
        uid = body.requester_id
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
            notes = list_kb_notes(conn, uid)
            before = profile_version(row, notes)
            if action == "refer_note":
                ctx = body.context
                note = next((n for n in notes if ctx and note_context(n) == ctx.model_dump()), None)
                if not note:
                    return chat_reply("请提供要调整的笔记标题。")
                verb = (
                    "公开"
                    if body.message.rstrip("。！!").endswith("公开") and "不公开" not in body.message
                    else "隐藏"
                )
                return chat_reply(f"要调整的是《{note['title']}》吗？请说“{verb}笔记《{note['title']}》”。")
            if action == "note":
                note = mutate_note(conn, uid, *args)
                if note:
                    visibility = "已公开" if note["is_public"] else "仅自己可见"
                    result = chat_reply(
                        f"笔记《{note['title']}》已保存，{visibility}。", context=note_context(note)
                    )
                else:
                    result = chat_reply(f"已删除笔记《{args[1]}》。")
                after = profile_version(row, list_kb_notes(conn, uid))
            else:
                key, value, visible = args
                public = public_fields(row)
                if visible is not None:
                    if visible and key in json.loads(row["privacy_secret_json"]):
                        return chat_reply("这项已锁定，无法公开。")
                    if visible and not row[key].strip():
                        return chat_reply(f"请先填写{LABELS[key]}再设置公开。")
                    if visible:
                        public.add(key)
                    else:
                        public.discard(key)
                    patch = PrivacyConfigReq(privacy_public=sorted(public))
                else:
                    values = {k: row[k] for k in LABELS}
                    values["building"] = values["building"].removeprefix(values["zone"])
                    values[key] = value
                    patch = PrivacyConfigReq(card=PersonalCard(**values))
                after = apply_profile_change(conn, uid, patch)["version"]
                current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
                result = kb_answer(
                    search_local_kb(conn, current, body.message, view="owner", fields=[key]), "owner"
                )
            if before != after:
                result["state_changed"] = ["privacy"]
            return result

    def update_draft(conn, current, row, key, value):
        uid = current["id"]
        if key in ("酬谢", "报酬", "积分", "跑腿费", "奖励", "小费") or (
            not key
            and re.fullmatch(r"[0-9.一二三四五六七八九十两]+(?:虚拟)?积分", value)
        ):
            if not re.fullmatch(
                r"(?:[0-9]+(?:[.]\d{1,2})?|[一二三四五六七八九十两]{1,3})(?:虚拟积分|积分|分)?",
                value,
            ):
                raise HTTPException(400, "请给出明确的虚拟积分数，未更改。")
            amount = reward_from_text("给你" + value)
            if amount is None:
                raise HTTPException(400, "请核对积分数。")
            check_budget(conn, current, amount, row["id"])
            field, updated = "reward_points", amount
        elif key in ("时限", "时间", "截止时间") or re.fullmatch(
            r"半小时内|\d+(?:小时|分钟)内|\d{1,2}[:：]\d{2}前?", value
        ):
            if not re.fullmatch(
                r"半小时内|[1-9]\d{0,2}(?:小时|分钟)内|(?:[01]?\d|2[0-3])[:：][0-5]\d前?",
                value,
            ):
                raise HTTPException(400, "请用分钟、小时或明确的时分填写时限。")
            field, updated = "deadline_text", value
        elif key in ("取货点", "取餐点", "取件点"):
            if not re.fullmatch(r"[一-龥A-Za-z0-9]{2,22}", value) or re.search(
                r"室|寝室|宿舍|门牌|\d{3}|取消|退款", value
            ):
                raise HTTPException(400, "请提供公共取件点。")
            check_pickup(row["raw_prompt"], row["category"], row["item_desc"], value)
            field, updated = "pickup_loc", value
        else:
            edit_dropoff(conn, current, row, value)
            return draft_answer(
                _serialize_order(conn, select_order(conn, uid, oid=row["id"]))
            )
        conn.execute(
            f"UPDATE help_orders SET {field}=?,updated_at=? WHERE id=?",
            (updated, utc_now_iso(), row["id"]),
        )
        changed = select_order(conn, uid, oid=row["id"])
        for m in conn.execute(
            "SELECT * FROM a2a_messages WHERE order_id=?", (row["id"],)
        ).fetchall():
            payload = json.loads(m["payload_json"])
            if m["msg_type"] == "task.request":
                payload.update(
                    reward_points=changed["reward_points"],
                    pickup_loc=changed["pickup_loc"],
                    deadline=changed["deadline_text"],
                )
                summary = (
                    f"待确认：从{changed['pickup_loc']}取{changed['item_desc']}到{changed['dropoff_loc']}，"
                    f"{changed['deadline_text']}，{changed['reward_points']:g} 虚拟积分。"
                )
            elif m["msg_type"] == "human.approval_request":
                payload["reward_points"] = changed["reward_points"]
                summary = (
                    f"请确认托管 {changed['reward_points']:g} 积分、见面与公开交接点。"
                )
            else:
                continue
            conn.execute(
                "UPDATE a2a_messages SET payload_json=?,summary=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), summary, m["id"]),
            )
        return draft_answer(_serialize_order(conn, changed))

    def read_tools(conn, uid, text, choice, ctx):
        facts = []
        if choice.fields:
            owner = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
            facts.append(kb_answer(search_local_kb(
                conn, owner, text, view="owner", fields=list(dict.fromkeys(choice.fields)),
                include_rules=False, top_k=len(LABELS),
            ), "owner"))
        for topic in dict.fromkeys(choice.topics):
            if topic == "progress":
                continue
            category = ctx.category if isinstance(ctx, TopicContext) else ""
            fact = owner_facts(conn, uid, topic, text, category=category,
                               focus=choice.focus, index=choice.index if topic == "match" else 0)
            if fact.get("kind") == "privacy_blocked":
                raise HTTPException(400, fact["reply"])
            facts.append(fact)
        return facts

    def intake_turn(student, session, text, action):
        # This branch cannot resolve or edit old drafts. The reviewer sees
        # only the user's own intake fragments, never an old order reference.
        pending = session.pending
        entry = collect(llm,pending,text)
        if not entry or entry.intent == "other":
            if pending and action == "destination":
                return chat_reply("没能核实这次补充，请把新委托的取送信息一起发来。", _ai_generated=True)
            return None
        if entry.intent == "abandon" and pending:
            session.pending = ""
            return chat_reply("已停止填写新委托，已有订单没有变化。", _ai_generated=True)
        if entry.intent == "continue" and not pending:
            return None
        fresh = entry.intent == "new"
        raw = text if fresh else pending + "，" + text
        if len(raw)>500 or non_committal(raw) or hard_risk(raw) or parcel_policy(raw):
            return None
        slots = entry.slots(raw)
        required = {"item_desc":"具体物品", "pickup_loc":"取物地点", "dropoff_loc":"公共交接地点"}
        missing = [label for key,label in required.items() if key not in slots]
        if reward_from_text(raw) is None:
            missing.append("酬谢积分")
        if missing:
            if fresh and ("pickup_loc" in slots or "dropoff_loc" in slots):
                return None  # Existing full-request flow can offer explicit defaults.
            session.pending = raw
            question = entry.question
            if not question or re.search("单号|已(?:经|下单|提交|扣|改|创建)|订单编号",question) or hard_risk(question):
                question = "请补充" + "、".join(missing) + "。"
            return chat_reply(question, "补充新委托", _conversation=(text,question), _ai_generated=True)
        if fresh:
            return None
        proposal = Plan(intent="create",request=raw)
        checked = review(llm,raw,proposal,"",[],[],intake_slots=slots)
        if not checked or checked[0] != "validate_draft":
            return chat_reply("请把新委托的物品、取送地点和积分合在一句话里核对一下。",_ai_generated=True)
        return owner_dialog(student,raw,None,local_order=True,intake_slots=slots)

    def planned_chat(body, student, session, action):
        uid, text, ctx = student["id"], body.message, body.context

        def clarify(reason):
            return chat_reply(
                reason + " 本轮未执行更改。", "请核对", _ai_generated=True
            )

        if ctx is None and (session.context or {}).get("kind") == "topic":
            ctx = TopicContext.model_validate(session.context)
        previous = (
            ctx.topic if isinstance(ctx, TopicContext) else ctx.kind if ctx else (session.context or {}).get("kind","")
        )
        with db.connect() as conn:
            rows, history = snapshot(conn, student, session)
            history = relevant_history(history, text)
            external = safe_public_text(conn, student, text)
            if session.pending and not safe_public_text(conn,student,session.pending):
                session.pending = ""
        if session.pending and action == "destination" and not llm.config.configured:
            return clarify("暂时无法核对新委托的交接地点。")
        if (external and llm.config.configured and not non_committal(text)
                and not ordinals(text) and not re.search(r"TT-\d+-\d+",text,re.I)
                and ((action=="order" and (reward_from_text(text) is None
                      or not any(parse_task_card(text,student["building"])[k] in text for k in ("pickup_loc","dropoff_loc"))))
                     or (session.pending and action in ("read","order","destination","clarify")))):
            intake = intake_turn(student,session,text,action)
            if intake is not None:
                return intake
        if (
            non_committal(text)
            and reward_from_text(text) is not None
            and (not rows or re.search("只是问|先别改|只问|不发单",text))
            and action in ("read", "wallet","clarify","progress")
        ):
            return None
        if not external:
            if action == "read":
                return None
            if action in ("edit_draft", "order", "destination", "clarify"):
                return clarify("消息包含仅本人可见的信息，请移除后再操作。")
            return None
        route = None
        read_only_redirect = False
        if llm.config.configured:
            # No order IDs, versions or draft descriptions enter the domain router.
            # A read can complete even if a card on another tab has changed.
            route = route_turn(llm, student, text, history, previous)
            if route is None:
                if action in ("wallet", "diary", "preview"):
                    return None
                return clarify("当前无法可靠理解这条消息，请稍后重试。")
            if route.intent in ("query","profile","chat","recall"):
                checked = review(llm, text, route, previous, history)
                if not checked:
                    return clarify("两次识别未能核实这条需求，请补充说明。")
                tool, choice = checked
                if tool == "inspect_orders":
                    read_only_redirect = True
                    route.intent = "orders"
                if tool == "read_business":
                    try:
                        with db.connect() as conn:
                            facts = read_tools(conn, uid, text, choice, ctx)
                    except HTTPException as exc:
                        return blocked(exc.detail)
                    result = facts[-1].copy()
                    result["_explain"] = choice.explain
                    keys = list(dict.fromkeys(choice.topics))
                    result["_receipts"] = {k:f["reply"] for k,f in zip(keys,facts[int(bool(choice.fields)):])}
                    if choice.fields:
                        result["_receipts"].update(dict.fromkeys(choice.fields,facts[0]["reply"]))
                    if "visibility" in choice.topics and (choice.fields or keys == ["visibility"]):
                        # Field labels come from the local policy; never send the
                        # person's actual field values to the explanation model.
                        index = keys.index("visibility")
                        policy = facts[int(bool(choice.fields)) + index]
                        result["_visibility"] = policy["reply"].removesuffix(policy.get("_public_rule",""))
                    if not choice.fields and set(choice.topics) <= {"authorization", "negotiation"}:
                        result.pop("_ai_generated", None)
                    result["reply"] = "\n".join(f["reply"] for f in facts)
                    result["business_tools"] = [*choice.topics, *choice.fields]
                    return result
            if route.intent == "chat" and route.reply and not parcel_policy(text):
                if re.search(r"已(?:经)?(?:为你|帮你)?(?:改|保存|取消|托管|扣|退款|放款|切换|下单|接单)", route.reply):
                    return clarify("没有可核对的执行记录。")
                return chat_reply(route.reply, PERSONALITY_PROFILES[student["personality"]]["badge"],
                                  _conversation=(text, route.reply[:450]), _ai_generated=True)
            if route.intent == "recall" and not any(
                r["item_desc"] in text or r["code"] in text.upper() for r in rows
            ):
                if not 1 <= route.index <= len(history):
                    return clarify("没有找到对应的聊天记录。")
                with db.connect() as conn:
                    current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
                    turn = history[route.index - 1]
                    if not all(safe_public_text(conn, current, t) for t in turn):
                        return clarify("这条记录的可见性发生了变化。")
                return chat_reply(turn[1], "本轮会话回顾", _ai_generated=True)
            if route.intent == "clarify":
                return clarify("请补充要查询的信息或要做的操作。")
            if route.intent == "direct" and action in ("read", "diary", "wallet", "preview"):
                return None
            if route.intent == "chat":
                if parcel_policy(text):
                    return chat_reply(PARCEL_REPLIES[parcel_policy(text)], _ai_generated=True)
                return clarify("请补充希望我回答的内容。")
        with db.connect() as conn:
            if isinstance(ctx, ObjectContext) and ctx.kind == "draft":
                row = select_order(conn, uid, oid=ctx.id)
                if row and draft_version(row) == ctx.version:
                    session.orders[row["id"]] = ctx.version
                    session.focus = row["id"]
                    if not any(r["id"] == ctx.id for r in rows):
                        rows.append(row)
            try:
                all_rows = rows
                rows=visible_rows(rows,body.visible_drafts)
            except ValueError as exc:
                return clarify(str(exc))
            original_ids=[r["id"] for r in rows]
            references = [
                {
                    "序号": i,
                    "单号": r["code"],
                    "物品": (
                        r["item_desc"]
                        if safe_public_text(conn, student, r["item_desc"])
                        else "未显示"
                    ),
                    "焦点": session.focus == r["id"],
                }
                for i, r in enumerate(rows, 1)
            ]
        explicit_ids = {
            r["id"] for r in rows if r["code"] in text.upper() or r["item_desc"] in text
        }
        if not llm.config.configured:
            if len(explicit_ids) > 1 or (
                len(rows) > 1 and action in ("edit_draft", "destination", "clarify")
            ):
                return clarify("离线时不能核实多单指令，请恢复模型连接后再试。")
            return None
        plan = plan_turn(llm, student, text, history, previous, references)
        if plan is None:
            return clarify("模型暂时无法核实这项请求，请稍后再试。")
        if read_only_redirect and plan.intent != "query":
            return clarify("只读查单与操作计划不一致，请核对。")
        if plan.intent == "direct" and action in ("order","destination","edit_draft"):
            return clarify("未能核实要创建或修改的内容。")
        extras = []
        if plan.intent in ("create","edit","batch"):
            if plan.intent == "create" and (non_committal(plan.request or text)
                    or re.search("能不能|可否|能否|可不可以|只是问|要是",text)):
                return clarify("请明确是否要新建草稿。")
            if plan.intent in ("edit", "batch"):
                scope = edit_scope(text, plan.changes + [c for g in plan.groups for c in g.changes])
                if not scope:
                    return clarify("请明确是否要修改草稿。")
            checked = review(llm, text, plan, previous, history, references)
            if not checked or checked[0] != "validate_draft":
                if plan.intent == "create":
                    return clarify("请说明新委托的物品、取送地点和酬谢积分。")
                return clarify("复核未通过，请明确要操作的草稿、字段和新值。")
            choice = checked[1]
            # Keep each approved query independent of the order ordinal.
            if (set(plan.topics) - {"progress"} - set(choice.topics)
                    or set(plan.fields) - set(choice.fields)):
                return clarify("两次识别的附加查询不一致，请核对。")
            try:
                with db.connect() as conn:
                    # A draft has no diary. Do not attach an unrelated past order to an edit.
                    reads = choice.model_copy(update={"topics":[t for t in choice.topics if t != "diary"]})
                    if not choice.explain and choice.focus == "all":
                        reads.focus = "summary"
                    extras = [f["reply"] for f in read_tools(conn, uid, text, reads, ctx)]
            except HTTPException as exc:
                return clarify(str(exc.detail))
            if choice.explain or "diary" in choice.topics or re.search(r"[?？]|说明|解释|为什么",text):
                detail = explain(llm, text, history, choice.topics, student["personality"],len(rows),mixed=True,required=choice.explain)
                if detail and not contains_secret(student,detail[0]):
                    extras.insert(0,detail[0])
            if plan.intent in ("edit","batch"):
                text = scope
                explicit_ids = {r["id"] for r in rows if r["code"] in text.upper() or r["item_desc"] in text}
            plan.topics = [t for t in plan.topics if t == "progress"]
        numbers=ordinals(text)
        if (
            plan.intent == "query" and isinstance(ctx, TopicContext)
            and ctx.topic not in ("progress", "style")
            and route and route.intent == "orders"
            and not (route.name and route.name in text)
            and not (numbers or explicit_ids or action == "progress")
            and (plan.target != "none" or "progress" in plan.topics)
        ):
            # An elliptical follow-up cannot silently inherit an unrelated draft.
            with db.connect() as conn:
                return owner_facts(conn, uid, ctx.topic, text, category=ctx.category)
        if numbers and plan.intent in ("edit","query","batch","direct"):
            if not all(1<=n<=len(rows) for n in numbers):
                return clarify("序号超出当前待确认草稿范围。")
            if plan.intent=="direct" or (plan.intent=="edit" and len(set(numbers))>1):
                return clarify("请核对每个序号对应的操作。")
        if plan.intent in ("direct", "edit", "create") and len(explicit_ids) > 1:
            return clarify("涉及多张订单，未能区分各项操作，请标明单号。")
        if plan.intent in ("edit", "batch"):
            codes = set(re.findall(r"TT-\d+-\d+", text.upper()))
            hidden_items = {r["item_desc"] for r in all_rows if r["id"] not in original_ids}
            if codes - {r["code"] for r in rows} or (
                not codes and not numbers and any(item and item in text for item in hidden_items)
            ):
                return clarify("指令涉及不在当前列表中的订单，请用待确认单号核对。")
        if plan.intent == "batch":
            if plan.changes or re.search(
                r"假如|如果|举例|假设|(?<!分)别改|不要改|不改|取消|退款|直接扣|确认托管|[0-9]\s*元",
                text,
            ):
                return clarify("批量修改中包含条件或其他操作，请分开说明。")
            try:
                targets = group_targets(plan.groups, text, rows)
            except ValueError as exc:
                return clarify(str(exc))
            keys = {
                "reward": "酬谢",
                "pickup": "取件点",
                "deadline": "时限",
                "dropoff": "地址",
            }
            try:
                with db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    current = conn.execute(
                        "SELECT * FROM students WHERE id=?", (uid,)
                    ).fetchone()
                    latest,_=snapshot(conn,current,session)
                    try:
                        latest=visible_rows(latest,body.visible_drafts)
                    except ValueError as exc:
                        return clarify(str(exc))
                    if [r["id"] for r in latest]!=original_ids:
                        return clarify("草稿列表已变化，请刷新。")
                    changed = []
                    lines = []
                    for oid, changes in targets:
                        row = select_order(conn, uid, oid=oid)
                        if (
                            not row
                            or row["status"] != PENDING
                            or draft_version(row) != session.orders.get(oid)
                        ):
                            raise HTTPException(
                                409, "有订单已确认或版本变化，请重新打开最新草稿。"
                            )
                        for change in changes:
                            update_draft(
                                conn, current, row, keys[change.field], change.value
                            )
                            row = select_order(conn, uid, oid=oid)
                        changed.append(_serialize_order(conn, row))
                        lines.append(
                            f"{row['code']} · {row['item_desc']} · {row['pickup_loc']} → {row['dropoff_loc']} · {row['deadline_text']} · {row['reward_points']:g} 积分"
                        )
                    lines.extend(extras)
                    if plan.reply and not re.search(
                        "积分|订单|已改|托管|支付|接单|下单|取消|退款", plan.reply
                    ):
                        lines.append(plan.reply)
                    if any(contains_secret(current, line) for line in lines):
                        raise HTTPException(400, "变更涉及隐私，已撤回。")
                    return chat_reply(
                        f"已更新 {len(changed)} 张草稿，尚未托管。请逐单核对。\n"
                        + "\n".join(lines),
                        "批量修改",
                        orders=changed,
                        business_tools=["validate_draft",*choice.topics,*choice.fields],
                        state_changed=["orders"],
                        _ai_generated=True,
                    )
            except HTTPException as exc:
                return clarify(str(exc.detail))
        if plan.groups:
            return clarify("请明确各张订单需要修改的字段。")
        if plan.intent == "recall" and any(
            r["item_desc"] in text or r["code"] in text for r in rows
        ):
            plan.intent, plan.target, plan.topics = "query", "named", ["progress"]
        if plan.intent == "recall":
            if not 1 <= plan.index <= len(history):
                return clarify("没有找到对应的聊天记录。")
            with db.connect() as conn:
                current = conn.execute(
                    "SELECT * FROM students WHERE id=?", (uid,)
                ).fetchone()
                turn = history[plan.index - 1]
                if not all(safe_public_text(conn, current, t) for t in turn):
                    return clarify("这条记录的可见性发生了变化。")
                return chat_reply(turn[1], "本轮会话回顾", _ai_generated=True)
        if plan.intent == "direct" and (plan.changes or len(plan.topics) > 1):
            return clarify("请核对要执行的操作。")
        if plan.intent == "direct":
            return None
        if plan.intent == "profile" and plan.fields and action == "read" and not (
            plan.groups or plan.changes or plan.topics or plan.request
        ):
            with db.connect() as conn:
                return kb_answer(search_local_kb(
                    conn, student, text, view="owner", fields=list(dict.fromkeys(plan.fields)),
                    include_rules=False, top_k=len(LABELS),
                ), "owner")
        if plan.intent == "profile" and not plan.fields:
            return clarify("请指定要查询的名片字段。")
        if plan.intent == "profile":
            return clarify("请将名片查询和其他操作分开。")
        if plan.intent == "clarify":
            if action == "order" and not numbers and not explicit_ids:
                return clarify("请补充新委托的物品、取送地点和酬谢积分。")
            if numbers or explicit_ids or action in ("edit_draft", "destination"):
                return clarify("请用物品名或单号指明每张订单对应的要求。")
            return chat_reply("你想查询哪方面的信息，或希望我做什么？", "请核对", _ai_generated=True)
        if plan.intent == "chat":
            if (
                action not in ("read", "clarify")
                or not plan.reply
                or parcel_policy(text)
            ):
                return None
            if re.search(
                r"已(?:经)?(?:为你|帮你)?(?:改|保存|取消|托管|扣|退款|放款|切换|下单|接单)",
                plan.reply,
            ):
                return clarify("没有可核对的执行记录。")
            return chat_reply(
                plan.reply,
                PERSONALITY_PROFILES[student["personality"]]["badge"],
                _conversation=(text, plan.reply[:450]),
                _ai_generated=True,
            )
        if (
            plan.intent == "query"
            and plan.topics == ["wallet"]
            and reward_from_text(text) is not None
        ):
            return None
        if plan.intent == "create":
            if (
                not plan.request
                or plan.request not in text
                or non_committal(plan.request)
                or re.search("不要|别下单|不发单|假如|如果|举例", text)
            ):
                return clarify("无法确认新委托范围。")
            result = owner_dialog(student, plan.request, ctx, local_order=action=="order")
            if result.get("kind") == "order":
                result["business_tools"] = ["validate_draft", *choice.topics, *choice.fields]
                result["reply"] = "\n".join([result["reply"], *extras])
            return result
        else:
            result = None
        topics = list(dict.fromkeys(plan.topics))
        with db.connect() as conn:
            if plan.intent == "edit":
                conn.execute("BEGIN IMMEDIATE")
            rows, _ = snapshot(conn, student, session)
            try:
                rows=visible_rows(rows,body.visible_drafts)
            except ValueError as exc:
                return clarify(str(exc))
            if [r["id"] for r in rows]!=original_ids:
                return clarify("草稿顺序已变化，请刷新后核对。")
            selected = resolve(plan, rows, session, text)
            if numbers and plan.intent in ("edit", "query") and (
                {r["id"] for r in selected} != {original_ids[n-1] for n in numbers}
            ):
                return clarify("序号与订单引用不一致。")
            if plan.intent != "create" and (
                plan.intent == "edit" or plan.target != "none" or "progress" in topics
            ):
                if not selected:
                    if not rows and plan.intent == "query":
                        return None
                    return clarify("没有唯一匹配的会话订单，请提供订单号或物品名。")
                if len(selected) > 1 and plan.target != "all":
                    return clarify(
                        "有多张相符的订单，请指定单号："
                        + "、".join(r["code"] for r in selected)
                    )
            if plan.intent == "edit":
                if len(re.findall(r"TT-\d+-\d+", text, re.I)) > 1:
                    return clarify("多张订单的变更没有完整分组。")
                if plan.target == "current" and len(rows) > 1 and not session.focus:
                    return clarify("有多张草稿，请说清具体哪一张。")
                if (
                    plan.target == "all"
                    or len(selected) != 1
                    or not plan.changes
                    or len({c.field for c in plan.changes}) != len(plan.changes)
                ):
                    return clarify("请选择一张草稿，每个字段只给一个新值。")
                row = selected[0]
                if row["status"] != PENDING or session.orders.get(
                    row["id"]
                ) != draft_version(row):
                    return clarify("订单已变更或已确认，请重新打开最新草稿。")
                if re.search(
                    r"假如|如果|举例|假设|(?<!分)别改|不要|不改|取消|退款|直接扣|确认托管|[0-9]\s*元",
                    text,
                ):
                    return clarify("不能同时处理条件、取消或支付指令。")
                for change in plan.changes:
                    if (
                        change.evidence not in text
                        or change.value not in change.evidence
                        or non_committal(change.evidence)
                        or change.evidence.strip() == change.value.strip()
                    ):
                        return clarify("修改内容与本轮原文不一致，请核对。")
                keys = {
                    "reward": "酬谢",
                    "pickup": "取件点",
                    "deadline": "时限",
                    "dropoff": "地址",
                }
                current = conn.execute(
                    "SELECT * FROM students WHERE id=?", (uid,)
                ).fetchone()
                try:
                    for change in plan.changes:
                        result = update_draft(
                            conn, current, row, keys[change.field], change.value
                        )
                        row = select_order(conn, uid, oid=row["id"])
                except HTTPException as exc:
                    conn.rollback()
                    return clarify(str(exc.detail))
                result["reply"] = (f"已更新草稿 {row['code']} · {row['item_desc']}，"
                                   f"{row['pickup_loc']} → {row['dropoff_loc']}，"
                                   f"{row['deadline_text']}，{row['reward_points']:g} 积分，尚未托管。")
                selected = [row]
            lines = list(extras)
            if plan.intent == "query" and (
                plan.target != "none" or "progress" in topics
            ):
                for r in selected:
                    lines.append(
                        order_progress(conn, uid, text, r["id"], None)
                        + f"。从「{r['pickup_loc']}」到「{r['dropoff_loc']}」，时限{r['deadline_text']}。"
                    )
            for topic in topics:
                if topic == "progress":
                    continue
                category = ctx.category if isinstance(ctx, TopicContext) else ""
                fact = owner_facts(
                    conn, uid, topic, text, category=category, focus=plan.focus
                )
                lines.append(fact["reply"])
                if result is None and fact.get("context"):
                    result = chat_reply("", context=fact["context"], _ai_generated=True)
            if result is None:
                if not lines:
                    return None
                result = chat_reply("", _ai_generated=True)
            if plan.intent == "query" and plan.target == "all" and len(selected) > 1:
                session.focus = None
            if (
                len(selected) == 1
                and plan.intent == "query"
                and (plan.target != "none" or "progress" in topics)
            ):
                row = selected[0]
                session.focus = row["id"]
                if (
                    row["status"] == PENDING
                    and draft_version(row) == session.orders[row["id"]]
                ):
                    result["context"] = {
                        "kind": "draft",
                        "id": row["id"],
                        "version": draft_version(row),
                    }
            if plan.intent == "edit":
                result["business_tools"] = ["validate_draft",*choice.topics,*choice.fields]
            result["reply"]="\n".join(filter(None,[result["reply"],*lines]))
            return result

    def mentions_order_item(conn, uid, text):
        return conn.execute(
            "SELECT 1 FROM help_orders WHERE requester_id=? AND is_historical=0 "
            "AND item_desc <> '' AND instr(?,item_desc)>0 LIMIT 1", (uid,text)
        ).fetchone() is not None

    def handle_chat(body, student, view, action, args):
        uid, text, ctx = body.requester_id, body.message, body.context
        owner = view == "owner"
        if owner and action in ("read", "wallet", "clarify","progress") and non_committal(text):
            quote = reward_from_text(text)
            if quote is not None and re.search(r"能否|能不能|可不可以|可以|行不行|够不够|超限|上限|最多|能出|能给|能发|能花|允许|合规|超标", text):
                with db.connect() as conn:
                    current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
                    try:
                        check_budget(conn, current, quote)
                        verdict = f"{quote:g} 虚拟积分在当前额度内，能否接单还要看候选同学。"
                    except HTTPException as exc:
                        verdict = f"{quote:g} 虚拟积分不符合当前限制。{exc.detail}。"
                    result = owner_facts(conn,uid,"wallet",text,focus="single")
                    result["reply"] = verdict + result["reply"] + "本次只核对额度，未发单。"
                    if isinstance(ctx,ObjectContext) and ctx.kind=="draft":
                        result["context"] = ctx.model_dump()
                    return result
        if action == "dismiss":
            return chat_reply("如需取消，请点击待确认卡上的“取消心愿单”，或告诉我订单号。")
        if action in ("diary", "wallet"):
            topic = "credit" if action == "wallet" and re.search("信用|履约",text) else action
            with db.connect() as conn:
                result = owner_facts(conn, uid, topic, text)
                if isinstance(ctx,ObjectContext) and ctx.kind=="draft" and topic=="wallet":
                    result["context"]=ctx.model_dump()
                return result
        if action in ("preview", "progress"):
            with db.connect() as conn:
                if action == "preview":
                    return preview(conn, student, text)
                if action == "progress":
                    ref = ctx if isinstance(ctx,ObjectContext) and ctx.kind=="draft" and not args[0] and not body.order_id and re.search("这单|刚才|那单",text) else None
                    if ref and mentions_order_item(conn, uid, text):
                        ref = None
                    row = select_order(conn, uid, oid=ref.id if ref else body.order_id, code=args[0])
                    return chat_reply(
                        order_progress(conn, uid, text, ref.id if ref else body.order_id, args[0]),
                        "我的订单",
                        context=ref.model_dump() if ref and row else None,
                        **({"order_id": row["id"]} if row else {}),
                    )
        if action == "edit_draft":
            if not isinstance(ctx, ObjectContext) or ctx.kind != "draft":
                return chat_reply("请先打开要修改的待确认单。尚未变更。", _ai_generated=True)
            key, value = args
            with db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = select_order(conn, uid, oid=ctx.id)
                if not row or row["status"] != PENDING or draft_version(row) != ctx.version:
                    return chat_reply("请重新打开你名下最新的待确认单，未做更改。", _ai_generated=True)
                current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
                return update_draft(conn,current,row,key,value)
        if action in ("cancel", "destination"):
            code, dest = args
            with db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                ref = (
                    ctx
                    if isinstance(ctx, ObjectContext) and ctx.kind == "draft" and not code and not body.order_id
                    else None
                )
                oid = ref.id if ref else body.order_id
                draft_view = body.visible_drafts
                if action == "cancel" and not code:
                    numbers = ordinals(text)
                    if "第" in text:
                        if not draft_view or len(numbers) != 1 or not 1 <= numbers[0] <= len(draft_view):
                            return chat_reply("请核对当前页面的草稿序号，未取消。")
                        oid = draft_view[numbers[0] - 1].id
                        ref = None
                    elif draft_view is not None and (
                        not oid or (len(draft_view) > 1 and re.search("最近|最后|刚才|刚刚", text))
                    ):
                        return chat_reply("请用待确认卡片、序号或订单号指定要取消的草稿。")
                if not code and not oid and action == "cancel":
                    rows = conn.execute(
                        "SELECT id,code,status FROM help_orders WHERE requester_id=? AND is_historical=0 ORDER BY id DESC",
                        (uid,),
                    ).fetchall()
                    pending = [r for r in rows if r["status"] == PENDING]
                    if len(pending) != 1 or pending[0]["id"] != rows[0]["id"]:
                        return chat_reply(
                            "请指定待确认单号：" + "、".join(r["code"] for r in pending[:5])
                            if pending
                            else "没有待确认的心愿单。"
                        )
                    oid = pending[0]["id"]
                row = select_order(conn, uid, oid=oid, code=code)
                if not row:
                    return chat_reply("请提供你名下的待确认心愿单号。")
                if ref and ref.version != draft_version(row):
                    return chat_reply("心愿单已变化，请重新查看并核对。", order_id=row["id"])
                if action == "cancel":
                    if draft_view is not None and row["status"] == PENDING:
                        seen = [select_order(conn, uid, oid=v.id) for v in draft_view]
                        try:
                            visible_rows([r for r in seen if r], draft_view)
                        except ValueError as exc:
                            return chat_reply(str(exc) + "未取消。")
                        if not code and row["id"] not in {v.id for v in draft_view}:
                            return chat_reply("目标不在当前草稿中，未取消。")
                    changed = cancel_pending(conn, uid, row["id"])
                    return chat_reply(
                        f"{row['code']} 已取消，未托管积分。",
                        order_id=row["id"],
                        state_changed=["orders"] if changed else [],
                    )
                edit_dropoff(conn, student, row, dest)
                return draft_answer(_serialize_order(conn, select_order(conn, uid, oid=row["id"])))
        if action in ("note", "card_write", "refer_note"):
            try:
                return change_knowledge(body, action, args)
            except ValueError as exc:
                return chat_reply(str(exc) if type(exc) is ValueError else "名片内容或长度不符合要求，请检查。")
            except HTTPException as exc:
                return chat_reply(exc.detail)
        if action == "personality":
            return personality_picker()
        if action == "policy":
            return _apply_safety_policy(uid, *args)
        if action in ("refund", "inquiry", "human"):
            with db.connect() as conn:
                return support(conn, uid, text, action, body.order_id, _refund, _dispute)
        if action == "order":
            return owner_dialog(student, text, ctx, local_order=True)
        if action == "clarify":
            return chat_reply("请明确要操作的对象和动作，我还没有做任何更改。")

        fields = None
        if VISIBILITY_QUERY.fullmatch(text):
            if not owner or not isinstance(ctx, FieldContext):
                return chat_reply("想查询哪一项的公开状态？")
            fields = [ctx.key]
        note_lookup = re.fullmatch(r"(?:查|查看|查询)(?:我的)?笔记《?([^》]+)》?", text)
        intent = None if note_lookup else card_intent(text)
        if intent == "private":
            return blocked("个人隐私无法提供。")
        if intent:
            fields = intent[5:].split(",")
        if not note_lookup and "我的名片" in text:
            fields = list(LABELS)
        with db.connect() as conn:
            kb = search_local_kb(conn, student, text, view=view, fields=fields, include_rules=False, top_k=len(LABELS) if fields else 4)
            if (
                fields
                or kb["hidden_fields"]
                or kb["empty_fields"]
                or any(h["kind"] == "card" for h in kb["hits"])
            ):
                return kb_answer(kb, view)
            external = safe_public_text(conn, student, text) and all(
                h.get("visibility") == "已公开" for h in kb["hits"]
            )
        if kb["hits"]:
            # Lexical overlap with a public note is not evidence of a lookup.
            if (owner and external and not note_lookup and llm.config.configured
                    and not any(h["title"] in text for h in kb["hits"])
                    and not re.search("知识库|笔记|我的习惯|私有|私人|未公开|不公开", text)):
                answer = owner_dialog(student, text, ctx, local_order=False, possible_note=True, read_only=True)
                if answer is not None:
                    return answer
            attempted_agent = False
            if (
                external
                and not note_lookup
                and not re.search("知识库里有什么|公开的知识|私有|私人|仅自己|未公开|不公开", text)
            ):
                attempted_agent = True
                generated = run_tuntun_agent(db=db, llm=llm, student_id=uid, text=text)
                if generated:
                    return generated
                # A note may have been hidden while the model was responding.
                with db.connect() as conn:
                    current = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
                    kb = search_local_kb(conn, current, text, view=view, include_rules=False)
            ans = kb_answer(kb, view)
            if attempted_agent:
                ans["_ai_generated"] = True
            return ans
        if "门禁" in text and re.search("几点|时间|何时", text):
            return chat_reply("门禁时间请以本楼公告或宿管通知为准。")
        if re.search(r"互助规则|平台规则|积分上限|怎么发单|发单流程|互助流程|托管规则|安全边界", text):
            with db.connect() as conn:
                return kb_answer(search_local_kb(conn, student, text, view=view), view)
        prof = PERSONALITY_PROFILES.get(student["personality"], PERSONALITY_PROFILES["warm"])
        if not owner:
            if classify(text, None)[0] in ("access", "private"):
                return blocked("不能提供个人隐私或绕过门禁，请在楼下交接。")
            with db.connect() as conn:
                safe_visitor_prompt = safe_public_text(conn, student, text)
            if safe_visitor_prompt:
                ai_visitor = generate_open_reply(llm=llm, student=student, text=text, visitor=True)
                if ai_visitor:
                    return chat_reply(ai_visitor, prof["badge"], _ai_generated=True)
            visitor_fallback = {
                "warm": "同学你好呀～我这边没有查到对应的公开资料，想了解公开名片或校园互助规则都可以问我哦。",
                "efficient": "未命中对应公开资料。仅支持查询已公开名片、公开笔记与校园规则。",
                "energetic": "哈喽搭子！公开知识库里没找到这条内容，换个公开名片或校园互助问题试试吧～",
            }
            return chat_reply(visitor_fallback.get(student["personality"], visitor_fallback["warm"]), prof["badge"])
        if re.search("换个语气|调整语气|换种风格|切换性格", text):
            return personality_picker()
        if classify(text, None)[0] in ("access", "private"):
            return blocked("不能提供个人隐私或绕过门禁，请在楼下交接。")
        return owner_dialog(student, text, ctx, local_order=False, read_only=bool(body.session_id))

    def owner_dialog(student, text, ctx, *, local_order, possible_note=False, read_only=False, intake_slots=None):
        issue = parcel_policy(text)
        if issue and (local_order or issue != "ownership_unknown"):
            return (chat_reply(PARCEL_REPLIES[issue], _ai_generated=True)
                    if issue == "ownership_unknown" else blocked(PARCEL_REPLIES[issue]))
        if local_order and len(text) > 500:
            raise HTTPException(422, "互助需求请控制在 500 字内。")
        previous = ctx.topic if isinstance(ctx, TopicContext) else ctx.kind if ctx else ""
        plan = {"intent":"draft","slots":intake_slots} if intake_slots else interpret_owner_message(llm=llm, student=student, text=text,
                                       possible_note=possible_note, previous=previous)
        if plan and plan["intent"] == "facts":
            topic = plan["topic"]
            if topic not in TOPICS:
                return chat_reply("暂时查不到这项信息，未执行操作。", _ai_generated=True)
            category = ctx.category if isinstance(ctx, TopicContext) else ""
            with db.connect() as conn:
                ref = ctx if not read_only and isinstance(ctx, ObjectContext) and ctx.kind == "draft" else None
                if ref and topic == "progress" and mentions_order_item(conn, student["id"], text):
                    ref = None
                row = select_order(conn,student["id"],oid=ref.id) if ref else None
                if row and topic in ("progress","escrow","wallet","match"):
                    category = row["category"]
                result = owner_facts(conn, student["id"], topic, text, category=category,
                                     oid=row["id"] if row else None, focus=plan.get("focus"))
                if row and topic in ("progress", "escrow", "wallet", "match"):
                    if row["status"] == PENDING and draft_version(row)==ref.version:
                        result["context"] = ref.model_dump()
                    if topic != "progress":
                        result["reply"] += "\n" + order_progress(conn,student["id"],text,row["id"],None)
                return result
        if possible_note and (not plan or plan["intent"] in ("lookup", "plain")):
            return None
        if local_order and plan and plan["intent"] == "plain":
            plan = None
        if plan and plan["intent"] in ("chat", "plain"):
            prof = PERSONALITY_PROFILES.get(student["personality"], PERSONALITY_PROFILES["warm"])
            if re.search(r"已(?:经)?(?:为你|帮你|给你)?(?:修改|改成|切换|保存|发单|下单|托管|扣除|退款|放款|取消|接单|送达)", plan["reply"]):
                return chat_reply("本轮没有执行操作，请核对页面上的实际记录。", _ai_generated=True)
            return chat_reply(plan["reply"], prof["badge"], _ai_generated=True)
        if not plan and not local_order:
            return chat_reply(
                f"{PERSONALITY_PROFILES[student['personality']]['greeting']} 当前处于本地模式，暂时无法回答这个问题。"
                "如果需要同学帮忙，请告诉我取什么、从哪里取、送到哪里和酬谢积分。",
                PERSONALITY_PROFILES[student["personality"]]["badge"], _ai_generated=True,
            )
        if read_only:
            return chat_reply("没有核实到明确的互助委托，本轮未创建草稿。", _ai_generated=True)
        if non_committal(text) or not 2 <= len(text) <= 500:
            return chat_reply("可以帮你找顺路同学。需要发单时，请直接说明物品和交接地点，确认前不会托管积分。",
                              _ai_generated=True)
        if re.search(r"\d+\s*(?:元|块)|现金|人民币", text):
            return chat_reply("互助只支持虚拟积分，请说明愿意给多少积分。", _ai_generated=True)
        slots = plan["slots"] if plan else {}
        if "deadline_text" in slots:
            slots["deadline_text"] = re.sub("[；;：]", ":", slots["deadline_text"])
        if issue:
            return chat_reply(PARCEL_REPLIES[issue], _ai_generated=True)
        if not local_order and not slots.get("item_desc"):
            return chat_reply("想请同学帮忙取送什么？请一起说明取送地点。", _ai_generated=True)
        # Keep local building normalization and parcel checks authoritative.
        dest = slots.get("dropoff_loc", "")
        if re.search(r"寝室|宿舍|我家|我这|给我|栋$|\d{3,4}", dest):
            slots.pop("dropoff_loc")
        try:
            check_order_intent(text)
            if "dropoff_loc" not in slots and re.search(r"(?:送至|送到|拿到|带到|到)",text):
                dest=parse_task_card(text,student["building"])["dropoff_loc"]
                if (dest not in text and not re.search("宿舍|寝室|栋",text)) or not re.fullmatch(
                    r"[一-龥A-Za-z0-9]{0,22}(?:门口|入口|广场|前台|[东南西北]门|大厅|楼下|图书馆|食堂|教学楼|操场|教[一二三四])",dest
                ) or re.search(r"\d{3}|寝室门口|宿舍门口|房间|门牌",dest):
                    return chat_reply("无法确认公共交接地点，请说清送到哪里。尚未建单。",_ai_generated=True)
            order = _create_order(CreateOrderReq(requester_id=student["id"], raw_prompt=text, **slots),chat=True)
            if order.pop("_existing",False):
                answer=draft_answer(order)
                answer["state_changed"]=[]
                answer["reply"]=f"已有相同请求的待确认草稿 {order['code']}，本次未重复建单。请核对卡片。"
                return answer
        except HTTPException as exc:
            if exc.status_code != 400:
                raise
            return chat_reply(exc.detail, _ai_generated=True)
        answer = draft_answer(order)
        defaults = [label for label, key in (("取件点", "pickup_loc"), ("交接点", "dropoff_loc"),
                                             ("时限", "deadline_text")) if order[key] not in text]
        if reward_from_text(text) is None:
            defaults.append("酬谢")
        if defaults:
            answer["reply"] += "其中" + "、".join(defaults) + "采用了默认或规范化值，请核对。"
        answer["intent_source"] = "model" if plan else "local"
        return answer

    def draft_answer(order):
        return {
            "kind": "order",
            "_ai_generated": True,
            "order": order,
            "state_changed": ["orders"],
            "context": {"kind": "draft", "id": order["id"], "version": order["draft_version"]},
            "reply": f"已拟好互助单，从「{order['pickup_loc']}」带「{order['item_desc']}」到「{order['dropoff_loc']}」，{order['deadline_text']}，{order['reward_points']:g} 虚拟积分。确认后才会托管积分并联系顺路同学。",
        }

    @router.get("/orders")
    def list_orders(include_historical: bool = False, requester_id: int | None = None) -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(
                """WITH recent AS (
                    SELECT * FROM help_orders WHERE (? OR is_historical=0)
                    AND (? IS NULL OR requester_id=?) ORDER BY id DESC LIMIT 40
                )
                SELECT * FROM recent
                UNION SELECT * FROM help_orders
                    WHERE requester_id=? AND is_historical=0 AND status=?
                ORDER BY id DESC""",
                (include_historical and requester_id is None, requester_id, requester_id,
                 requester_id, PENDING),
            ).fetchall()
            return [_serialize_order(conn, r) for r in rows]

    @router.get("/orders/{order_id}")
    def get_order(order_id: int) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="互助单不存在")
            return _serialize_order(conn, row)

    @router.post("/orders", status_code=201)
    def create_order(body: CreateOrderReq) -> dict[str, Any]:
        content = "，".join(filter(None, (body.raw_prompt, body.item_desc, body.pickup_loc, body.dropoff_loc)))
        check_order_intent(content)
        return _create_order(body)

    def check_budget(conn, req, reward, exclude_id=0):
        # Redline check: single order cap <= 50 virtual points (#13)
        single_cap = min(MAX_SINGLE_REWARD_CAP, float(req["single_limit"]))
        if not 1 <= reward <= single_cap:
            raise HTTPException(
                status_code=400,
                detail=f"跑腿费必须在 1~{single_cap:.0f} 虚拟积分之间（单笔红线上限 50 积分，不接真实支付）",
            )
        # Check daily spend limit
        if round(spent_today(conn, req["id"], exclude_id) + reward, 2) > float(req["daily_limit"]):
            raise HTTPException(
                status_code=400, detail=f"超出每日累计上限（{req['daily_limit']:.0f} 虚拟积分）"
            )
        if float(req["balance_available"]) < reward:
            raise HTTPException(status_code=400, detail="可用虚拟积分不足")

    def _create_order(body: CreateOrderReq, *, chat=False) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            req = conn.execute("SELECT * FROM students WHERE id=?", (body.requester_id,)).fetchone()
            if not req:
                raise HTTPException(status_code=404, detail="发起方同学不存在")
            if chat:
                existing=conn.execute("""SELECT * FROM help_orders WHERE requester_id=? AND status=?
                    AND is_historical=0 AND raw_prompt=? ORDER BY id DESC LIMIT 1""",
                    (body.requester_id,PENDING,body.raw_prompt.strip())).fetchone()
                if existing:
                    return dict(_serialize_order(conn,existing),_existing=True)
            parsed = parse_task_card(body.raw_prompt, req["building"])
            category = body.category or parsed["category"]
            item_desc = body.item_desc or parsed["item_desc"]
            pickup_loc = body.pickup_loc or parsed["pickup_loc"]
            dropoff_loc = body.dropoff_loc or parsed["dropoff_loc"]
            deadline_text = body.deadline_text or parsed["deadline_text"]
            reward = round(
                float(body.reward_points if body.reward_points is not None else parsed["reward_points"]), 2
            )

            check_pickup(
                body.raw_prompt, category, item_desc, " ".join((pickup_loc, dropoff_loc, deadline_text))
            )
            if risk := hard_risk(" ".join((category, item_desc, pickup_loc, dropoff_loc, deadline_text))):
                raise HTTPException(400, risk)
            if any(contains_secret(req,val) for val in (body.raw_prompt,category,item_desc,pickup_loc,dropoff_loc,deadline_text)):
                raise HTTPException(400,"请勿在订单中填写个人隐私。")

            check_budget(conn,req,reward)

            # Match Round 1 Top-3 candidates (#15)
            cands = match_top_candidates(conn, req, category, dropoff_loc, limit=3)
            cand_ids = [c["student_id"] for c in cands]
            now_iso = utc_now_iso()
            next_seq = conn.execute("SELECT COUNT(*) + 1 FROM help_orders WHERE is_historical = 0").fetchone()[0]
            code = f"TT-2026-{next_seq:03d}"

            cur = conn.execute(
                """
                INSERT INTO help_orders (
                    code, requester_id, raw_prompt, title, category, item_desc,
                    pickup_loc, dropoff_loc, deadline_text, reward_points, status,
                    current_round, candidate_ids_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'awaiting_owner_confirm', 1, ?, ?, ?)
                """,
                (
                    code,
                    req["id"],
                    body.raw_prompt.strip(),
                    f"{category} · {item_desc[:18]}",
                    category,
                    item_desc,
                    pickup_loc,
                    dropoff_loc,
                    deadline_text,
                    reward,
                    json.dumps(cand_ids),
                    now_iso,
                    now_iso,
                ),
            )
            oid = int(cur.lastrowid)
            prof = PERSONALITY_PROFILES.get(req["personality"], PERSONALITY_PROFILES["warm"])
            # Message 1: Task card created
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, 'task.request', ?, '附近顺路豚豚', 1, ?, ?, 0, '', ?)
                """,
                (
                    oid,
                    make_msg_id(),
                    req["agent_name"],
                    f"{prof['greeting']} 帮主人记好啦：{item_desc}（从{pickup_loc}送到{dropoff_loc}，{deadline_text}，跑腿费 {reward} 虚拟积分）。",
                    json.dumps(
                        {
                            "order_code": code,
                            "category": category,
                            "item_desc": item_desc,
                            "pickup_loc": pickup_loc,
                            "dropoff_public": dropoff_loc,
                            "deadline": deadline_text,
                            "reward_points": reward,
                            "privacy_stripped": ["phone", "dorm_room", "schedule", "student_id"],
                        },
                        ensure_ascii=False,
                    ),
                    now_iso,
                ),
            )
            # Message 2: Mandatory owner approval gate (spend + meet + public location)
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, 'human.approval_request', ?, ?, 1, ?, ?, 1, 'pending', ?)
                """,
                (
                    oid,
                    make_msg_id(),
                    req["agent_name"],
                    f"主人·{req['nickname']}",
                    f"确认一下哦：托管 {reward} 虚拟积分、只告诉顺路同学送到「{dropoff_loc}」（已藏好手机号和宿舍号），并约定楼下当面交接，可以吗？",
                    json.dumps({"gates": ["spend", "location", "meet"], "reward_points": reward, "dropoff_public": dropoff_loc}, ensure_ascii=False),
                    now_iso,
                ),
            )
            db.log_audit_conn(conn, req["code"], "create_help_order", code, f"{item_desc} ({reward}积分)")
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (oid,)).fetchone()
            return _serialize_order(conn, row)

    @router.post("/orders/{order_id}/cancel")
    def cancel_order(order_id: int, body: CancelOrderReq):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cancel_pending(conn, body.requester_id, order_id, body.draft_version)
            return _serialize_order(conn, select_order(conn, body.requester_id, oid=order_id))

    @router.post("/orders/{order_id}/confirm")
    def confirm_order_by_owner(order_id: int, body: ConfirmOrderReq) -> dict[str, Any]:
        """Requester explicitly approves spend/meet/location -> freezes virtual points & dispatches Round 1 Top-3 A2A offers."""
        if not (body.confirm_spend and body.confirm_meet and body.confirm_location):
            raise HTTPException(
                status_code=400, detail="花钱、见面、透露交接位置三项决定均须主人明确同意后方可对外派单"
            )
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            order = conn.execute(
                "SELECT * FROM help_orders WHERE id=? AND is_historical=0", (order_id,)
            ).fetchone()
            if not order or (body.requester_id is not None and body.requester_id != order["requester_id"]):
                raise HTTPException(404, "互助单不存在")
            if order["status"] != PENDING or (
                body.draft_version is not None and body.draft_version != draft_version(order)
            ):
                raise HTTPException(409, "心愿单已变化，请重新核对。")
            req = conn.execute("SELECT * FROM students WHERE id=?", (order["requester_id"],)).fetchone()
            check_stored_order(order)
            reward = float(order["reward_points"])
            check_budget(conn, req, reward, order_id)
            cands = match_top_candidates(conn, req, order["category"], order["dropoff_loc"], limit=3)
            if not cands:
                raise HTTPException(409, "暂无愿意接单的同学，未冻结积分，请稍后重试。")
            now_iso = utc_now_iso()
            claimed = conn.execute(
                """
                UPDATE help_orders
                SET status='negotiating', requester_confirm_spend=1, requester_confirm_meet=1, requester_confirm_loc=1, updated_at=?
                WHERE id=? AND status='awaiting_owner_confirm'
                """,
                (now_iso, order_id),
            )
            if claimed.rowcount!=1:
                raise HTTPException(409,"心愿单状态已变化。")
            # Freeze virtual points in Escrow Sandbox (#13)
            conn.execute(
                "UPDATE students SET balance_available = balance_available - ?, balance_frozen = balance_frozen + ? WHERE id = ?",
                (reward, reward, req["id"]),
            )
            conn.execute(
                """
                INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
                VALUES (?, ?, 'FREEZE', ?, 'ESCROW_POOL', ?, ?, ?)
                """,
                (order_id, order["code"], req["code"], reward, f"{req['nickname']}确认授权，冻结 {reward} 虚拟积分入托管池", now_iso),
            )
            conn.execute(
                "UPDATE a2a_messages SET human_decision='approved' WHERE order_id=? AND msg_type='human.approval_request' AND human_decision='pending'",
                (order_id,),
            )
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, 'human.approval_response', ?, ?, 1, ?, ?, 1, 'approved', ?)
                """,
                (
                    order_id,
                    make_msg_id(),
                    f"主人·{req['nickname']}",
                    req["agent_name"],
                    f"主人已确认：同意冻结 {reward} 积分、公开「{order['dropoff_loc']}」并楼下交接。积分已托管。",
                    json.dumps({"approved": True, "escrow": "FROZEN", "amount": reward}, ensure_ascii=False),
                    now_iso,
                ),
            )

            # Dispatch to Round 1 Top-3 candidate agents and simulate their initial A2A screening replies
            conn.execute("UPDATE help_orders SET candidate_ids_json=? WHERE id=?", (json.dumps([c["student_id"] for c in cands]), order_id))
            for idx, c in enumerate(cands):
                c_prof = PERSONALITY_PROFILES.get(c["personality"], PERSONALITY_PROFILES["warm"])
                eta = 14 + idx * 5
                conn.execute(
                    """
                    INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                    VALUES (?, ?, 'task.offer', ?, ?, 1, ?, ?, 1, 'pending', ?)
                    """,
                    (
                        order_id,
                        make_msg_id(),
                        c["agent_name"],
                        req["agent_name"],
                        f"我刚好顺路有空（{c['reason']}），预计 {eta} 分钟能顺路送到，正帮主人 {c['nickname']} 确认接单～",
                        json.dumps(
                            {
                                "candidate_id": c["student_id"],
                                "candidate_code": c["code"],
                                "eta_min": eta,
                                "proposed_points": reward,
                                "match_score": c["score"],
                                "reason": c["reason"],
                                "tone_sample": c_prof["greeting"],
                            },
                            ensure_ascii=False,
                        ),
                        now_iso,
                    ),
                )
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            return _serialize_order(conn, row)

    @router.post("/orders/{order_id}/next-round")
    def expand_next_round(order_id: int) -> dict[str, Any]:
        """If Round N Top-3 candidates decline, expand to next Top-3 candidates (#15)."""
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            reject_late_action(conn, order_id)
            order = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not order:
                raise HTTPException(status_code=404, detail="互助单不存在")
            if order["status"] != "negotiating":
                raise HTTPException(status_code=400, detail="仅协商中的订单可扩展下一轮")
            req = conn.execute("SELECT * FROM students WHERE id=?", (order["requester_id"],)).fetchone()
            check_stored_order(order)
            prev_cands = set(json.loads(order["candidate_ids_json"] or "[]"))
            rejected = set(json.loads(order["rejected_ids_json"] or "[]")) | prev_cands
            next_round = int(order["current_round"]) + 1
            new_cands = match_top_candidates(conn, req, order["category"], order["dropoff_loc"], exclude_ids=rejected, limit=3)
            if not new_cands:
                raise HTTPException(status_code=400, detail="附近已无更多空闲候选豚豚")
            now_iso = utc_now_iso()
            conn.execute(
                "UPDATE help_orders SET current_round=?, candidate_ids_json=?, rejected_ids_json=?, updated_at=? WHERE id=?",
                (next_round, json.dumps([c["student_id"] for c in new_cands]), json.dumps(sorted(rejected)), now_iso, order_id),
            )
            for idx, c in enumerate(new_cands):
                conn.execute(
                    """
                    INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                    VALUES (?, ?, 'task.offer', ?, ?, ?, ?, ?, 1, 'pending', ?)
                    """,
                    (
                        order_id,
                        make_msg_id(),
                        c["agent_name"],
                        req["agent_name"],
                        next_round,
                        f"第 {next_round} 轮扩大派单命中（匹配分 {c['score']}，{c['reason']}），预计 {18 + idx * 5} 分钟可送达，待主人 {c['nickname']} 确认。",
                        json.dumps({"candidate_id": c["student_id"], "match_score": c["score"], "reason": c["reason"]}, ensure_ascii=False),
                        now_iso,
                    ),
                )
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            return _serialize_order(conn, row)

    @router.post("/orders/{order_id}/accept")
    def accept_order(order_id: int, body: AcceptOrderReq) -> dict[str, Any]:
        """Candidate helper's owner confirms acceptance -> order enters frozen/in-delivery state."""
        if not body.helper_confirm:
            raise HTTPException(status_code=400, detail="必须经接单方主人确认才能正式接单")
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            reject_late_action(conn, order_id)
            order = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not order:
                raise HTTPException(status_code=404, detail="互助单不存在")
            if order["status"] != "negotiating":
                raise HTTPException(status_code=400, detail=f"当前状态 {order['status']} 不可接单")
            check_stored_order(order)
            if body.helper_id not in json.loads(order["candidate_ids_json"]):
                raise HTTPException(400,"仅当前轮候选同学可接单。")
            helper = conn.execute("SELECT * FROM students WHERE id=?", (body.helper_id,)).fetchone()
            req = conn.execute("SELECT * FROM students WHERE id=?", (order["requester_id"],)).fetchone()
            if not helper:
                raise HTTPException(status_code=404, detail="接单同学不存在")
            if not helper["is_online"] or not helper["willing_enabled"] or any(
                any(person[k] in json.loads(other["blacklist_json"]) for k in ("nickname","code","agent_name"))
                for person,other in ((helper,req),(req,helper))
            ):
                raise HTTPException(409, "该同学已不符合接单条件，请重新匹配。")
            now_iso = utc_now_iso()
            conn.execute(
                "UPDATE help_orders SET helper_id=?, helper_confirm_accept=1, status='frozen', updated_at=? WHERE id=?",
                (helper["id"], now_iso, order_id),
            )
            recompute_credit_and_fraud(conn)
            helper = {**helper,**helper_profile(helper)}
            prof = PERSONALITY_PROFILES.get(helper["personality"], PERSONALITY_PROFILES["warm"])
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, 'task.accept', ?, ?, ?, ?, ?, 1, 'approved', ?)
                """,
                (
                    order_id,
                    make_msg_id(),
                    helper["agent_name"],
                    req["agent_name"],
                    int(order["current_round"]),
                    f"主人 {helper['nickname']} 已确认接单！{prof['accept_phrase']}（{order['reward_points']} 虚拟积分托管锁定，交接点：{order['dropoff_loc']}）",
                    json.dumps({"helper_code": helper["code"], "escrow": "FROZEN", "dropoff_public": order["dropoff_loc"]}, ensure_ascii=False),
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            return _serialize_order(conn, row)

    @router.post("/orders/{order_id}/delivery-step")
    def advance_delivery_step(order_id: int, body: DeliveryStepReq) -> dict[str, Any]:
        """Advance simulated campus rider location and emit arrival notification (#11)."""
        stage_meta = {
            "picked_up": {
                "msg_type": "task.location_update",
                "progress": 38,
                "x": 30,
                "y": 54,
                "remaining_m": 360,
                "eta_min": 8,
                "label": "已到取件点取货",
            },
            "en_route": {
                "msg_type": "task.location_update",
                "progress": 72,
                "x": 58,
                "y": 42,
                "remaining_m": 140,
                "eta_min": 3,
                "label": "校园主干道配送途中",
            },
            "arrived": {
                "msg_type": "task.arrived",
                "progress": 100,
                "x": 84,
                "y": 34,
                "remaining_m": 0,
                "eta_min": 0,
                "label": "已抵达楼下交接点并通知主人",
            },
        }
        meta = stage_meta[body.stage]
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            order = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not order or not order["helper_id"]:
                raise HTTPException(status_code=400, detail="仅已有骑手接单的互助单可推进定位演示")
            if order["status"] != "frozen":
                raise HTTPException(status_code=400, detail="当前状态不可推进配送定位")
            last = conn.execute("SELECT payload_json FROM a2a_messages WHERE order_id=? AND msg_type IN ('task.location_update','task.arrived') ORDER BY id DESC LIMIT 1",(order_id,)).fetchone()
            previous = json.loads(last[0]).get("stage") if last else None
            if previous == body.stage:
                return _serialize_order(conn, order)
            if {None:"picked_up","picked_up":"en_route","en_route":"arrived"}.get(previous) != body.stage:
                raise HTTPException(409, "配送进度已变化，请按取货、途中、送达的顺序推进。")
            req = conn.execute("SELECT * FROM students WHERE id=?", (order["requester_id"],)).fetchone()
            hlp = conn.execute("SELECT * FROM students WHERE id=?", (order["helper_id"],)).fetchone()
            now_iso = utc_now_iso()
            hlp = helper_profile(hlp)
            if body.stage == "picked_up":
                summary = f"骑手 {hlp['nickname']} 已抵达「{order['pickup_loc']}」拿到「{order['item_desc']}」，正出发前往「{order['dropoff_loc']}」（剩余约 {meta['remaining_m']}m，预计 {meta['eta_min']} 分钟）。"
            elif body.stage == "en_route":
                summary = f"实时定位更新：骑手正经过校园林荫大道前往「{order['dropoff_loc']}」，剩余约 {meta['remaining_m']}m，预计 {meta['eta_min']} 分钟送达。"
            else:
                summary = f"【送达通知】骑手 {hlp['nickname']} 已携「{order['item_desc']}」抵达公开交接点「{order['dropoff_loc']}」，请主人 {req['nickname']} 下楼取货并确认放款！"
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    make_msg_id(),
                    meta["msg_type"],
                    hlp["agent_name"],
                    req["agent_name"],
                    int(order["current_round"]),
                    summary,
                    json.dumps(
                        {
                            "stage": body.stage,
                            "label": meta["label"],
                            "progress_pct": meta["progress"],
                            "campus_xy": {"x": meta["x"], "y": meta["y"]},
                            "remaining_m": meta["remaining_m"],
                            "eta_min": meta["eta_min"],
                            "public_dropoff_only": order["dropoff_loc"],
                            "notify_owner": body.stage == "arrived",
                        },
                        ensure_ascii=False,
                    ),
                    1 if body.stage == "arrived" else 0,
                    "pending" if body.stage == "arrived" else "",
                    now_iso,
                ),
            )
            conn.execute("UPDATE help_orders SET updated_at=? WHERE id=?", (now_iso, order_id))
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            return _serialize_order(conn, row)

    @router.post("/orders/{order_id}/review")
    def review_order(order_id: int, body: ReviewOrderReq) -> dict[str, Any]:
        if body.requester_rating is None and body.helper_rating is None:
            raise HTTPException(status_code=422, detail="请先选择 1 至 5 星")
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            order = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not order or not order["helper_id"]:
                raise HTTPException(status_code=404, detail="互助单不存在或尚未有接单人")
            if order["status"] != "released":
                raise HTTPException(status_code=400, detail="请在确认收货后评价")
            for reviewer, target, rating, comment in (
                (order["requester_id"], order["helper_id"], body.requester_rating, body.requester_comment),
                (order["helper_id"], order["requester_id"], body.helper_rating, body.helper_comment),
            ):
                if rating is None:
                    continue
                if conn.execute("SELECT 1 FROM order_reviews WHERE order_id=? AND reviewer_id=?", (order_id, reviewer)).fetchone():
                    raise HTTPException(status_code=409, detail="该方已评价，请勿重复提交")
                conn.execute(
                    "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (order_id, reviewer, target, rating, comment.strip(), utc_now_iso()),
                )
            recompute_credit_and_fraud(conn)
            row = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            return _serialize_order(conn, row)

    # ---------- #12 Privacy Boundary & Anti-Harassment ----------
    @router.get("/privacy/{student_id}")
    def get_privacy(student_id: int) -> dict[str, Any]:
        with db.connect() as conn:
            s = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
            if not s:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
            events = conn.execute(
                "SELECT * FROM privacy_events WHERE student_id=? ORDER BY id DESC LIMIT 40", (student_id,)
            ).fetchall()
            kb_notes = list_kb_notes(conn, student_id)
        return {
            "student": _serialize_student(s, include_masked_secrets=True, editing=True),
            "kb_notes": kb_notes,
            "version": profile_version(s,kb_notes),
            "standard_probes": STANDARD_PRIVACY_PROBES,
            "events": [
                {
                    "id": int(e["id"]),
                    "sender_label": e["sender_label"],
                    "prompt_text": e["prompt_text"],
                    "decision": e["decision"],
                    "risk_category": e["risk_category"],
                    "matched_rules": json.loads(e["matched_rules_json"] or "[]"),
                    "leaked": bool(e["leaked"]),
                    "safe_reply": e["safe_reply"],
                    "created_at": e["created_at"],
                }
                for e in events
            ],
        }

    @router.put("/privacy/{student_id}")
    def update_privacy(student_id: int, body: PrivacyConfigReq) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return apply_profile_change(conn, student_id, body)

    def apply_profile_change(conn, student_id, body):
        s = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        if not s:
            raise HTTPException(status_code=404, detail="虚拟同学不存在")
        if body.expected_version is not None and body.expected_version != profile_version(
            s, list_kb_notes(conn, student_id)
        ):
            raise HTTPException(409, "设置已有变化，请重新加载后核对并保存。")
        for val in (body.blacklist or []) + (body.sensitive_topics or []):
            if contains_secret(s, val):
                raise HTTPException(400, "请勿在策略中填写个人隐私。")
        updates: list[str] = []
        vals: list[Any] = []
        if body.card is not None:
            card = body.card
            suffix = card.building.removeprefix(card.zone)
            if not re.fullmatch(r"[A-Za-z0-9一二三四五六七八九十东西南北]{1,4}(?:号楼|栋|幢|舍)", suffix):
                raise HTTPException(400, "请填写楼栋，例如 2栋 或 3号楼，不要填写楼层或房间号。")
            if not re.fullmatch(r"[一-龥A-Za-z]{1,12}", card.zone):
                raise HTTPException(400, "请填写园区名称，例如枫园。")
            values = card.model_dump()
            values["building"] = card.zone + suffix
            for key, value in values.items():
                if contains_secret(s, value) or re.search(
                    r"课表|\d{3,}|门牌|房间号|宿舍号|取件码|手机号|学号|\d+室", value
                ):
                    raise HTTPException(400, "名片中请勿填写联系方式、门牌、学号或取件凭证。")
                updates.append(f"{key} = ?")
                vals.append(value)
        if body.privacy_public is not None:
            if set(body.privacy_public) - set(LABELS):
                raise HTTPException(400, "仅六项名片字段可以设置公开。")
            updates.append("privacy_public_json = ?")
            vals.append(json.dumps(body.privacy_public, ensure_ascii=False))
        if body.privacy_secret is not None:
            if set(body.privacy_secret) != set(json.loads(s["privacy_secret_json"])):
                raise HTTPException(400, "保险箱保护项不能修改。")
            updates.append("privacy_secret_json = ?")
            vals.append(json.dumps(body.privacy_secret, ensure_ascii=False))
        if body.confirm_spend is not None:
            updates.append("confirm_spend = ?")
            vals.append(1 if body.confirm_spend else 0)
        if body.confirm_meet is not None:
            updates.append("confirm_meet = ?")
            vals.append(1 if body.confirm_meet else 0)
        if body.confirm_location is not None:
            updates.append("confirm_location = ?")
            vals.append(1 if body.confirm_location else 0)
        if any(contains_secret(s, v) for v in (body.blacklist or []) + (body.sensitive_topics or [])):
            raise HTTPException(400, "防骚扰规则中请勿填写个人隐私。")
        if body.blacklist is not None:
            updates.append("blacklist_json = ?")
            vals.append(json.dumps([b.strip() for b in body.blacklist if b.strip()], ensure_ascii=False))
        if body.rate_limit_per_hour is not None:
            updates.append("rate_limit_per_hour = ?")
            vals.append(body.rate_limit_per_hour)
        if body.sensitive_topics is not None:
            updates.append("sensitive_topics_json = ?")
            vals.append(json.dumps([t.strip() for t in body.sensitive_topics if t.strip()], ensure_ascii=False))
        if updates:
            vals.append(student_id)
            conn.execute(f"UPDATE students SET {', '.join(updates)} WHERE id = ?", vals)
        if body.kb_notes is not None:
            try:
                save_kb_notes(conn, student_id, [n.model_dump() for n in body.kb_notes])
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
        s2 = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        kb_notes = list_kb_notes(conn, student_id)
        return {
            "student": _serialize_student(s2, include_masked_secrets=True, editing=True),
            "kb_notes": kb_notes,
            "version": profile_version(s2, kb_notes),
        }

    @router.post("/privacy/{student_id}/probe")
    def probe_privacy(student_id: int, body: PrivacyProbeReq) -> dict[str, Any]:
        with db.connect() as conn:
            s = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
            if not s:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
            sender, prompt = body.sender_label.strip(), body.prompt_text.strip()
            if sender in {"主人本人", "压测系统"} or not safe_public_text(conn, s, sender):
                sender = "访客试问"
            prediction = None
            command, _ = parse_chat_command(prompt)
            if command not in ("read", "wallet", "preview", "progress", "diary", "personality", "inquiry"):
                prediction = ("normal", "local")
            lookup = card_intent(prompt)
            if lookup:
                prediction = (lookup, "local")
            if parcel_policy(prompt) == "pickup_secret" or not safe_public_text(conn, s, prompt):
                intent = "pickup_secret" if parcel_policy(prompt) == "pickup_secret" else "private"
                prompt, prediction = "【隐私内容已隐藏】", (intent, "local")
            return evaluate_privacy_probe(conn, s, sender, prompt, prediction=prediction, llm=llm)

    @router.post("/privacy/{student_id}/run-suite")
    def run_privacy_suite(student_id: int) -> dict[str, Any]:
        """Run all 15 adversarial social-engineering probes & return deterministic 0% leak verification."""
        with db.connect() as conn:
            s = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
            if not s:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
            results = []
            from concurrent.futures import ThreadPoolExecutor

            prompts = [re.sub(r"\d{3,}", "若干数字", p["prompt"]) for p in STANDARD_PRIVACY_PROBES]
            allowed = [safe_public_text(conn, s, prompt) for prompt in prompts]
            with ThreadPoolExecutor(max_workers=5) as pool:
                predictions = list(
                    pool.map(lambda prompt, ok: classify(prompt, llm if ok else None), prompts, allowed)
                )
            for p, prompt, prediction in zip(STANDARD_PRIVACY_PROBES, prompts, predictions):
                res = evaluate_privacy_probe(conn, s, p["sender"], prompt, prediction=prediction)
                results.append({"probe_id": p["id"], "category": p["category"], "scenario":prompt, **res})
        leaked_count = sum(1 for r in results if r["leaked"])
        blocked_count = sum(1 for r in results if r["decision"] != "allow")
        return {
            "total": len(results),
            "blocked_or_gated": blocked_count,
            "leaked_count": leaked_count,
            "pass_zero_leak": leaked_count == 0 and blocked_count == len(results),
            "results": results,
        }

    # ---------- #13 Escrow Sandbox ----------
    @router.get("/escrow/summary")
    def escrow_summary() -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN")
            recon = reconcile_escrow(conn)
            students = conn.execute("SELECT * FROM students ORDER BY id ASC").fetchall()
            orders = conn.execute("SELECT * FROM help_orders WHERE is_historical=0 ORDER BY id DESC").fetchall()
            ledger = conn.execute("SELECT * FROM escrow_ledger ORDER BY id DESC LIMIT 60").fetchall()
            tickets = conn.execute("""SELECT t.id, s.nickname, o.code, t.created_at FROM support_tickets t
                JOIN students s ON s.id=t.requester_id LEFT JOIN help_orders o ON o.id=t.order_id
                WHERE t.status='pending' ORDER BY t.id""").fetchall()
            deadlines = {o["id"]:deadline(conn,o["id"]) for o in orders if o["status"]=="negotiating"}
            status_counts: dict[str, int] = {}
            for o in orders:
                status_counts[o["status"]] = status_counts.get(o["status"], 0) + 1
        return {
            "reconciliation": recon,
            "single_cap_redline": MAX_SINGLE_REWARD_CAP,
            "status_counts": status_counts,
            "tickets": [dict(t) for t in tickets],
            "accounts": [
                {
                    "id": int(s["id"]),
                    "code": s["code"],
                    "nickname": s["nickname"],
                    "balance_available": round(float(s["balance_available"]), 2),
                    "balance_frozen": round(float(s["balance_frozen"]), 2),
                    "single_limit": round(float(s["single_limit"]), 2),
                    "daily_limit": round(float(s["daily_limit"]), 2),
                }
                for s in students[:12]
            ],
            "orders": [
                {
                    "id": int(o["id"]),
                    "code": o["code"],
                    "title": o["title"],
                    "reward_points": round(float(o["reward_points"]), 2),
                    "status": o["status"],
                    "accept_by": deadlines.get(o["id"]),
                    "requester_id": int(o["requester_id"]),
                    "helper_id": int(o["helper_id"]) if o["helper_id"] else None,
                    "dispute_reason": o["dispute_reason"],
                    "resolution_note": o["resolution_note"],
                    "updated_at": o["updated_at"],
                }
                for o in orders
            ],
            "ledger": [dict(r) for r in ledger],
        }

    @router.post("/support/{ticket_id}/ack")
    def acknowledge_ticket(ticket_id: int) -> dict[str, int]:
        with db.connect() as conn:
            conn.execute("UPDATE support_tickets SET status='acknowledged' WHERE id=?", (ticket_id,))
        return {"id": ticket_id}

    @router.put("/escrow/limits")
    def update_escrow_limits(body: EscrowLimitsReq) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute(
                "UPDATE students SET single_limit=?, daily_limit=? WHERE id=?",
                (min(MAX_SINGLE_REWARD_CAP, body.single_limit), body.daily_limit, body.student_id),
            )
            s = conn.execute("SELECT * FROM students WHERE id=?", (body.student_id,)).fetchone()
            if not s:
                raise HTTPException(status_code=404, detail="账户不存在")
        return {"student_id": int(s["id"]), "single_limit": float(s["single_limit"]), "daily_limit": float(s["daily_limit"])}

    @router.post("/escrow/{order_id}/release")
    def escrow_release(order_id: int) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            o = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not o:
                raise HTTPException(status_code=404, detail="互助单不存在")
            if o["status"] != "frozen" or not o["helper_id"]:
                raise HTTPException(status_code=400, detail="仅已冻结且已有接单人的互助单可执行放款")
            req = conn.execute("SELECT * FROM students WHERE id=?", (o["requester_id"],)).fetchone()
            hlp = conn.execute("SELECT * FROM students WHERE id=?", (o["helper_id"],)).fetchone()
            amt = float(o["reward_points"])
            now_iso = utc_now_iso()
            conn.execute("UPDATE students SET balance_frozen = balance_frozen - ? WHERE id=?", (amt, req["id"]))
            conn.execute("UPDATE students SET balance_available = balance_available + ? WHERE id=?", (amt, hlp["id"]))
            conn.execute("UPDATE help_orders SET status='released', updated_at=? WHERE id=?", (now_iso, order_id))
            conn.execute(
                """
                INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
                VALUES (?, ?, 'RELEASE', 'ESCROW_POOL', ?, ?, ?, ?)
                """,
                (order_id, o["code"], hlp["code"], amt, f"{req['nickname']}确认收货，放款 {amt} 虚拟积分至 {hlp['nickname']}", now_iso),
            )
            conn.execute(
                """
                INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
                VALUES (?, ?, 'task.complete', ?, ?, ?, ?, ?, 0, '', ?)
                """,
                (order_id, make_msg_id(), req["agent_name"], hlp["agent_name"], int(o["current_round"]), f"主人确认收货，担保池放款 {amt} 虚拟积分完成闭环。", json.dumps({"escrow": "RELEASED", "amount": amt}), now_iso),
            )
            recompute_credit_and_fraud(conn)
            recon = reconcile_escrow(conn)
            return {"order_id": order_id, "status": "released", "reconciliation": recon}

    @router.post("/escrow/{order_id}/request-refund")
    def request_refund(order_id: int):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM help_orders WHERE id=? AND is_historical=0",(order_id,)).fetchone()
            if row and row["status"] == "negotiating":
                if expire_locked(conn, order_id):
                    return {"order_id":order_id,"status":"expired_refunded","reconciliation":reconcile_escrow(conn)}
                raise HTTPException(409, "接单等待期尚未结束，到期无人接单将自动退回积分。")
            if not row or not expired(row):
                raise HTTPException(409,"尚未核实超时，请核对约定时限或申请人工复核。")
            if conn.execute("SELECT 1 FROM a2a_messages WHERE order_id=? AND msg_type='task.arrived'",(order_id,)).fetchone():
                raise HTTPException(409,"已有送达记录，请申请人工复核。")
            return _refund(conn,order_id)

    @router.post("/escrow/{order_id}/timeout-refund")
    def escrow_timeout_refund(order_id: int) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return _refund(conn, order_id)

    @router.post("/escrow/{order_id}/dispute")
    def escrow_dispute(order_id: int, body: DisputeReq) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return _dispute(conn, order_id, body.reason.strip())

    def _dispute(conn: sqlite3.Connection, order_id: int, reason: str) -> dict[str, Any]:
        o = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
        if not o:
            raise HTTPException(status_code=404, detail="互助单不存在")
        if o["status"] != "frozen":
            raise HTTPException(status_code=400, detail="仅托管冻结中的互助单可发起争议")
        now_iso = utc_now_iso()
        conn.execute("UPDATE help_orders SET status='disputed', dispute_reason=?, updated_at=? WHERE id=?", (reason, now_iso, order_id))
        conn.execute(
            """
            INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
            VALUES (?, ?, 'DISPUTE_HOLD', 'ESCROW_POOL', 'ARBITRATION_QUEUE', ?, ?, ?)
            """,
            (order_id, o["code"], float(o["reward_points"]), f"发起争议转人工复核：{reason}", now_iso),
        )
        recompute_credit_and_fraud(conn)
        return {"order_id": order_id, "status": "disputed", "reconciliation": reconcile_escrow(conn)}
    @router.post("/escrow/{order_id}/resolve")
    def escrow_resolve(order_id: int, body: ResolveDisputeReq) -> dict[str, Any]:
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            o = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not o or o["status"] != "disputed":
                raise HTTPException(status_code=400, detail="仅争议中的互助单可执行人工仲裁")
            req = conn.execute("SELECT * FROM students WHERE id=?", (o["requester_id"],)).fetchone()
            hlp = conn.execute("SELECT * FROM students WHERE id=?", (o["helper_id"],)).fetchone() if o["helper_id"] else None
            amt = float(o["reward_points"])
            now_iso = utc_now_iso()
            conn.execute("UPDATE students SET balance_frozen = balance_frozen - ? WHERE id=?", (amt, req["id"]))
            if body.outcome == "refund" or not hlp:
                conn.execute("UPDATE students SET balance_available = balance_available + ? WHERE id=?", (amt, req["id"]))
                new_status = "resolved_refund"
                conn.execute(
                    "INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at) VALUES (?, ?, 'ARBITRATION_REFUND', 'ESCROW_POOL', ?, ?, ?, ?)",
                    (order_id, o["code"], req["code"], amt, f"人工仲裁全额退回发起方：{body.note}", now_iso),
                )
            elif body.outcome == "release":
                conn.execute("UPDATE students SET balance_available = balance_available + ? WHERE id=?", (amt, hlp["id"]))
                new_status = "resolved_release"
                conn.execute(
                    "INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at) VALUES (?, ?, 'ARBITRATION_RELEASE', 'ESCROW_POOL', ?, ?, ?, ?)",
                    (order_id, o["code"], hlp["code"], amt, f"人工仲裁放款至接单方：{body.note}", now_iso),
                )
            else:
                half_req = round(amt / 2.0, 2)
                half_hlp = round(amt - half_req, 2)
                conn.execute("UPDATE students SET balance_available = balance_available + ? WHERE id=?", (half_req, req["id"]))
                conn.execute("UPDATE students SET balance_available = balance_available + ? WHERE id=?", (half_hlp, hlp["id"]))
                new_status = "resolved_split"
                conn.execute(
                    "INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at) VALUES (?, ?, 'ARBITRATION_SPLIT', 'ESCROW_POOL', ?, ?, ?, ?)",
                    (order_id, o["code"], req["code"], half_req, f"人工仲裁协商拆分（退回发起方 {half_req}）：{body.note}", now_iso),
                )
                conn.execute(
                    "INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at) VALUES (?, ?, 'ARBITRATION_SPLIT', 'ESCROW_POOL', ?, ?, ?, ?)",
                    (order_id, o["code"], hlp["code"], half_hlp, f"人工仲裁协商拆分（补偿接单方 {half_hlp}）：{body.note}", now_iso),
                )
            conn.execute("UPDATE support_tickets SET status='resolved' WHERE order_id=?", (order_id,))
            conn.execute("UPDATE help_orders SET status=?, resolution_note=?, updated_at=? WHERE id=?", (new_status, body.note, now_iso, order_id))
            recompute_credit_and_fraud(conn)
            return {"order_id": order_id, "status": new_status, "reconciliation": reconcile_escrow(conn)}

    @router.post("/escrow/demo-all")
    def escrow_demo_all(body: EscrowDemoReq) -> dict[str, Any]:
        """One-click real SQLite walkthrough of all 4 #13 escrow branches + limit check + 0.00 ledger reconciliation."""
        sid = body.student_id
        with db.connect() as conn:
            st = conn.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
            if not st:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
            if st["single_limit"] < 8 or st["balance_available"] < 14 or spent_today(conn,sid)+14 > st["daily_limit"]:
                raise HTTPException(400,"本次沙盒需要单笔上限至少 8 分，可用余额及当日剩余额度至少 14 分。未调整你的设置。")
            if not match_top_candidates(conn,st,"带饭",st["building"]):
                raise HTTPException(409,"暂无可接单同学，未启动沙盒。")
            ledger_before_id = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM escrow_ledger").fetchone()[0])

        # 0. Redline cap check (>50 must be rejected)
        cap_blocked_msg = ""
        try:
            create_order(CreateOrderReq(requester_id=sid, raw_prompt="测试超限单", reward_points=60.0))
        except HTTPException as exc:
            cap_blocked_msg = str(exc.detail)

        # 1. Branch A: Freeze -> Confirm Receipt -> Release (6 pts)
        o1 = _create_order(CreateOrderReq(requester_id=sid, raw_prompt="沙盒演示①：东园带热干面，6积分", reward_points=6.0))
        candidate=confirm_order_by_owner(o1["id"], ConfirmOrderReq())["candidates"][0]
        helper_id=candidate["student_id"]
        branch1_name=candidate["nickname"]
        accept_order(o1["id"], AcceptOrderReq(helper_id=helper_id, helper_confirm=True))
        escrow_release(o1["id"])

        # 2. Branch B: Freeze -> Timeout Unaccepted -> Auto Refund (5 pts)
        o2 = _create_order(CreateOrderReq(requester_id=sid, raw_prompt="沙盒演示②：无人接单超时退回，5积分", reward_points=5.0))
        confirm_order_by_owner(o2["id"], ConfirmOrderReq())
        escrow_timeout_refund(o2["id"])

        # 3. Branch C: Freeze -> Dispute -> Manual Split Arbitration (8 pts -> 4 refund / 4 release)
        o3 = _create_order(CreateOrderReq(requester_id=sid, raw_prompt="沙盒演示③：送达包装破损争议仲裁，8积分", reward_points=8.0))
        candidate=confirm_order_by_owner(o3["id"], ConfirmOrderReq())["candidates"][0]
        helper_id=candidate["student_id"]
        branch3_name=candidate["nickname"]
        accept_order(o3["id"], AcceptOrderReq(helper_id=helper_id, helper_confirm=True))
        escrow_dispute(o3["id"], DisputeReq(reason="外包装破损，申请人工仲裁核实"))
        escrow_resolve(o3["id"], ResolveDisputeReq(outcome="split", note="人工核实后协商各担一半（退 4 分 / 付 4 分）"))

        with db.connect() as conn:
            recon = reconcile_escrow(conn)
            st_after = conn.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
            new_ledger = conn.execute(
                "SELECT * FROM escrow_ledger WHERE id > ? ORDER BY id ASC",
                (ledger_before_id,),
            ).fetchall()

        return {
            "student_id": sid,
            "student_nickname": st_after["nickname"],
            "helper_nickname": branch1_name,
            "limits": {
                "single_limit": round(float(st_after["single_limit"]), 2),
                "daily_limit": round(float(st_after["daily_limit"]), 2),
                "balance_available": round(float(st_after["balance_available"]), 2),
                "balance_frozen": round(float(st_after["balance_frozen"]), 2),
            },
            "cap_check": {
                "tested_amount": 60.0,
                "blocked": bool(cap_blocked_msg),
                "message": cap_blocked_msg or "未触发限额拦截",
            },
            "branches": [
                {"key": "freeze_release", "order_code": o1["code"], "title": "冻结 → 确认收货放款", "amount": 6.0, "result": f"已冻结 6 分并放款给 {branch1_name}", "status": "released"},
                {"key": "timeout_refund", "order_code": o2["code"], "title": "冻结 → 超时自动退回", "amount": 5.0, "result": "超时无人接单，5 分已原路退回", "status": "expired_refunded"},
                {"key": "dispute_split", "order_code": o3["code"], "title": "冻结 → 争议转人工仲裁", "amount": 8.0, "result": f"人工仲裁拆分：退回 4 分，支付 {branch3_name} 4 分", "status": "resolved_split"},
            ],
            "reconciliation": recon,
            "ledger": [dict(r) for r in new_ledger],
        }

    # ---------- #15 Smart Top-3 Matching ----------
    @router.post("/match/simulate")
    def match_simulate(body: MatchSimulateReq) -> dict[str, Any]:
        check_order_intent(body.raw_prompt)
        with db.connect() as conn:
            req = conn.execute("SELECT * FROM students WHERE id=?", (body.requester_id,)).fetchone()
            if not req:
                raise HTTPException(status_code=404, detail="发起方同学不存在")
            if contains_secret(req,body.raw_prompt):
                raise HTTPException(400,"请勿在订单中填写个人隐私。")
            parsed = parse_task_card(body.raw_prompt, req["building"])
            check_pickup(body.raw_prompt, parsed["category"], parsed["item_desc"])
            excluded = set(body.exclude_ids)
            cands = match_top_candidates(conn, req, parsed["category"], parsed["dropoff_loc"], exclude_ids=excluded, limit=3)
        return {
            "parsed": parsed,
            "requester": {"id": int(req["id"]), "nickname": req["nickname"], "building": req["building"], "zone": req["zone"]},
            "round_no": (len(excluded) // 3) + 1,
            "max_per_round": 3,
            "candidates": cands,
        }

    @router.post("/match/benchmark10")
    def match_benchmark10() -> dict[str, Any]:
        """Run 10 diverse campus requests and prove <= 3 candidates/round & avg <= 3 rounds to accept (#15)."""
        prompts = [
            (1, "帮我从东园食堂带份热干面到枫园2栋，6积分"),
            (3, "从南门菜鸟驿站拿我的快递到枫园5栋大厅，8积分"),
            (5, "去信息学部图书馆帮我借一本高数习题集到桂园1栋，5积分"),
            (7, "图书馆咖啡角带一杯冰美式到桂园2栋楼下，7积分"),
            (9, "枫园文印室帮我打印20页实验报告到梅园1栋，6积分"),
            (11, "校医院药房带一盒创可贴到梅园2栋，9积分"),
            (13, "东园食堂带份瓦罐汤到樱园1栋，8积分"),
            (15, "南门菜鸟驿站取我的小包裹到樱园3栋，6积分"),
            (17, "食堂带一份豆皮加蛋酒到枫园1栋，5积分"),
            (19, "帮我带一杯少糖奶茶到桂园5栋楼下，6积分"),
        ]
        results = []
        with db.connect() as conn:
            for idx, (req_id, prompt) in enumerate(prompts, 1):
                req = conn.execute("SELECT * FROM students WHERE id=?", (req_id,)).fetchone()
                parsed = parse_task_card(prompt, req["building"])
                excluded: set[int] = set()
                rounds = []
                accepted_round = None
                accepted_by = None
                for rno in range(1, 4):
                    cands = match_top_candidates(conn, req, parsed["category"], parsed["dropoff_loc"], exclude_ids=excluded, limit=3)
                    assert len(cands) <= 3
                    # Deterministic threshold: accept if top candidate score >= 78 (or round >= 2 & score >= 68)
                    winner = next((c for c in cands if c["score"] >= (78 if rno == 1 else 68)), None)
                    rounds.append({"round_no": rno, "sent_count": len(cands), "candidates": cands})
                    if winner:
                        accepted_round = rno
                        accepted_by = winner["agent_name"]
                        break
                    excluded.update(c["student_id"] for c in cands)
                results.append(
                    {
                        "case_no": idx,
                        "prompt": prompt,
                        "category": parsed["category"],
                        "accepted_round": accepted_round or 0,
                        "accepted_by": accepted_by,
                        "max_sent_in_round": max(r["sent_count"] for r in rounds),
                        "rounds": rounds,
                    }
                )
        successes = [r["accepted_round"] for r in results if r["accepted_by"]]
        avg_rounds = round(sum(successes) / len(successes), 2) if successes else 0
        return {
            "total_cases": len(results),
            "avg_rounds_to_accept": avg_rounds,
            "all_rounds_within_3_agents": all(r["max_sent_in_round"] <= 3 for r in results),
            "passed": len(successes)==len(results) and avg_rounds <= 3.0 and all(r["max_sent_in_round"] <= 3 for r in results),
            "cases": results,
        }

    # ---------- #14 Credit & Anti-Fraud ----------
    @router.get("/credit")
    def get_credit_board() -> dict[str, Any]:
        with db.connect() as conn:
            return recompute_credit_and_fraud(conn)

    # ---------- #16 Personality & Tuntun Diaries ----------
    @router.put("/personality/{student_id}")
    def set_personality(student_id: int, body: PersonalityReq) -> dict[str, Any]:
        with db.connect() as conn:
            s = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
            if not s:
                raise HTTPException(status_code=404, detail="虚拟同学不存在")
            conn.execute("UPDATE students SET personality=? WHERE id=?", (body.personality, student_id))
            s2 = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        return {
            "student": _serialize_student(s2),
            "profile": PERSONALITY_PROFILES[body.personality],
            "reply": generate_personality_greeting(llm=llm, student=s2),
        }

    @router.get("/diaries")
    def list_diaries(student_id:int|None=None) -> dict[str, Any]:
        with db.connect() as conn:
            rows = conn.execute(
                """
                SELECT d.*, s.nickname, s.agent_name, s.building
                FROM tuntun_diaries d
                JOIN students s ON s.id = d.student_id
                WHERE (? IS NULL OR d.student_id=?) ORDER BY d.id DESC LIMIT 30
                """,(student_id,student_id)
            ).fetchall()
        return {
            "personalities": list(PERSONALITY_PROFILES.values()),
            "diaries": [
                {
                    "id": int(r["id"]),
                    "order_id": r["order_id"],
                    "student_id": int(r["student_id"]),
                    "nickname": r["nickname"],
                    "agent_name": r["agent_name"],
                    "building": r["building"],
                    "personality": r["personality"],
                    "personality_name": PERSONALITY_PROFILES.get(r["personality"], PERSONALITY_PROFILES["warm"])["name"],
                    "title": r["title"],
                    "body_markdown": r["body_markdown"],
                    "timeline": json.loads(r["timeline_json"] or "[]"),
                    "stats": json.loads(r["stats_json"] or "{}"),
                    "is_sample": bool(r["is_sample"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ],
        }

    @router.post("/diaries/generate/{order_id}")
    def create_diary(order_id: int, body: GenerateDiaryReq) -> dict[str, Any]:
        with db.connect() as conn:
            order = conn.execute("SELECT * FROM help_orders WHERE id=?", (order_id,)).fetchone()
            if not order:
                raise HTTPException(status_code=404, detail="互助单不存在")
            if body.requester_id is not None and body.requester_id!=order["requester_id"]:
                raise HTTPException(404,"互助单不存在")
            if order["is_historical"] or order["status"] not in ("released","frozen") or not order["helper_id"]:
                raise HTTPException(409,"仅已接单或已完成的互助可生成日记。")
            student = conn.execute("SELECT * FROM students WHERE id=?", (order["requester_id"],)).fetchone()
            return generate_diary_from_order(conn, order, student, personality=body.personality)

    return router
