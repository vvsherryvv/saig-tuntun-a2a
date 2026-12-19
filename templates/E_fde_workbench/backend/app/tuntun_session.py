"""Bounded server-side conversation references. Only the current utterance grants authority."""

import json
import re
import time
from collections import deque
from contextlib import contextmanager
import hashlib
from dataclasses import dataclass, field
from threading import RLock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.tuntun_agent import _persona_prompt
from backend.app.tuntun_kb import safe_public_text
from backend.app.tuntun_orders import select_order
from backend.app.tuntun_facts import TOPICS, TOPIC_DESCRIPTIONS


@dataclass
class Session:
    turns: deque = field(default_factory=lambda: deque(maxlen=128))
    orders: dict = field(default_factory=dict)
    focus: int | None = None
    pending: str = ""
    context: dict | None = None

    def remember(self, result, conversation):
        self.context = result.get("context")
        for updated in result.get("orders", []):
            self.orders[updated["id"]] = updated["draft_version"]
            self.focus = None
        order = result.get("order")
        if order:
            self.focus = order["id"]
            self.orders[self.focus] = order.get("draft_version")
            if len(self.orders) > 32:
                del self.orders[next(iter(self.orders))]
        if conversation:
            self.turns.append(conversation)


class Sessions:
    """Serialise same-session turns without holding SQLite open during inference."""

    def __init__(self, db):
        self.db = db
        self.locks = [RLock() for _ in range(256)]

    @contextmanager
    def open(self, body, *, save=False, clear=False):
        uid = body.requester_id
        token = hashlib.sha256(body.session_id.encode()).hexdigest()
        with self.locks[int(token[:2], 16)]:
            with self.db.connect() as conn:
                conn.execute(
                    "DELETE FROM chat_memory WHERE updated_at < ?",
                    (int(time.time()) - 30 * 86400,),
                )
                if clear:
                    conn.execute(
                        "DELETE FROM chat_memory WHERE student_id=? AND session_hash=?",
                        (uid, token),
                    )
                row = conn.execute(
                    "SELECT payload FROM chat_memory WHERE student_id=? AND session_hash=?",
                    (uid, token),
                ).fetchone()
            session = Session()
            if row:
                data = json.loads(row["payload"])
                session.turns.extend(data["turns"])
                session.orders = dict(data["orders"])
                session.focus = data["focus"]
                session.context = data["context"]
                session.pending = data.get("pending", "")
            yield session
            if save:
                with self.db.connect() as conn:
                    student = conn.execute(
                        "SELECT * FROM students WHERE id=?", (uid,)
                    ).fetchone()
                    if not student:
                        return
                    _, turns = snapshot(conn, student, session)
                    state = dict(
                        turns=turns,
                        orders=list(session.orders.items())[-32:],
                        focus=session.focus,
                        context=session.context,
                        pending=session.pending if safe_public_text(conn,student,session.pending) else "",
                    )
                    conn.execute(
                        """INSERT INTO chat_memory VALUES(?,?,?,?)
                        ON CONFLICT(student_id,session_hash) DO UPDATE SET
                        payload=excluded.payload,updated_at=excluded.updated_at""",
                        (
                            uid,
                            token,
                            json.dumps(state, ensure_ascii=False),
                            int(time.time()),
                        ),
                    )


def relevant_history(history, text):
    """Retrieve older turns by character bigram similarity, preserving chronology."""
    if len(history) <= 12:
        return history

    def grams(value):
        value = re.sub(r"[^\w]+", "", value.lower())
        return set(zip(value, value[1:]))

    query = grams(text)
    scores = []
    for i, (q, a) in enumerate(history[:-12]):
        words = grams(q) | grams(a[:180])
        weight = len(words & query) / max(1, len(words)) ** 0.5
        if weight:
            scores.append((weight, i))
    selected = sorted(i for _, i in sorted(scores, reverse=True)[:8])
    return [history[i] for i in selected] + history[-12:]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal["reward", "pickup", "dropoff", "deadline"]
    value: str = Field(min_length=1, max_length=32)
    evidence: str = Field(min_length=1, max_length=600)


class EditGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int = Field(ge=1, le=32, strict=True)
    anchor: str = Field(min_length=1, max_length=80)
    changes: list[Change] = Field(min_length=1, max_length=4)


