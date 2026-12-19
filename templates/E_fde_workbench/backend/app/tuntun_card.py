"""Local card lookup. Model output can select columns but never supply their values."""

import json
import re
import sqlite3

LABELS = {
    "nickname": "昵称",
    "zone": "园区",
    "building": "楼栋",
    "major": "专业",
    "hobbies": "兴趣爱好",
    "food": "饮食偏好",
}
_HINTS = {
    "nickname": r"昵称|叫什么|怎么称呼|名字",
    "zone": r"园区|校区|哪个园",
    "building": r"楼栋|哪(?:一)?栋|几栋|哪幢|几幢|哪座宿舍楼|哪栋楼",
    "major": r"专业|学什么|读什么",
    "hobbies": r"爱好|兴趣|喜欢做什么|平时喜欢干什么",
    "food": r"口味|忌口|饮食偏好|喜欢吃|爱吃",
}


def card_intent(text: str, fields=None) -> str | None:
    if fields is None:
        if re.search(
            r"帮我(?:拿|带|买|取)|送到|取件码|代领|门禁|退款|转人工|实时|经纬度|定位|见面|扣积分", text
        ):
            return None
        fields = [key for key, pattern in _HINTS.items() if re.search(pattern, text)]
        if not fields and re.search(r"公开(?:的)?(?:名片|资料|信息)|介绍一下你主人", text):
            fields = list(LABELS)
    if not isinstance(fields, list):
        return None
    keys = [key for key in LABELS if key in fields]
    if not keys:
        return None
    if re.search(
        r"几楼|几层|楼层|门牌|房号|房间号|寝室号|宿舍号|手机号|电话|学号|课表|具体住址|\d{3,4}室", text
    ):
        return "private"
    return "card:" + ",".join(keys)


# Consume the entire utterance. A field word inside an order, a creative
# request or a note title is not enough to select a personal record.
_FIELD_WORDS = re.compile("|".join(_HINTS.values()))
_QUERY_WORDS = re.compile(
    r"请问|麻烦|帮我|告诉我|查一下|查询|看看|查看|显示|介绍一下|能不能|一下|"
    r"名片上|名片里|个人资料里|登记|填写|显示|记录|现在|当前|自己|本人|"
    r"哪些|哪个|什么|多少|分别|公开|可见|还有|以及|和|与|那|我|的|是|有|"
    r"读|学|叫|在|住|呢|吗|啊|呀|吧|了|[、，,。？！!?\s]"
)
VISIBILITY_QUERY = re.compile(r"(?:那|它|那它|这个|这项)*(?:公开吗|公开了吗|是公开的吗|能公开吗)[?？。]?")


def direct_card_read(text):
    if VISIBILITY_QUERY.fullmatch(text) or re.fullmatch(r"(?:查看|查一下|看看)?我的名片[?？。]?", text):
        return True
    intent = card_intent(text)
    if not intent or intent == "private":
        return False
    remainder = _FIELD_WORDS.sub("", text)
    return not _QUERY_WORDS.sub("", remainder)


def public_fields(student):
    return (set(LABELS) & set(json.loads(student["privacy_public_json"]))) - set(
        json.loads(student["privacy_secret_json"])
    )


def project_card(student, keys, *, view="visitor"):
    public = public_fields(student)
    for key in keys:
        if key not in LABELS:
            continue
        visible = key in public
        if view != "owner" and not visible:
            yield key, None, False
            continue
        value = student[key].strip()
        if view != "owner" and key == "building" and "zone" not in public:
            value = value.removeprefix(student["zone"])
        yield key, value, visible


def answer_card(student: sqlite3.Row, intent: str) -> tuple[str, list[str]]:
    facts, used, hidden, empty = [], [], [], []
    for key, value, _ in project_card(student, intent[5:].split(",")):
        if value is None:
            hidden.append(LABELS[key])
        elif not value:
            empty.append(LABELS[key])
        else:
            facts.append(f"{LABELS[key]}是{value}")
            used.append(key)
    parts = ["我主人公开的" + "，".join(facts)] if facts else []
    if hidden:
        parts.append("、".join(hidden) + "未公开")
    if empty:
        parts.append("、".join(empty) + "暂无公开内容")
    return "。".join(parts) + "。", used


def helper_profile(student):
    """Expose the same public identity in matches, offers and order cards."""
    visible = public_fields(student)
    name_visible = "nickname" in visible
    building = student["building"] if "building" in visible else "楼栋未公开"
    if "zone" not in visible:
        building = building.removeprefix(student["zone"])
    return {
        "nickname": student["nickname"] if name_visible else "顺路同学",
        "agent_name": student["agent_name"] if name_visible else "顺路豚豚",
        "building": building,
    }
