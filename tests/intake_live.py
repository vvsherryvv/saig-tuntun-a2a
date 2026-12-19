"""Run metered new-request dialogues in isolated temporary databases."""

import os, runpy, tempfile, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def exercise(case):
    i, utterance = case
    sid = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as d:
        client = t["_client"](Path(d))

        def orders():
            return {
                o["id"]: o["draft_version"] for o in client.get(base + "orders").json()
            }

        def ask(q):
            view = [dict(id=k, version=v) for k, v in old.items() if v]
            r = t["_chat"](
                client, q, session_id=sid, context=context, visible_drafts=view
            )
            print(i, q, r["reply"], flush=True)
            return r

        context = None
        if i:
            key = client.app.state.llm.config.api_key
            client.app.state.llm.config.api_key = ""
            for q in (
                "帮我从东园带咖啡到图书馆，8积分",
                "帮我从南苑带奶茶到北门，9积分",
            ):
                context = t["_chat"](client, q, session_id=sid)["context"]
            client.app.state.llm.config.api_key = key
        old = orders()
        r = ask(utterance)
        assert r["badge"] == "补充新委托" and old == orders()
        assert "单号" not in r["reply"]
        context = r.get("context")
        if i == 3:
            ask("算了")
            assert old == orders()
            return
        if i == 2:
            assert "计算机科学" in ask("我的专业是什么")["reply"]
        assert not ask("东苑食堂的鸡腿饭" if i < 3 else "北苑的豆浆").get(
            "state_changed"
        )
        client = t["_client"](Path(d))
        saved = client.post(
            base + "chat/resume", json={"requester_id": 1, "session_id": sid}
        ).json()
        context = saved["context"]
        assert old == orders()
        r = ask("送到图书馆门口，给10积分")
        o = r["order"]
        assert o["id"] not in old and o["status"] == "awaiting_owner_confirm"
        assert o["pickup_loc"] == ("东苑食堂" if i < 3 else "北苑")
        assert ("鸡腿饭" if i < 3 else "豆浆") in o["item_desc"]
        assert o["dropoff_loc"] == "图书馆门口" and o["reward_points"] == 10
        assert orders() == {**old, o["id"]: o["draft_version"]}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        base = t["BASE"]
        with ThreadPoolExecutor(4) as pool:
            list(
                pool.map(
                    exercise,
                    enumerate(
                        [
                            "帮我带饭",
                            "帮我带饭",
                            "帮我带饭",
                            "帮我捎点午餐",
                            "替我买杯豆浆",
                        ]
                    ),
                )
            )
        print("5/5 passed")