class Route(BaseModel):
    """This type has no write payload. Orders still require a separate plan."""

    model_config = ConfigDict(extra="forbid")
    intent: Literal["query", "profile", "chat", "recall", "direct", "clarify", "orders"]
    fields: list[
        Literal["nickname", "zone", "building", "major", "hobbies", "food"]
    ] = Field(default_factory=list, max_length=6)
    name: str = ""
    index: int = Field(default=0, ge=0, le=32)
    topics: list[str] = Field(default_factory=list, max_length=8)
    reply: str = ""
    focus: str = "all"


class Plan(BaseModel):
    groups: list[EditGroup] = Field(default_factory=list, max_length=32)
    model_config = ConfigDict(extra="forbid")
    intent: Literal[
        "direct",
        "chat",
        "create",
        "query",
        "edit",
        "batch",
        "clarify",
        "recall",
        "profile",
    ]
    fields: list[
        Literal["nickname", "zone", "building", "major", "hobbies", "food"]
    ] = Field(default_factory=list, max_length=6)
    target: Literal[
        "named", "first", "last", "current", "other", "all", "none", "ordinal"
    ] = "none"
    name: str = ""
    index: int = Field(default=0, ge=0, le=32)
    changes: list[Change] = Field(default_factory=list, max_length=4)
    topics: list[str] = Field(default_factory=list, max_length=8)
    request: str = ""
    reply: str = ""
    focus: str = "all"


def snapshot(conn, student, session):
    uid = student["id"]
    rows = [select_order(conn, uid, oid=oid) for oid in session.orders]
    rows = [r for r in rows if r]
    history = [
        turn
        for turn in session.turns
        if all(safe_public_text(conn, student, t) for t in turn)
    ]
    return rows, history


def route_turn(llm, student, text, history, previous):
    """Choose the domain without exposing the draft list or granting write access."""
    topic = (
        "刚处理了具体草稿，订单指代和追问其他单请使用orders"
        if previous == "draft"
        else TOPIC_DESCRIPTIONS.get(previous, previous)
    )
    system = _persona_prompt(student) + (
        "明确的改单要求即使附带问句和禁止其他操作的限制，仍选orders。讨论可行性、影响、假设或原因均为query，不要按提及的订单查进度。先理解当前问题属于什么对象，只返回JSON。上轮主题是"
        + previous
        + " "
        + topic
        + "。"
        "历史仅供消解指代。用户可随时切换话题。追问优先延续刚才的问题，不能凭历史推断用户要操作订单。"
        "intent只能选以下一种："
        "orders：明确发起互助、修改草稿、查询具体订单或订单列表，含与其他问题混合的订单指令。查询某件物品的取送地点、金额、时限、进度一律为orders，即使历史有同名聊天也禁止recall。同时给出name为本轮明确指向订单的原文短语。"
        "query：查询平台事实或规则，topics数组指定所有相关数据源。平台通用规则与具体订单进度不同。"
        + json.dumps(TOPIC_DESCRIPTIONS, ensure_ascii=False)
        + "省略主语、宾语或只说对方、他们、这个时，优先延续上一轮业务主题，追问规则的后续条件仍是query。"
        "focus可选daily每日额度,single单笔,rate履约率,rank排名原因,compose写日记,all。"
        "候选排名、日记、创作中的序号属于当前主题。查询第几位候选人时用intent=query,topics=[match]加index，从1起。"
        "如果同时查名片和其他业务数据，使用query同时给出fields与topics。profile：读取本人名片，fields数组指定nickname昵称、zone园区、building楼栋、major专业、hobbies兴趣爱好、food饮食偏好。"
        "recall：询问之前问过的数值、当时的答复或创作内容时使用，index为历史问答序号，从1起。追问业务细节应重新query。"
        "chat：常识、创作、改写、比较等非平台话题，用reply直接答复，不编造平台事实，不声称执行了操作。严格遵守字数、数量和格式，仅输出所需内容。"
        "direct：笔记检索或专用命令。clarify：无法理解。只返回所需字段。"
    )
    system += (
        "返回对象必须有intent键。按以下JSON Schema输出，只有chat才写reply。"
        + json.dumps(
            Route.model_json_schema(), ensure_ascii=False, separators=(",", ":")
        )
    )
    return _structured_turn(llm, system, text, history, None)


