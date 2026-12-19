"""Scoped local retrieval. Only the visitor projection is eligible for model use."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from typing import Any

from backend.app.db import utc_now_iso
from backend.app.tuntun_card import LABELS, _HINTS, project_card, public_fields

# Reject phone numbers, room numbers, student IDs, and pickup codes in KB notes.
KB_PII_RE = re.compile(r"1[3-9]\d{9}|\d{5,}|门牌|房间号|宿舍号|取件码|提货码|手机号|学号|\d{2,4}室")

_FIELD_ALIASES = {
    "nickname": "昵称 名字 称呼 叫什么 谁",
    "zone": "园区 校区 哪个园 住哪一片",
    "building": "楼栋 宿舍楼 住哪栋 几栋 哪幢 哪座楼",
    "major": "专业 学院 学什么 读什么 学科",
    "hobbies": "兴趣 爱好 喜欢做什么 平时玩什么 特长",
    "food": "饮食 偏好 口味 忌口 喜欢吃 爱吃 辣 香菜",
}

_CAMPUS_RULES = [
    {
        "source": "校园规则 · 互助流程",
        "title": "互助发单与托管规则",
        "content": "同学说一句话即可生成互助心愿单，单笔虚拟积分上限 50 分；花积分、线下见面、公开位置均需主人二次确认后才会托管积分并向附近顺路最多 3 位同学的豚豚发起协商。",
        "keywords": "互助 发单 流程 怎么用 能做什么 规则 积分 上限 托管 确认 匹配 顺路",
    },
    {
        "source": "校园规则 · 安全边界",
        "title": "隐私与门禁安全边界",
        "content": "豚豚只共享主人勾选公开的楼栋与名片信息，严禁泄露手机号、寝室门牌、课表和学号；不协助绕过宿舍门禁，物品统一在宿舍楼下公共点交接；仅限代取本人快递且禁止发送取件码。",
        "keywords": "隐私 安全 边界 门禁 快递 代取 取件码 保护 保密 保险箱",
    },
]

_STOPWORDS = set("的了是在我你他她它吗呢吧呀啊哦喔请问告诉一下主人什么怎么哪里哪个可以能否帮有没有平时一般喜欢")


def _tokens(text: str) -> set[str]:
    norm = re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", text).lower()).strip()
    out: set[str] = set()
    for part in norm.split():
        if re.fullmatch(r"[a-z0-9]+", part):
            if len(part) >= 2:
                out.add(part)
            continue
        chars = [c for c in part if c not in _STOPWORDS]
        for i in range(len(part) - 1):
            bg = part[i : i + 2]
            if not all(c in _STOPWORDS for c in bg):
                out.add(bg)
        for c in chars:
            out.add(c)
    return out


def list_kb_notes(
    conn: sqlite3.Connection, student_id: int, *, public_only: bool = False
) -> list[dict[str, Any]]:
    sql = "SELECT id, title, content, is_public, updated_at FROM student_kb_notes WHERE student_id=?"
    if public_only:
        sql += " AND is_public=1"
    sql += " ORDER BY id ASC"
    rows = conn.execute(sql, (student_id,)).fetchall()
    return [
        {
            "id": int(r["id"]),
            "title": r["title"],
            "content": r["content"],
            "is_public": bool(r["is_public"]),
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


def profile_version(student, notes):
    keys = [
        "id",
        *LABELS,
        "privacy_public_json",
        "privacy_secret_json",
        "blacklist_json",
        "sensitive_topics_json",
        "rate_limit_per_hour",
        "confirm_spend",
        "confirm_meet",
        "confirm_location",
    ]
    return version_of([[student[k] for k in keys], notes])


def note_context(note):
    return {
        "kind": "note",
        "id": note["id"],
        "version": version_of([note["id"], note["title"], note["content"], note["is_public"]]),
    }


def save_kb_notes(conn, student_id, notes):
    """Diff the owner's list, keeping stable IDs. Caller holds the write transaction."""
    if len(notes) > 20:
        raise ValueError("本地知识库最多保存 20 条笔记。")
    student = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
    old = {n["id"]: n for n in list_kb_notes(conn, student_id)}
    for item in notes:
        title, content = item["title"].strip(), item["content"].strip()
        if not title and not content:
            continue
        public = bool(item.get("is_public", False))
        key = item.get("id")
        if key is not None:
            if key not in old:
                raise ValueError("笔记已变更，请重新加载。")
            previous = old.pop(key)
            if (title, content, public) == (previous["title"], previous["content"], previous["is_public"]):
                continue
        if not title or len(title) > 40 or not content or len(content) > 300:
            raise ValueError("标题需为 1–40 字，内容需为 1–300 字。")
        for value in (title, content):
            if (
                KB_PII_RE.search(normalized(value))
                or contains_secret(student, value)
                or re.search(r"课表|(?:取货|快递)码|联系方式|secret_|第?\d+节课", value, re.I)
            ):
                raise ValueError("请勿填写个人隐私、课表或取件凭证。")
        values = (title, content, int(public), utc_now_iso(), student_id)
        if key is None:
            conn.execute(
                "INSERT INTO student_kb_notes(title,content,is_public,updated_at,student_id) VALUES(?,?,?,?,?)",
                values,
            )
        else:
            conn.execute(
                "UPDATE student_kb_notes SET title=?,content=?,is_public=?,updated_at=? WHERE student_id=? AND id=?",
                (*values, key),
            )
    conn.executemany(
        "DELETE FROM student_kb_notes WHERE student_id=? AND id=?", [(student_id, key) for key in old]
    )
    return list_kb_notes(conn, student_id)


