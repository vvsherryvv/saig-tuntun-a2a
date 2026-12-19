"""Metered six-module dialogue audit with isolated accounts and real planner calls."""

import json, os, re, runpy, tempfile, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from jury_questions import generate_questions

# Expected concepts, never exact answer strings.
cases = [
    [
        ("双方的豚豚怎么谈成一笔互助？", "协商|接单"),
        ("它能替同学直接答应接活吗？", "确认|同意"),
        ("那花分和见面谁拍板？", "主人|本人"),
        ("我是什么专业来着？", "专业"),
        ("比较一下咖啡和奶茶的口感，别提订单", "咖啡"),
    ],
    [
        ("别人打开我的名片能看见啥？", "公开"),
        ("我的兴趣爱好填了没", "兴趣|爱好"),
        ("哪些事情一定得征求我的同意？", "确认|同意"),
        ("我今天还能花多少分", "额度|限额"),
        ("那一笔最多呢？", "50"),
    ],
    [
        ("草稿阶段会锁定我的积分吗？", "托管|扣|冻结"),
        ("那对方什么时候拿到？", "放款|收货"),
        ("订单超时了退款规则是什么？", "退款|退回"),
        ("我现在的履约率是多少", "履约率"),
        ("这个百分比怎么算的？", "履约|正常"),
    ],
    [
        ("我收到过哪些星级评价？", "星|评价"),
        ("双方可以反复互刷好评吗？", "风险|刷|一次"),
        ("会不会影响校外征信？", "校内|征信"),
        ("我还有多少余额？", "可用"),
        ("那被冻住的有多少？", "托管|冻结"),
    ],
    [
        ("先预览附近谁顺路取快递", "预览|顺路"),
        ("第一个为什么排前面？", "领先|同分|距离"),
        ("第二个同学叫什么名字？", "候选|第二|2\\."),
        ("他们都拒绝了呢？", "第二轮|扩"),
        ("你现在用什么性格跟我说话？", "active_personality"),
    ],
    [
        ("我最近的日记有哪些？", "日记|篇"),
        ("挑最近一次互助写个日记草稿", "日记|记录"),
        ("帮我想一个读书会名字，只给一个", "."),
        ("把名字改成四个字", "."),
        ("那我名片上现有的昵称是什么？", "昵称"),
    ],
]


def rephrase(uid):
    original = cases[uid - 1]
    qs = generate_questions(
        c.app.state.llm,
        5,
        messages=[
            {
                "role": "system",
                "content": "你是校园互助赛评委。在两张待确认草稿存在时模拟真实学生切换话题。将五条问题逐条换成从未出现过的口语表达。保持问题对象、具体目标、序号、否定范围和上下文依赖，查询现有数据不能变成征求建议，不能添加新需求，不能变成操作订单。只返回JSON对象，questions为五个中文字符串。",
            },
            {
                "role": "user",
                "content": json.dumps([q for q, _ in original], ensure_ascii=False),
            },
        ],
        json_mode=True,
        temperature=0.85,
        max_tokens=700,
    )
    cases[uid - 1] = [(q, pat) for q, (_, pat) in zip(qs, original)]


def exercise(data):
    uid, (sid, rows) = data
    ctx = {"kind": "draft", **rows[-1]}
    errors = []

    def ask(q):
        nonlocal ctx
        res = t["_chat"](
            c, q, uid=uid, session_id=sid, context=ctx, visible_drafts=rows
        )
        ctx = res.get("context")
        return res

    def versions():
        return [
            c.get(base + "orders/" + str(o["id"])).json()["draft_version"] for o in rows
        ]

    before = versions()
    for i, (q, pattern) in enumerate(cases[uid - 1]):
        if i == 2:
            saved = c.post(
                base + "chat/resume", json={"requester_id": uid, "session_id": sid}
            ).json()
            assert saved["draft_ids"] == [o["id"] for o in rows]
            ctx = saved["context"]
        res = ask(q)
        a = res["reply"].replace("\n", " ")
        assert (
            not res.get("state_changed")
            and not res.get("order")
            and versions() == before
        ), (uid, q, a)
        if pattern == "active_personality":
            students = c.get(base+"overview").json()["students"]
            style = next(s["personality"] for s in students if s["id"] == uid)
            pattern = {"warm":"温和|暖心|糯米豚", "efficient":"干练|效率|闪电豚",
                       "energetic":"元气|活泼"}[style]
        bad = not re.search(pattern, a) or re.search(
            "请核对|未执行|TT-\\d+|第几单|草稿序号|序号超出|订单号|模型暂时|无法可靠", a
        )
        if bad:
            errors.append(q)
        print(uid, "FAIL" if bad else "OK", q, a[:225], flush=True)
    r = ask("回到刚才的订单，第二单酬谢改为15积分")
    assert (
        r.get("order", {}).get("id") == rows[1]["id"]
        and r["order"]["reward_points"] == 15
        and versions()[0] == before[0]
    ), r["reply"]
    return errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        c = t["_client"](Path(d))
        base = t["BASE"]
        key = c.app.state.llm.config.api_key
        c.app.state.llm.config.api_key = ""
        data = []
        for uid in range(1, 7):
            sid = uuid.uuid4().hex
            orders = [
                t["_chat"](
                    c, f"帮我从东园带{item}到北门，8积分", uid=uid, session_id=sid
                )["order"]
                for item in ("咖啡", "奶茶")
            ]
            data.append(
                (
                    uid,
                    (
                        sid,
                        [
                            {"id": o["id"], "version": o["draft_version"]}
                            for o in orders
                        ],
                    ),
                )
            )
        c.app.state.llm.config.api_key = key
        with ThreadPoolExecutor(3) as pool:
            if os.getenv("GENERATE_QUESTIONS") == "1":
                list(pool.map(rephrase, range(1, 7)))
            errors = list(pool.map(exercise, data))
        print(c.app.state.llm.usage.snapshot())
        assert not any(errors), errors
