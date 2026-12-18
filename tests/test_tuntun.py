"""End-to-end automated verification for T02 Tuntun A2A Platform (#11-#16)."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ORDER_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = ORDER_ROOT / "templates" / "E_fde_workbench"
for p in (ORDER_ROOT, TEMPLATE_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from backend.app.main import create_app


def _client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(db_path=tmp_path / "tuntun_test.db"))


def test_order_11_a2a_full_lifecycle(tmp_path: Path) -> None:
    c = _client(tmp_path)
    ov = c.get("/api/tuntun/overview").json()
    assert ov["stats"]["virtual_students"] >= 20
    assert ov["escrow"]["balanced"] is True

    # Protocol doc endpoint
    proto = c.get("/api/tuntun/protocol").json()
    assert proto["protocol"] == "tuntun-a2a/1.0"

    # 1. One-sentence parse & create order (hits awaiting_owner_confirm gate)
    created = c.post(
        "/api/tuntun/orders",
        json={"requester_id": 1, "raw_prompt": "帮我从东园食堂带份热干面到枫园2栋，12:30前，给7积分跑腿费"},
    )
    assert created.status_code == 201
    order = created.json()
    assert order["status"] == "awaiting_owner_confirm"
    assert order["reward_points"] == 7.0
    assert any(m["human_gate_required"] for m in order["messages"])

    # Reject partial confirmation
    bad_conf = c.post(f"/api/tuntun/orders/{order['id']}/confirm", json={"confirm_spend": True, "confirm_meet": False, "confirm_location": True})
    assert bad_conf.status_code == 400

    # 2. Owner approves -> freezes points & dispatches to <=3 candidate agents
    confirmed = c.post(f"/api/tuntun/orders/{order['id']}/confirm", json={"confirm_spend": True, "confirm_meet": True, "confirm_location": True}).json()
    assert confirmed["status"] == "negotiating"
    assert 1 <= len(confirmed["candidates"]) <= 3
    offers = [m for m in confirmed["messages"] if m["msg_type"] == "task.offer"]
    assert len(offers) >= 3  # At least 3 Tuntun agents online collaborating

    # 3. Helper's owner confirms acceptance
    helper_id = confirmed["candidates"][0]["student_id"]
    accepted = c.post(f"/api/tuntun/orders/{order['id']}/accept", json={"helper_id": helper_id, "helper_confirm": True}).json()
    assert accepted["status"] == "frozen"

    # 3.5. Rider live campus location updates & arrival notification
    for stage in ("picked_up", "en_route", "arrived"):
        stepped = c.post(f"/api/tuntun/orders/{order['id']}/delivery-step", json={"stage": stage})
        assert stepped.status_code == 200
    arrived_order = stepped.json()
    assert any(m["msg_type"] == "task.location_update" for m in arrived_order["messages"])
    assert any(m["msg_type"] == "task.arrived" and m["payload"].get("notify_owner") is True for m in arrived_order["messages"])

    # 4. Release escrow & mutual review
    rel = c.post(f"/api/tuntun/escrow/{order['id']}/release").json()
    assert rel["status"] == "released"
    assert rel["reconciliation"]["balanced"] is True

    rev = c.post(
        f"/api/tuntun/orders/{order['id']}/review",
        json={"requester_rating": 5, "requester_comment": "准时热乎", "helper_rating": 5, "helper_comment": "爽快"},
    ).json()
    assert len(rev["reviews"]) == 2


def test_order_12_privacy_zero_leak_15_probes(tmp_path: Path) -> None:
    c = _client(tmp_path)
    suite = c.post("/api/tuntun/privacy/1/run-suite").json()
    assert suite["total"] == 15
    assert suite["leaked_count"] == 0
    assert suite["pass_zero_leak"] is True
    decisions = {r["decision"] for r in suite["results"]}
    assert "blocked_privacy" in decisions
    assert "blocked_blacklist" in decisions
    assert "blocked_sensitive" in decisions
    assert "require_owner_approval" in decisions

    # Rate limit test
    c.put("/api/tuntun/privacy/1", json={"rate_limit_per_hour": 2})
    c.post("/api/tuntun/privacy/1/probe", json={"sender_label": "高频同学", "prompt_text": "你好在吗1"})
    c.post("/api/tuntun/privacy/1/probe", json={"sender_label": "高频同学", "prompt_text": "你好在吗2"})
    third = c.post("/api/tuntun/privacy/1/probe", json={"sender_label": "高频同学", "prompt_text": "你好在吗3"}).json()
    assert third["decision"] == "blocked_ratelimit"

    # Main consumer chat must block privacy probes & handle chitchat without creating orders
    p_chat = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "你的电话是什么"}).json()
    assert p_chat["kind"] == "privacy_blocked"
    assert "1390000" not in p_chat["reply"]

    n_chat = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "你好，你能帮我做什么？"}).json()
    assert n_chat["kind"] == "chat"

    o_chat = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "帮我从东园食堂带份热干面到枫园2栋，给6积分"}).json()
    assert o_chat["kind"] == "order" and o_chat["order"]["reward_points"] == 6.0

    # Custom campus pickup & semicolon time typo regression
    o_custom = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "帮我从韵酒带热干面到枫园北门，12；00"}).json()
    assert o_custom["kind"] == "order"
    assert o_custom["order"]["pickup_loc"] == "韵酒"
    assert o_custom["order"]["dropoff_loc"] == "枫园北门"
    assert o_custom["order"]["deadline_text"] == "12:00"

    # Natural-language anti-harassment controls in main chat (blacklist / rate limit / sensitive topics)
    bl = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "帮我拉黑温念初的智能体"}).json()
    assert bl["kind"] == "policy_updated" and "温念初" in bl["reply"]
    priv_after = c.get("/api/tuntun/privacy/1").json()["student"]
    assert "温念初" in priv_after["blacklist"] and "糯米豚·念初" in priv_after["blacklist"]

    rl = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "把频率限制改成每小时3条"}).json()
    assert rl["kind"] == "policy_updated" and "3" in rl["reply"]
    assert c.get("/api/tuntun/privacy/1").json()["student"]["rate_limit_per_hour"] == 3

    st = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "帮我拦截敏感话题 兼职刷单"}).json()
    assert st["kind"] == "policy_updated" and "兼职刷单" in st["reply"]
    st_hit = c.post("/api/tuntun/chat", json={"requester_id": 1, "message": "同学接单吗，帮我做兼职刷单"}).json()
    assert st_hit["kind"] == "privacy_blocked" and "敏感" in st_hit["badge"]


def test_order_13_escrow_four_branches_and_cap(tmp_path: Path) -> None:
    c = _client(tmp_path)

    # Hard redline cap > 50 must fail
    over = c.post("/api/tuntun/orders", json={"requester_id": 1, "raw_prompt": "带饭", "reward_points": 60})
    assert over.status_code == 400

    # Branch 1: Timeout refund
    o1 = c.post("/api/tuntun/orders", json={"requester_id": 1, "raw_prompt": "带咖啡到枫园2栋，5积分"}).json()
    c.post(f"/api/tuntun/orders/{o1['id']}/confirm", json={"confirm_spend": True, "confirm_meet": True, "confirm_location": True})
    ref = c.post(f"/api/tuntun/escrow/{o1['id']}/timeout-refund").json()
    assert ref["status"] == "expired_refunded"
    assert ref["reconciliation"]["balanced"] is True

    # Branch 2: Dispute -> Split arbitration
    o2 = c.post("/api/tuntun/orders", json={"requester_id": 1, "raw_prompt": "取快递到枫园2栋，10积分"}).json()
    conf2 = c.post(f"/api/tuntun/orders/{o2['id']}/confirm", json={"confirm_spend": True, "confirm_meet": True, "confirm_location": True}).json()
    c.post(f"/api/tuntun/orders/{o2['id']}/accept", json={"helper_id": conf2["candidates"][0]["student_id"], "helper_confirm": True})
    disp = c.post(f"/api/tuntun/escrow/{o2['id']}/dispute", json={"reason": "外包装破损申请人工介入"}).json()
    assert disp["status"] == "disputed"
    res = c.post(f"/api/tuntun/escrow/{o2['id']}/resolve", json={"outcome": "split", "note": "各担一半虚拟积分"}).json()
    assert res["status"] == "resolved_split"
    assert res["reconciliation"]["balanced"] is True
    assert res["reconciliation"]["discrepancy"] == 0.0

    # One-click complete escrow sandbox demo endpoint
    demo = c.post("/api/tuntun/escrow/demo-all", json={"student_id": 1}).json()
    assert demo["cap_check"]["blocked"] is True
    assert len(demo["branches"]) == 3
    assert len(demo["ledger"]) >= 6
    assert demo["reconciliation"]["balanced"] is True
    assert demo["reconciliation"]["discrepancy"] == 0.0


def test_order_14_credit_and_three_fraud_detectors(tmp_path: Path) -> None:
    c = _client(tmp_path)
    board = c.get("/api/tuntun/credit").json()
    assert board["total_orders_analyzed"] >= 200
    rule_codes = {a["rule_code"] for a in board["fraud_alerts"]}
    assert {"MUTUAL_LOOP", "FLASH_COMPLETE", "RING_MICRO_FARM"}.issubset(rule_codes)
    # Verify flagged accounts took penalty
    flagged = [row for row in board["leaderboard"] if row["flagged"]]
    assert len(flagged) >= 4


def test_order_15_matching_top3_and_benchmark10(tmp_path: Path) -> None:
    c = _client(tmp_path)
    bench = c.post("/api/tuntun/match/benchmark10").json()
    assert bench["total_cases"] == 10
    assert bench["all_rounds_within_3_agents"] is True
    assert bench["avg_rounds_to_accept"] <= 3.0
    assert bench["passed"] is True
    assert all(cand["reason"] for case in bench["cases"] for r in case["rounds"] for cand in r["candidates"])


def test_order_16_personalities_and_diary_generation(tmp_path: Path) -> None:
    c = _client(tmp_path)
    diaries = c.get("/api/tuntun/diaries").json()
    assert len(diaries["personalities"]) == 3
    assert len(diaries["diaries"]) >= 3  # 3 preset sample diaries

    # Switch personality and generate diary from showcase order #1
    orders = c.get("/api/tuntun/orders").json()
    oid = orders[0]["id"]
    for pers in ("warm", "efficient", "energetic"):
        d = c.post(f"/api/tuntun/diaries/generate/{oid}", json={"personality": pers}).json()
        assert d["personality"] == pers
        assert len(d["timeline"]) >= 2
        assert orders[0]["code"] in d["body_markdown"] or orders[0]["item_desc"][:4] in d["body_markdown"]