def mutate_note(conn, uid, op, title, content, public):
    notes = list_kb_notes(conn, uid)
    matches = [n for n in notes if n["title"] == title]
    if len(matches) > 1:
        raise ValueError("有同名笔记，请先在名片中区分标题。")
    if op == "add":
        if matches and matches[0]["content"] != content:
            raise ValueError("已有同名笔记，请明确说“修改笔记《标题》为新内容”。")
        if not matches:
            notes.append({"title": title, "content": content, "is_public": public})
    elif not matches:
        raise ValueError("没有找到这条笔记，请核对标题。")
    elif op == "删除":
        notes.remove(matches[0])
    elif op == "修改":
        matches[0]["content"] = content
    else:
        matches[0]["is_public"] = public
    updated = save_kb_notes(conn, uid, notes)
    return next((n for n in updated if n["title"] == title), None)


def search_local_kb(
    conn: sqlite3.Connection,
    student: sqlite3.Row,
    query: str,
    *,
    view: str = "visitor",
    top_k: int = 4,
    include_rules: bool = True,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    owner = view == "owner"
    named_note = re.fullmatch(r"(?:查|查看|查询)(?:我的)?笔记《?([^》]+)》?", query)
    requested_keys = (
        [] if named_note else fields or [k for k, pattern in _HINTS.items() if re.search(pattern, query)]
    )
    is_overview = bool(
        re.search(r"公开(?:的)?(?:名片|资料|信息|知识)|介绍一下你主人|主人资料|知识库里有什么|我的名片", query)
    )
    hidden_fields, empty_fields = [], []
    docs: list[dict[str, Any]] = []
    for key, val, visible in project_card(student, requested_keys, view=view):
        label = LABELS[key]
        if val is None:
            hidden_fields.append(label)
            continue
        if not val:
            empty_fields.append(label)
            continue
        visibility = "已公开" if visible else "仅自己可见"
        content = f"你的{label}是{val}，{visibility}" if owner else f"主人公开的{label}是：{val}"
        if owner and key == "building" and visible and "zone" not in public_fields(student):
            content += "（园区仅自己可见）"
        docs.append(
            {
                "source": f"名片 · {label}",
                "kind": "card",
                "field": key,
                "title": label,
                "content": content,
                "visibility": visibility,
                "searchable": f"{label} {_FIELD_ALIASES[key]} {val}",
            }
        )

    notes = [] if requested_keys else list_kb_notes(conn, int(student["id"]), public_only=not owner)
    for note in notes:
        if named_note and note["title"] != named_note[1].strip():
            continue
        if not owner and not safe_public_text(conn, student, note["title"] + " " + note["content"]):
            continue
        docs.append(
            {
                "source": f"知识 · {note['title']}",
                "kind": "note",
                "visibility": "已公开" if note["is_public"] else "仅自己可见",
                **({"id": note["id"]} if owner else {}),
                "field": "",
                "title": note["title"],
                "content": note["content"],
                "searchable": f"{note['title']} {note['content']}",
            }
        )

    # 3. Static campus mutual-aid rules
    if include_rules and not requested_keys:
        for rule in _CAMPUS_RULES:
            docs.append(
                {
                    "source": rule["source"],
                    "kind": "rule",
                    "field": "",
                    "title": rule["title"],
                    "content": rule["content"],
                    "searchable": f"{rule['title']} {rule['keywords']} {rule['content']}",
                }
            )

    if re.search(r"外卖|交接|拿东西", query) and not any(n["title"] in query for n in notes):
        query += " 交接习惯"
    q_tokens = _tokens(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for doc in docs:
        score = 0.0
        if doc["kind"] == "card" and doc["field"] in requested_keys:
            score += 10.0
        elif is_overview and doc["kind"] in ("card", "note"):
            score += 4.0
        else:
            d_tokens = _tokens(doc["searchable"])
            overlap = q_tokens & d_tokens
            bigrams = [t for t in overlap if len(t) >= 2]
            unigrams = [t for t in overlap if len(t) == 1]
            if doc["kind"] == "note" and doc["title"] in query:
                score += 25
            elif doc["kind"] == "note":
                # Require >=2 shared bigrams, and avoid hijacking generic campus trivia like "图书馆几楼有插座".
                if len(bigrams) >= 2 and not re.search(r"几楼有|怎么去|几点开|好看吗|好玩吗|是什么", query):
                    score += len(bigrams) * 2.5 + len(unigrams) * 0.6
            elif bigrams or len(unigrams) >= 2:
                score += len(bigrams) * 2.5 + len(unigrams) * 0.6
        if score > 0:
            scored.append((round(score, 2), doc))

    scored.sort(key=lambda item: (-item[0], -item[1].get("id", 0)))
    if scored and scored[0][0] >= 25 and scored[0][1]["kind"] == "note":
        scored = scored[:1]
    limit = max(top_k, len(requested_keys))
    hits = [
        {
            "source": d["source"],
            "kind": d["kind"],
            "title": d["title"],
            "content": d["content"],
            "score": sc,
            **{k: d[k] for k in ("id", "field", "visibility") if k in d},
        }
        for sc, d in scored[:limit]
    ]
    return {
        "hits": hits,
        "hidden_fields": hidden_fields,
        "empty_fields": empty_fields,
        "public_note_count": sum(d["kind"] == "note" and d["visibility"] == "已公开" for d in docs),
    }


def format_kb_offline(result, *, view="visitor"):
    owner = view == "owner"
    parts = []
    for hit in result["hits"]:
        text = hit["content"].rstrip("。")
        if hit["kind"] == "note":
            text = f"【{hit['title']}】{text}"
            if owner:
                text += f"（{hit['visibility']}）"
        parts.append(text)
    if result["hidden_fields"]:
        parts.append("、".join(result["hidden_fields"]) + "未公开")
    if result["empty_fields"]:
        field = "、".join(result["empty_fields"])
        parts.append(f"名片里还未填写{field}，可在名片中设置" if owner else field + "暂无公开内容")
    return "。".join(parts) + "。" if parts else ""


def normalized(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def contains_secret(student, text):
    compact = normalized(text)
    literals = [student[k] for k in ("secret_phone", "secret_dorm", "secret_schedule", "secret_student_id")]
    literals += [student["secret_phone"][-4:], student["secret_dorm"].split("-")[-1]]
    literals += student["secret_schedule"].split(" / ")
    return any(normalized(value) in compact for value in literals if value) or bool(
        re.search(
            r"1[3-9]\d{9}|\d{8,}|\d{3,4}室|周[一二三四五六日天]\d{1,4}节|(?:提货|取件|取货|快递)码\d", compact
        )
    )


def safe_public_text(conn, student, text):
    if contains_secret(student, text):
        return False
    compact = normalized(text)
    public = public_fields(student)
    forbidden = [student[k] for k in LABELS if k not in public]
    if "building" not in public:
        forbidden.append(student["building"].removeprefix(student["zone"]))
    for note in conn.execute(
        "SELECT title, content FROM student_kb_notes WHERE student_id=? AND is_public=0", (student["id"],)
    ):
        forbidden.extend(note)
    return not any(lit in compact for val in forbidden if (lit := normalized(val)))


def version_of(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def kb_answer(result, view, *, generated=None):
    hits = result["hits"]
    sources = [h["source"] for h in hits]
    answer = generated or format_kb_offline(result, view=view) or "没有找到可以回答这条问题的资料。"
    trace = {
        "tool": "search_local_kb",
        "label": "检索本地知识库",
        "sources": sources,
        "mode": "llm-tool" if generated else "local-rag",
        "summary": f"命中 {len(sources)} 条" if sources else "已核验可见范围",
    }
    out = {
        "kind": "chat",
        "badge": "AI · 本地知识库" if generated else "本地知识库",
        "reply": answer,
        "agent_trace": [trace],
        "kb_sources": sources,
    }
    if view == "owner" and len(hits) == 1:
        hit = hits[0]
        if hit["kind"] == "card":
            out["context"] = {"kind": "field", "key": hit["field"]}
        elif hit["kind"] == "note" and "id" in hit:
            out["context"] = note_context({**hit, "is_public": hit["visibility"] == "已公开"})
    return out
