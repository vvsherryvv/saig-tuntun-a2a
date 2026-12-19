"""Metered model test on temporary databases. Run from the project root."""

import os, runpy, tempfile, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run(args):
    uid, (a, b, question) = args
    sid = uuid.uuid4().hex

    def ask(q):
        r = t["_chat"](client, q, uid=uid, session_id=sid)
        print(uid, q, r["reply"].replace("\n", " ")[:280], flush=True)
        return r

    def resume():
        return client.post(
            t["BASE"] + "chat/resume", json={"requester_id": uid, "session_id": sid}
        ).json()

    def load(o):
        return client.get(t["BASE"] + "orders/" + str(o["id"])).json()

    first = ask(f"帮我从北苑捎一份{a}到琴房门口，8积分")["order"]
    second = ask(f"帮我从南苑带{b}到图书馆，9积分")["order"]
    title = ask("给我起一个跟秋天有关的社团名称，只说名字")["reply"]
    saved = resume()
    assert (
        saved["draft_ids"] == [first["id"], second["id"]]
        and saved["turns"][-1][1] == title
    )
    r = ask(question.format(a=a, b=b))
    x, y = load(first), load(second)
    assert (
        x["reward_points"],
        x["dropoff_loc"],
        y["reward_points"],
        y["dropoff_loc"],
    ) == (13, "礼堂门口", 16, "体育馆入口")
    assert "可用" in r["reply"] and len(r["orders"]) == 2
    assert resume()["draft_ids"] == saved["draft_ids"]
    assert title in ask("你起的社团名是什么？")["reply"]
    ask(f"{b}那单改送到东门，{a}那单酬谢提高到88积分")
    assert (
        load(first)["draft_version"] == x["draft_version"]
        and load(second)["draft_version"] == y["draft_version"]
    )
    third = ask(f"帮我从东苑带{a}到北门，7积分")["order"]
    before = [load(o)["draft_version"] for o in (first, second, third)]
    answer = ask(f"{a}改成12积分，顺便查我的信用，{b}改成15积分")
    assert not answer.get("state_changed")
    assert before == [load(o)["draft_version"] for o in (first, second, third)]
    r = ask(
        f"{third['code']}改成12积分，中间帮我查一下钱包余额，{second['code']}改成15积分"
    )
    assert "可用" in r["reply"] and (
        load(first)["reward_points"],
        load(second)["reward_points"],
        load(third)["reward_points"],
    ) == (13, 15, 12)
    return uid


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(FDE_DB_PATH=d + "/import.db", TUNTUN_LIVE_TESTS="1")
        t = runpy.run_path("tests/test_tuntun.py")
        client = t["_client"](Path(d))
        cases = [
            (
                "藕汤",
                "咖啡",
                "{a}改成13积分，送到礼堂门口，我的余额还有多少？{b}改送到体育馆入口，给16积分。",
            ),
            (
                "画筒",
                "奶茶",
                "第二单调成16积分改送体育馆入口，顺便查余额，第一单换到礼堂门口，酬谢改成13积分。",
            ),
            (
                "烧麦",
                "饭团",
                "先查下钱包余额，再把{b}送到体育馆入口，报酬调到16积分；{a}则改送到礼堂门口，给13积分。",
            ),
        ]
        with ThreadPoolExecutor(3) as pool:
            print("verified", list(pool.map(run, enumerate(cases, 1))))
        print(client.app.state.llm.usage.snapshot())