def plan_turn(llm, student, text, history, last_topic, references):
    system = _persona_prompt(student) + (
        "你是校园互助会话计划器。只处理当前请求，历史仅用于消解指代，绝不重复执行。只输出JSON对象。"
        "订单索引只供消解指代。查询曾提及的物品、取送情况、订单内容一律用query和progress，绝不能用recall。历史记录是按时间排序的闲聊和既往业务查询问答对，和订单、日记无关。要求回忆先前聊天答案时必须用intent=recall,index为从1开始的问答序号。"
        "创作时严格遵守字数及格式要求，输出前逐字计数，不要解释或加语气词。"
        "仅查询当前用户自己的名片资料时用intent=profile，fields为所问字段数组：nickname昵称、zone园区、building楼栋、major专业、hobbies兴趣爱好、food饮食偏好。"
        "不猜测用户信息，不回答查不到，交由本地授权读取。未问名片时不要输出fields。创作、学科咨询、订单和第三人资料不属于profile。"
        "字段 intent=direct(单一原有命令、名片/笔记/隐私操作、取消退款、平台咨询等交给专用流程),"
        "chat(非平台日常聊天写作，reply直接回答，禁止声称执行操作),create(明确新委托，不因缺少取送点或酬谢变成旧单修改，request逐字复制本轮完整委托部分含全部字段，剔除附加查询),"
        "query(回顾之前的订单、查询平台数据),edit(明确修改已有草稿),clarify(不明确或不能完整执行)。"
        "target必须是字符串，name是同级字段。只出现一张订单的修改时即使同时查多项仍为edit。"
        "订单引用target=named(原文指明物品、单号，name只填原文物品名或单号),ordinal(按第几单引用，index从1开始),first(最早),last(最新),current(当前),other(另一单),all(多单查询),none(不涉及订单)。"
        'edit必须给changes数组，每个元素为{"field":"reward或pickup或dropoff或deadline","value":"原文新值","evidence":"原文对应指令片段"}。'
        "多单共用单位时每个value只取对应原文数字，evidence可共用完整并列短句。涉及修改多张已有草稿时必须intent=batch，顶层changes为空数组，target为all，groups为数组，每单一组，格式"
        '{"index":订单索引中的整数序号,"anchor":"当前原文中指向该单的物品名、单号或序数等短语","changes":[与edit同格式]}。'
        "只修改一张时用edit。限制其他操作不否定独立修改指令，不动的订单不列入修改。即使中间有问句也要收集所有修改和topics。每个evidence取包含动作和新值的最短连续原文，不能包含无关问句。"
        "批量修改时如果还有普通知识问题，在reply中仅回答这个问题，不能描述订单操作。"
        "每项单独提取，金额含积分单位，地点只含地名，时限含内或前。查询、条件句、否定、举例不能作为写入依据。"
        "topics是所有附加查询的英文数组，create/edit/batch也可同时附带多个查询。如还查询主人名片，把相应字段一并放入fields，profile不是topic。"
        "wallet余额和额度,credit信用履约,escrow托管规则,fraud刷分,match候选,expand换批,diary日记,personality当前性格,visibility可见范围,reviews评价,progress订单状态。"
        "focus可选daily,single,rate,rank,compose,all。不要输出其他字段。"
        "无法拆清、要求同时确认付款或同时做修改草稿以外的写操作时选clarify。上一轮主题为"
        + last_topic
    )
    system += (
        "pickup仅指起点取货处，dropoff为终点即交接点。证据必须逐字连续复制，"
        "若多个金额共用积分单位，所有对应修改共享完整原文为证据。"
    )
    return _structured_turn(llm, system, text, history, references)


def _structured_turn(llm, system, text, history, references):
    # Retry only inference, never any operation or database transaction.
    for attempt in range(2):
        plan = _infer(llm, system, text, history, references)
        if plan is not None:
            return plan
        system += "上次未得到有效结构。严格使用指定枚举和字段，省略无关字段，不要输出Markdown。"
    return None


