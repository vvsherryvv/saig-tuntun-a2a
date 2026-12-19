"""Metered cross-topic test. Temporary databases, virtual accounts only."""

import os
import runpy
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CASES = [
    ("藕汤", "咖啡", "音乐厅入口", 12, "最开始的那份藕汤送哪儿来着？"),
    ("画筒", "奶茶", "礼堂门口", 13, "回头说说第一单，交接地点是什么？"),
    ("烧麦", "饭团", "校史馆门口", 10, "咱们先前聊的烧麦原来要送到哪里？"),
]


def test_dialog(case):
    uid, (first, second, dest, reward, question) = case
    ctx = None
    sid = uuid.uuid4().hex

    def ask(q):
        nonlocal ctx
        r = t["_chat"](client, q, uid=uid, session_id=sid, context=ctx)
        ctx = r.get("context")
        print(uid, q, r["kind"], r["reply"].replace("\n", " ")[:300], flush=True)
        return r

    a = ask(f"帮我从北苑捎一份{first}到琴房门口，8积分")["order"]
    b = ask(f"帮我从南苑带{second}到图书馆，9积分")["order"]
    title = ask(f"给我想一个社团名字，主题与{first}相关，只给一个名字")["reply"]
    ask("我还剩多少积分？")
    assert "琴房门口" in ask(question)["reply"]
    r = ask(
        [
            f"{first}那单酬谢调到{reward}积分，改送到{dest}，限时25分钟内，顺便查一下我的信用分和余额",
            f"第一笔改成{reward}积分，交接点换成{dest}，时间缩短到25分钟内。再报下钱包余额和我的信用。",
            f"还记得{first}吗，把它改为25分钟内送到{dest}，报酬调到{reward}积分，再看看我的信用和余额。",
        ][uid - 1]
    )
    assert (
        r["order"]["id"] == a["id"]
        and "校内信用" in r["reply"]
        and "可用" in r["reply"]
    )
    assert second in ask("另一单呢？")["reply"]
    both = ask("两单分别是什么情况？")["reply"]
    assert a["code"] in both and b["code"] in both
    ask(f"假如把{first}改成40积分会怎样？先别改")
    ask(f"{first}那单改送到体育馆门口，酬谢提高到88积分")
    assert title in ask("刚刚你帮我想的社团名字叫什么？")["reply"]

    def stored(o):
        return client.get(t["BASE"] + "orders/" + str(o["id"])).json()

    updated = stored(a)
    assert (
        updated["reward_points"],
        updated["dropoff_loc"],
        updated["deadline_text"],
    ) == (reward, dest, "25分钟内")
    assert stored(b)["draft_version"] == b["draft_version"]
    return uid


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        client = t["_client"](Path(d))
        with ThreadPoolExecutor(3) as pool:
            print("verified", list(pool.map(test_dialog, enumerate(CASES, 1))))
        print(client.app.state.llm.usage.snapshot())
