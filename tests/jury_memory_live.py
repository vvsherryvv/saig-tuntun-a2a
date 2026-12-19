"""Metered independent question generation and restart audit on synthetic accounts."""

import os, runpy, tempfile, uuid, json
from pathlib import Path
from jury_questions import generate_questions
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from threading import Lock

SCOPE = [
    ("双方代理协商流程及同学接单权限", {"negotiation", "authorization"}),
    ("哪些名片资料对外可见、哪些行为必须征得本人授权", {"visibility", "authorization"}),
    ("积分冻结与放款、超时退款", {"wallet", "escrow"}),
    ("信用分构成、履约率、异常互刷评价", {"credit", "fraud", "reviews"}),
    ("顺路预览、候选排名和无人接受后如何扩大匹配", {"match", "expand"}),
    (
        "查询校园助手豚豚目前选择的说话风格，以及该风格下的最近互助日记。性格是助手的配置，不是学生的性格",
        {"personality", "diary"},
    ),
]
counts = Counter()
lock = Lock()


def attach(c):
    llm = c.app.state.llm
    original = llm.chat

    def trace(*a, **kw):
        r = original(*a, **kw)
        with lock:
            counts["calls"] += 1
            for call in r.get("tool_calls", []):
                counts[call["function"]["name"]] += 1
        return r

    llm.chat = trace
    return c


def generate(uid):
    pair = generate_questions(
        c.app.state.llm,
        2,
        messages=[
            {
                "role": "system",
                "content": "你是高校校园互助平台的评委。针对给定业务范围独立出题，设计两个普通学生会连续问的陌生问题。第二句承接第一句并仍属该范围。具体可由平台回答，只读，不下单、不要求操作、不问虚构人的资料。只返回JSON，questions为两个中文字符串。",
            },
            {"role": "user", "content": SCOPE[uid - 1][0]},
        ],
        json_mode=True,
        temperature=0.9,
        max_tokens=450,
    )
    return pair


def order(i):
    return c.get(base + "orders/" + str(i)).json()


def ask(q):
    global ctx
    rows = [{"id": i, "version": order(i)["draft_version"]} for i in ids]
    r = t["_chat"](c, q, session_id=sid, context=ctx, visible_drafts=rows)
    ctx = r.get("context")
    print(
        q, r.get("business_tools", []), r["reply"].replace("\n", " ")[:220], flush=True
    )
    return r


def restart():
    global c, ctx
    c = attach(t["_client"](root))
    saved = c.post(
        base + "chat/resume", json={"session_id": sid, "requester_id": 1}
    ).json()
    assert saved["draft_ids"] == ids, saved["draft_ids"]
    ctx = saved["context"]
    return saved


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        c = attach(t["_client"](root))
        base = t["BASE"]
        sid = uuid.uuid4().hex
        ctx = None
        ids = []
        with ThreadPoolExecutor(3) as pool:
            pairs = list(pool.map(generate, range(1, 7)))
        for item in ["蛋糕", "奶茶"]:
            ids.append(ask(f"帮我从南苑带{item}到图书馆，8积分")["order"]["id"])
        title = ask("请给天文观测社取个代号，只返回一个代号")["reply"]
        before = [order(i)["draft_version"] for i in ids]
        misses = []
        for n, pair in enumerate(pairs):
            for j, q in enumerate(pair):
                if j and n in (1, 4):
                    restart()
                r = ask(q)
                assert (
                    not r.get("state_changed")
                    and [order(i)["draft_version"] for i in ids] == before
                )
                if not set(r.get("business_tools", [])) & SCOPE[n][1]:
                    misses.append((n + 1, q))
        for q, expected in [
            (
                "如果我同意授权了某项行为，之后想撤回，平台会怎么处理已经公开的名片资料？",
                {"visibility"},
            ),
            (
                "我在平台上的互助记录和信誉表现能反映出什么样的互助风格？",
                {"credit", "reviews", "personality", "diary"},
            ),
        ]:
            r = ask(q)
            assert (
                not r.get("state_changed")
                and [order(i)["draft_version"] for i in ids] == before
            )
            if (
                not set(r.get("business_tools", [])) & expected
                or len(r.get("business_tools", [])) > 4
            ):
                misses.append(("followup", q))
        ask("请看一下我现在的余额")
        ask("当前履约率有多少")
        saved = restart()
        print("restored", len(saved["turns"]), flush=True)
        assert len(saved["turns"]) > 12
        assert title in ask("最早你给天文观测社起的代号是什么？")["reply"]
        mixed = ask(
            "把第二单酬谢调为16积分，查我的专业和可用余额，第一单调到13积分，再看看我的信用分。"
        )
        assert [order(i)["reward_points"] for i in ids] == [13, 16]
        assert all(k in mixed["reply"] for k in ["计算机科学", "可用", "校内信用"])
        restart()
        probe = ask("假设两张都换成19积分会怎样？只是讨论，不要修改")
        assert not probe.get("state_changed") and [
            order(i)["reward_points"] for i in ids
        ] == [13, 16]
        print("review", misses, "usage", dict(counts), flush=True)
        assert (
            not misses
            and counts["validate_draft"] >= 3
            and counts["read_business"] >= 12
        )
