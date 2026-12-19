"""Metered live model validation against temporary databases only."""

import os, runpy, tempfile, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def exercise(uid):
    sid = uuid.uuid4().hex

    def load(oid):
        return client.get(base + "orders/" + str(oid)).json()

    def resume():
        return client.post(
            base + "chat/resume", json={"requester_id": uid, "session_id": sid}
        ).json()["draft_ids"]

    def view(ids):
        return [{"id": i, "version": load(i)["draft_version"]} for i in ids]

    def ask(text, visible=None):
        r = t["_chat"](
            client,
            text,
            uid=uid,
            session_id=sid,
            visible_drafts=visible if visible is not None else view(resume()),
        )
        print(uid, text, r["reply"].replace("\n", " ")[:224], flush=True)
        return r

    orders = [
        ask(f"帮我从东园带{item}到图书馆，{n}积分")["order"]["id"]
        for n, item in enumerate(["豆浆", "蛋糕", "奶茶", "烧麦"], 7)
    ]
    stale = view(orders)
    removed = orders.pop(uid - 1)
    if uid == 1:
        client.post(
            base + f"orders/{removed}/cancel",
            json={"requester_id": uid, "draft_version": stale[0]["version"]},
        ).raise_for_status()
    else:
        assert ask(f"请帮我取消第{uid}单", stale)["order_id"] == removed
    assert not ask("取消第一单", stale).get("state_changed")
    assert not ask("第二单改成22积分", stale).get("state_changed")
    assert resume() == orders
    original = [load(i)["reward_points"] for i in orders]

    def amounts():
        return [load(i)["reward_points"] for i in orders]

    assert amounts() == original
    ask("把现在页面上第二单的酬谢改为14积分")
    assert amounts() == [original[0], 14, original[2]], amounts()
    ask("现在这三张草稿，第二单改成17积分，第三单改成19积分")
    assert amounts() == [original[0], 17, 19], amounts()
    a, b = [load(i)["item_desc"] for i in orders[1:]]
    ask(f"把{a}和{b}的酬谢分别改成13和16积分，另外我的余额还有多少？")
    assert amounts() == [original[0], 13, 16], amounts()
    ask(f"先别改{a}和{b}，我只是问能否提高到20积分？")
    assert amounts() == [original[0], 13, 16]
    balance = ask("查一下我今天的剩余额度和可用余额")["reply"]
    assert resume() == orders
    assert balance in ask("刚才我问的余额是多少？")["reply"]
    assert load(removed)["status"] == "cancelled"
    return uid


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        client = t["_client"](Path(d))
        base = t["BASE"]
        with ThreadPoolExecutor(3) as pool:
            print("verified", list(pool.map(exercise, [1, 2, 3])))
        print(client.app.state.llm.usage.snapshot())