def _infer(llm, system, text, history, references):
    try:
        res = llm.chat(
            messages=[
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            **(
                                {"订单索引": references}
                                if references is not None
                                else {}
                            ),
                            "历史记录": [
                                (
                                    q,
                                    (
                                        "本机业务记录：回顾当时结果用recall，查询现状用query"
                                        if a.startswith("【当时查询记录】")
                                        else a
                                    ),
                                )
                                for q, a in history
                            ],
                            "当前请求": text,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            temperature=0,
            json_mode=True,
            max_tokens=2400,
        )
        if res.get("ok"):
            data = json.loads(res["content"])
            # Profile reads have a dedicated validated field list. Accept a redundant
            # domain tag only when that list is present. Unknown domains still fail.
            if data.get("fields") and isinstance(data.get("topics"),list):
                data["topics"] = [t for t in data["topics"] if t != "profile"]
            if references is None and "type" in data and "intent" not in data:
                data["intent"] = data.pop("type")
            # The router may encode a single read as its topic directly.
            # Normalize only registered read tools, never infer a write.
            if (
                references is None
                and data.get("intent") in TOPICS
                and not data.get("topics")
            ):
                data["topics"] = [data["intent"]]
                data["intent"] = "query"
            if references is None:
                if data.get("intent") in (
                    "edit",
                    "batch",
                    "create",
                    "progress",
                ) or "progress" in (data.get("topics") or []):
                    return Route(intent="orders")
                route = Route.model_validate(data)
                if route.intent == "query" and not route.topics:
                    return None
                if all(t in TOPIC_DESCRIPTIONS for t in route.topics):
                    return route
                return None
            if data.get("intent") == "batch" and data.get("groups"):
                flat = [c for group in data["groups"] for c in group["changes"]]
                if data.get("changes") and all(c in flat for c in data["changes"]):
                    data["changes"] = []
                for c in flat:
                    if c["field"] == "reward" and c["value"] not in c["evidence"]:
                        c["value"] = re.sub(r"(?:虚拟)?积分$", "", c["value"])
            if isinstance(data.get("target"), dict):
                ref = data["target"]
                if set(ref) - {"type", "name"}:
                    return None
                data["target"] = ref["type"]
                data["name"] = ref.get("name", "")
            plan = Plan.model_validate(data)
            if references is not None:
                edits = plan.changes + [c for g in plan.groups for c in g.changes]
                for change in edits:
                    if plan.groups and (
                        change.evidence not in text
                        or change.value not in change.evidence
                    ):
                        return None
                    if change.field in ("pickup", "dropoff"):
                        # Explicit field labels take priority over a generated slot name.
                        prefix = change.evidence.partition(change.value)[0]
                        labels = re.findall(
                            "取货点|取件点|取餐点|交接点|目的地|送达点", prefix
                        )
                        if labels:
                            change.field = (
                                "pickup" if labels[-1].startswith("取") else "dropoff"
                            )
            if all(t in TOPICS and t != "style" for t in plan.topics):
                return plan
    except (ValueError, RuntimeError, TypeError, KeyError, OSError, AttributeError):
        pass
    return None


def resolve(plan, rows, session, text):
    if not rows:
        return []
    target = plan.target
    codes = re.findall(r"TT-\d+-\d+", text.upper())
    if codes:
        return [r for r in rows if r["code"] in codes]
    explicit = [r for r in rows if r["item_desc"] in text]
    if explicit and target != "all":
        if target == "first":
            return explicit[:1]
        if target == "last":
            return explicit[-1:]
        return explicit
    if target == "ordinal":
        return rows[plan.index - 1 : plan.index] if plan.index else []
    if target == "named":
        return [
            r
            for r in rows
            if plan.name and plan.name in text and plan.name in r["item_desc"]
        ]
    if target == "all":
        return rows
    if target == "first":
        return rows[:1]
    if target == "last":
        return rows[-1:]
    if target == "other":
        return [r for r in rows if session.focus and r["id"] != session.focus]
    if target == "current" or len(rows) == 1:
        return [r for r in rows if r["id"] == session.focus]
    return []


def group_targets(groups, text, rows):
    """Map model indices only onto this session's original ordered snapshot."""
    if len(groups) < 2 or len({g.index for g in groups}) != len(groups):
        raise ValueError("请逐单指明需要修改的草稿。")
    result = []
    for g in groups:
        if g.index > len(rows) or g.anchor not in text or not g.anchor.strip():
            raise ValueError("无法从原文确定对应订单。")
        row = rows[g.index - 1]
        by_code = re.findall(r"TT-\d+-\d+", g.anchor.upper())
        named = [
            r for r in rows if r["item_desc"] in g.anchor or g.anchor in r["item_desc"]
        ]
        if by_code:
            if by_code != [row["code"]]:
                raise ValueError("订单号与目标不一致。")
        elif named and (len(named) != 1 or named[0]["id"] != row["id"]):
            raise ValueError("物品与订单无法唯一对应，请使用订单号。")
        if len({c.field for c in g.changes}) != len(g.changes):
            raise ValueError("同一订单的字段存在冲突。")
        for c in g.changes:
            if (
                c.evidence not in text
                or c.value not in c.evidence
                or not c.value.strip()
            ):
                raise ValueError("部分修改没有原文依据。")
            # A concrete, distinct item or order code inside the evidence must agree.
            ids = {
                r["id"]
                for r in rows
                if r["item_desc"] in c.evidence or r["code"] in c.evidence.upper()
            }
            if len(ids) == 1 and row["id"] not in ids:
                raise ValueError("修改片段指向另一笔订单。")
        result.append((row["id"], g.changes))
    check_bindings(text, rows, groups)
    return result


def ordinals(text):
    """Explicit Chinese/Arabic ordinal references, independent of model output."""
    out = []
    for token in re.findall(
        r"第\s*([0-9]+|[零一二两三四五六七八九十]+)\s*(?:张|笔|个|份|单|项)", text
    ):
        if token.isdigit():
            out.append(int(token))
        else:
            from backend.app.tuntun_engine import reward_from_text

            out.append(int(reward_from_text(token + "积分") or 0))
    return out


def visible_rows(rows, view):
    pending = [r for r in rows if r["status"] == "awaiting_owner_confirm"]
    if view is None:
        return pending
    from backend.app.tuntun_orders import draft_version

    index = {r["id"]: r for r in pending}
    if len(set(v.id for v in view)) != len(view) or any(
        v.id not in index or draft_version(index[v.id]) != v.version for v in view
    ):
        raise ValueError("页面草稿已发生变化，请刷新后核对。")
    return [index[v.id] for v in view]


def check_bindings(text, rows, groups):
    """Check independent textual references and associated reward spans."""
    from backend.app.tuntun_engine import reward_from_text

    expected = {g.index for g in groups}
    if set(ordinals(text)) - expected:
        raise ValueError("有序号未匹配到修改目标。")
    anchors = []
    for g in groups:
        indices = ordinals(g.anchor)
        if indices and indices != [g.index]:
            raise ValueError("原文序号与目标不一致。")
        if not indices and not re.search(r"TT-\d+-\d+", g.anchor, re.I):
            item = rows[g.index - 1]["item_desc"]
            if g.anchor not in item and item not in g.anchor:
                raise ValueError("请用明确的序号、物品名或单号指定草稿。")
        pos = text.find(g.anchor)
        if pos < 0 or text.count(g.anchor) != 1:
            raise ValueError("订单引用重复或不明确，请核对。")
        anchors.append((pos, g))
    anchors.sort(key=lambda pair: pair[0])
    if len({p for p, g in anchors}) != len(anchors):
        raise ValueError("不同草稿不能共用同一处指代。")
    paired = text.find("分别", anchors[-1][0])
    if paired >= 0 and any(c.value in text[:paired] for _, g in anchors for c in g.changes):
        paired = -1
    for i, (pos, g) in enumerate(anchors):
        end = anchors[i + 1][0] if i + 1 < len(anchors) else len(text)
        for change in g.changes:
            if paired < 0 and change.value not in text[pos:end]:
                raise ValueError("修改值不在对应草稿的指令范围内。")
            if change.field == "reward":
                amount = reward_from_text("给你" + change.value)
                if amount is None or not re.search(
                    r"(?<![\d.])" + re.escape(change.value) + r"(?![\d.])",
                    change.evidence,
                ):
                    raise ValueError("请核对每张草稿的完整积分数。")
    if paired >= 0:
        for key in ("reward", "deadline", "dropoff", "pickup"):
            values = [c.value for _, g in anchors for c in g.changes if c.field == key]
            cursor = paired + 2
            for value in values:
                found = text.find(value, cursor)
                if found < 0:
                    raise ValueError("并列字段顺序无法核实，请逐单注明新值。")
                cursor = found + len(value)
