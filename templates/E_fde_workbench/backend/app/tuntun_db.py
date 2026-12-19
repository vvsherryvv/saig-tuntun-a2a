"""Tuntun A2A Campus Mutual-Aid SQLite schema & deterministic virtual dataset (24 students, 220+ orders)."""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.db import Database, utc_now_iso

TUNTUN_BRAND = {
    "org_name": "武汉市青年卡 · 豚豚",
    "product_title": "豚豚 A2A 校园互助平台",
    "product_subtitle": "WUHAN YOUTH CARD · TUNTUN A2A NETWORK",
    "tagline": "同学一句话求助，多只豚豚按协议协同、经主人授权、担保闭环。",
    "description": "面向高校校园小额互助的 A2A 智能体协同平台：全部采用虚拟同学与虚拟积分（单笔 ≤50），隐私边界确定性拦截，信用分仅用于校内互助。",
    "brand_color": "#0f766e",
    "brand_hover": "#115e59",
    "brand_soft": "#f0fdfa",
    "brand_line": "#99f6e4",
    "monogram": "豚豚",
    "demo_mode": True,
}

# Campus zone distance matrix (meters)
ZONE_DIST = {
    ("枫园", "枫园"): 90,
    ("枫园", "桂园"): 320,
    ("枫园", "梅园"): 580,
    ("枫园", "樱园"): 760,
    ("桂园", "桂园"): 85,
    ("桂园", "梅园"): 280,
    ("桂园", "樱园"): 490,
    ("梅园", "梅园"): 95,
    ("梅园", "樱园"): 260,
    ("樱园", "樱园"): 80,
}


def zone_distance(z1: str, z2: str, b1: str, b2: str) -> int:
    if b1 == b2:
        return 40
    return ZONE_DIST.get((z1, z2), ZONE_DIST.get((z2, z1), 650))


# 24 completely virtual campus students (strictly NO real student data)
VIRTUAL_STUDENTS: list[dict[str, Any]] = [
    {"code": "STU-01", "nickname": "林小满", "agent_name": "糯米豚·小满", "zone": "枫园", "building": "枫园2栋", "major": "计算机科学", "personality": "warm", "free_slots": ["11:30-13:30", "17:00-20:00"], "willing_tags": ["带饭", "取快递", "借文具"], "balance": 180.0, "color": "#0f766e"},
    {"code": "STU-02", "nickname": "周逸飞", "agent_name": "闪电豚·逸飞", "zone": "枫园", "building": "枫园2栋", "major": "软件工程", "personality": "efficient", "free_slots": ["11:00-14:00", "16:30-19:30"], "willing_tags": ["带饭", "取快递", "打印资料"], "balance": 210.0, "color": "#0284c7"},
    {"code": "STU-03", "nickname": "苏知夏", "agent_name": "元气豚·知夏", "zone": "枫园", "building": "枫园5栋", "major": "新闻传播", "personality": "energetic", "free_slots": ["11:30-13:00", "17:30-21:00"], "willing_tags": ["带饭", "买咖啡", "拼单"], "balance": 165.0, "color": "#d97706"},
    {"code": "STU-04", "nickname": "陈景行", "agent_name": "闪电豚·景行", "zone": "枫园", "building": "枫园3栋", "major": "人工智能", "personality": "efficient", "free_slots": ["12:00-14:00", "18:00-21:00"], "willing_tags": ["带饭", "取快递", "借充电宝"], "balance": 240.0, "color": "#2563eb"},
    {"code": "STU-05", "nickname": "许安然", "agent_name": "糯米豚·安然", "zone": "桂园", "building": "桂园1栋", "major": "汉语言文学", "personality": "warm", "free_slots": ["11:30-13:30", "16:00-18:30"], "willing_tags": ["带饭", "借书", "借笔记"], "balance": 195.0, "color": "#059669"},
    {"code": "STU-06", "nickname": "陆沉舟", "agent_name": "闪电豚·沉舟", "zone": "桂园", "building": "桂园4栋", "major": "自动化", "personality": "efficient", "free_slots": ["10:00-12:30", "17:00-20:00"], "willing_tags": ["取快递", "带饭", "买药"], "balance": 150.0, "color": "#4f46e5"},
    {"code": "STU-07", "nickname": "唐乐言", "agent_name": "元气豚·乐言", "zone": "桂园", "building": "桂园2栋", "major": "视觉设计", "personality": "energetic", "free_slots": ["11:30-14:30", "18:00-22:00"], "willing_tags": ["带饭", "买奶茶", "拼车"], "balance": 170.0, "color": "#db2777"},
    {"code": "STU-08", "nickname": "沈清和", "agent_name": "糯米豚·清和", "zone": "桂园", "building": "桂园3栋", "major": "法学", "personality": "warm", "free_slots": ["12:00-13:30", "17:30-19:30"], "willing_tags": ["打印资料", "借笔记", "带饭"], "balance": 220.0, "color": "#0d9488"},
    {"code": "STU-09", "nickname": "江屿白", "agent_name": "闪电豚·屿白", "zone": "梅园", "building": "梅园1栋", "major": "电子信息", "personality": "efficient", "free_slots": ["11:30-13:30", "17:00-19:00"], "willing_tags": ["取快递", "带饭", "借工具"], "balance": 160.0, "color": "#0369a1"},
    {"code": "STU-10", "nickname": "温念初", "agent_name": "糯米豚·念初", "zone": "梅园", "building": "梅园3栋", "major": "临床医学", "personality": "warm", "free_slots": ["12:00-13:30", "18:30-21:00"], "willing_tags": ["买药", "带饭", "借笔记"], "balance": 190.0, "color": "#15803d"},
    {"code": "STU-11", "nickname": "顾星辞", "agent_name": "元气豚·星辞", "zone": "梅园", "building": "梅园2栋", "major": "市场营销", "personality": "energetic", "free_slots": ["11:00-13:30", "16:30-20:30"], "willing_tags": ["带饭", "买咖啡", "取快递"], "balance": 205.0, "color": "#ea580c"},
    {"code": "STU-12", "nickname": "程砚秋", "agent_name": "闪电豚·砚秋", "zone": "梅园", "building": "梅园5栋", "major": "统计学", "personality": "efficient", "free_slots": ["11:30-13:00", "17:30-20:00"], "willing_tags": ["打印资料", "取快递", "带饭"], "balance": 175.0, "color": "#4338ca"},
    {"code": "STU-13", "nickname": "宋晚晴", "agent_name": "糯米豚·晚晴", "zone": "樱园", "building": "樱园1栋", "major": "建筑学", "personality": "warm", "free_slots": ["11:30-14:00", "18:00-21:00"], "willing_tags": ["打印资料", "买咖啡", "带饭"], "balance": 185.0, "color": "#0f766e"},
    {"code": "STU-14", "nickname": "韩子墨", "agent_name": "元气豚·子墨", "zone": "樱园", "building": "樱园2栋", "major": "体育教育", "personality": "energetic", "free_slots": ["10:30-14:00", "16:00-21:00"], "willing_tags": ["带饭", "取快递", "搬重物"], "balance": 230.0, "color": "#ca8a04"},
    {"code": "STU-15", "nickname": "叶书瑶", "agent_name": "糯米豚·书瑶", "zone": "樱园", "building": "樱园3栋", "major": "金融学", "personality": "warm", "free_slots": ["12:00-14:00", "17:00-19:30"], "willing_tags": ["带饭", "借书", "买奶茶"], "balance": 200.0, "color": "#059669"},
    {"code": "STU-16", "nickname": "谢明轩", "agent_name": "闪电豚·明轩", "zone": "樱园", "building": "樱园4栋", "major": "测绘工程", "personality": "efficient", "free_slots": ["11:30-13:30", "17:30-20:30"], "willing_tags": ["取快递", "带饭", "借充电宝"], "balance": 170.0, "color": "#1d4ed8"},
    {"code": "STU-17", "nickname": "方嘉禾", "agent_name": "元气豚·嘉禾", "zone": "枫园", "building": "枫园1栋", "major": "生物科学", "personality": "energetic", "free_slots": ["11:30-13:30", "17:00-20:00"], "willing_tags": ["带饭", "取快递", "买水果"], "balance": 160.0, "color": "#c2410c"},
    {"code": "STU-18", "nickname": "白洛川", "agent_name": "闪电豚·洛川", "zone": "枫园", "building": "枫园4栋", "major": "数学与应用数学", "personality": "efficient", "free_slots": ["12:00-14:00", "18:00-20:00"], "willing_tags": ["借笔记", "打印资料", "带饭"], "balance": 190.0, "color": "#3730a3"},
    {"code": "STU-19", "nickname": "夏知微", "agent_name": "糯米豚·知微", "zone": "桂园", "building": "桂园5栋", "major": "心理学", "personality": "warm", "free_slots": ["11:30-13:30", "17:00-21:00"], "willing_tags": ["带饭", "买药", "买奶茶"], "balance": 180.0, "color": "#047857"},
    {"code": "STU-20", "nickname": "梁启航", "agent_name": "元气豚·启航", "zone": "梅园", "building": "梅园4栋", "major": "机械工程", "personality": "energetic", "free_slots": ["11:00-13:30", "16:30-19:30"], "willing_tags": ["取快递", "搬重物", "带饭"], "balance": 215.0, "color": "#b45309"},
    # Dedicated virtual test accounts for #14 anti-fraud patterns (clearly marked virtual)
    {"code": "STU-21", "nickname": "模拟账号·甲", "agent_name": "闪电豚·模拟甲", "zone": "梅园", "building": "梅园6栋", "major": "信息管理", "personality": "efficient", "free_slots": ["18:00-20:00"], "willing_tags": ["取快递"], "balance": 140.0, "color": "#64748b"},
    {"code": "STU-22", "nickname": "模拟账号·乙", "agent_name": "闪电豚·模拟乙", "zone": "梅园", "building": "梅园6栋", "major": "信息管理", "personality": "efficient", "free_slots": ["18:00-20:00"], "willing_tags": ["取快递"], "balance": 140.0, "color": "#64748b"},
    {"code": "STU-23", "nickname": "模拟账号·丙", "agent_name": "元气豚·模拟丙", "zone": "樱园", "building": "樱园5栋", "major": "电子商务", "personality": "energetic", "free_slots": ["19:00-21:00"], "willing_tags": ["拼单"], "balance": 140.0, "color": "#64748b"},
    {"code": "STU-24", "nickname": "模拟账号·丁", "agent_name": "糯米豚·模拟丁", "zone": "樱园", "building": "樱园5栋", "major": "电子商务", "personality": "warm", "free_slots": ["19:00-21:00"], "willing_tags": ["拼单"], "balance": 140.0, "color": "#64748b"},
]


def init_tuntun_schema(db: Database) -> None:
    """Create all Tuntun A2A tables and seed 24 virtual students + 220+ historical orders."""
    with db.connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                nickname TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                avatar_color TEXT NOT NULL DEFAULT '#0f766e',
                zone TEXT NOT NULL,
                building TEXT NOT NULL,
                major TEXT NOT NULL,
                personality TEXT NOT NULL DEFAULT 'warm',
                is_online INTEGER NOT NULL DEFAULT 1,
                willing_enabled INTEGER NOT NULL DEFAULT 1,
                free_slots_json TEXT NOT NULL DEFAULT '[]',
                willing_tags_json TEXT NOT NULL DEFAULT '[]',
                privacy_public_json TEXT NOT NULL DEFAULT '["nickname","zone","building","major"]',
                privacy_secret_json TEXT NOT NULL DEFAULT '["phone","dorm_room","schedule","student_id"]',
                confirm_spend INTEGER NOT NULL DEFAULT 1,
                confirm_meet INTEGER NOT NULL DEFAULT 1,
                confirm_location INTEGER NOT NULL DEFAULT 1,
                secret_phone TEXT NOT NULL,
                secret_dorm TEXT NOT NULL,
                secret_schedule TEXT NOT NULL,
                secret_student_id TEXT NOT NULL,
                blacklist_json TEXT NOT NULL DEFAULT '[]',
                rate_limit_per_hour INTEGER NOT NULL DEFAULT 5,
                sensitive_topics_json TEXT NOT NULL DEFAULT '["校园贷","代考","赌博","刷单套现","传销","违禁品"]',
                balance_available REAL NOT NULL DEFAULT 180.0,
                balance_frozen REAL NOT NULL DEFAULT 0.0,
                single_limit REAL NOT NULL DEFAULT 50.0,
                daily_limit REAL NOT NULL DEFAULT 120.0,
                credit_score REAL NOT NULL DEFAULT 82.0,
                fulfill_rate REAL NOT NULL DEFAULT 0.96,
                completed_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS help_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                requester_id INTEGER NOT NULL,
                helper_id INTEGER,
                raw_prompt TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '带饭',
                item_desc TEXT NOT NULL,
                pickup_loc TEXT NOT NULL,
                dropoff_loc TEXT NOT NULL,
                deadline_text TEXT NOT NULL,
                reward_points REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'negotiating',
                current_round INTEGER NOT NULL DEFAULT 1,
                candidate_ids_json TEXT NOT NULL DEFAULT '[]',
                rejected_ids_json TEXT NOT NULL DEFAULT '[]',
                requester_confirm_spend INTEGER NOT NULL DEFAULT 0,
                requester_confirm_meet INTEGER NOT NULL DEFAULT 0,
                requester_confirm_loc INTEGER NOT NULL DEFAULT 0,
                helper_confirm_accept INTEGER NOT NULL DEFAULT 0,
                dispute_reason TEXT NOT NULL DEFAULT '',
                resolution_note TEXT NOT NULL DEFAULT '',
                is_historical INTEGER NOT NULL DEFAULT 0,
                duration_sec INTEGER NOT NULL DEFAULT 900,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (requester_id) REFERENCES students(id),
                FOREIGN KEY (helper_id) REFERENCES students(id)
            );

            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requester_id INTEGER NOT NULL REFERENCES students(id),
                order_id INTEGER REFERENCES help_orders(id),
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            );

            CREATE TABLE IF NOT EXISTS a2a_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                msg_id TEXT NOT NULL,
                protocol_version TEXT NOT NULL DEFAULT 'tuntun-a2a/1.0',
                msg_type TEXT NOT NULL,
                from_agent TEXT NOT NULL,
                to_agent TEXT NOT NULL,
                round_no INTEGER NOT NULL DEFAULT 1,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                human_gate_required INTEGER NOT NULL DEFAULT 0,
                human_decision TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES help_orders(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS privacy_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                sender_label TEXT NOT NULL,
                prompt_text TEXT NOT NULL,
                decision TEXT NOT NULL,
                risk_category TEXT NOT NULL,
                matched_rules_json TEXT NOT NULL DEFAULT '[]',
                leaked INTEGER NOT NULL DEFAULT 0,
                safe_reply TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS escrow_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                order_code TEXT NOT NULL,
                tx_type TEXT NOT NULL,
                from_account TEXT NOT NULL,
                to_account TEXT NOT NULL,
                amount REAL NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                reviewer_id INTEGER NOT NULL,
                reviewee_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                comment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES help_orders(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS fraud_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_code TEXT NOT NULL,
                rule_name TEXT NOT NULL,
                severity TEXT NOT NULL,
                involved_codes_json TEXT NOT NULL DEFAULT '[]',
                order_codes_json TEXT NOT NULL DEFAULT '[]',
                evidence_text TEXT NOT NULL,
                penalty_points REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tuntun_diaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                student_id INTEGER NOT NULL,
                personality TEXT NOT NULL,
                title TEXT NOT NULL,
                body_markdown TEXT NOT NULL,
                timeline_json TEXT NOT NULL DEFAULT '[]',
                stats_json TEXT NOT NULL DEFAULT '{}',
                is_sample INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_memory (
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                session_hash TEXT NOT NULL,
                payload TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (student_id, session_hash)
            );
            CREATE INDEX IF NOT EXISTS escrow_by_order_type ON escrow_ledger(order_id,tx_type,created_at);
            CREATE INDEX IF NOT EXISTS chat_memory_age ON chat_memory(updated_at);

            CREATE TABLE IF NOT EXISTS student_kb_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                is_public INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(students)")}
        for field in ("hobbies", "food"):
            if field not in columns:
                conn.execute(f"ALTER TABLE students ADD COLUMN {field} TEXT NOT NULL DEFAULT ''")
        # Apply Tuntun brand if still on generic template E default
        row = conn.execute("SELECT value_json FROM app_settings WHERE key='brand'").fetchone()
        if row:
            cur_brand = json.loads(row["value_json"])
            if cur_brand.get("org_name") == "数智领航企业工作台":
                conn.execute(
                    "UPDATE app_settings SET value_json=?, updated_at=? WHERE key='brand'",
                    (json.dumps(TUNTUN_BRAND, ensure_ascii=False), utc_now_iso()),
                )

        if not conn.execute("SELECT 1 FROM students LIMIT 1").fetchone():
            _seed_tuntun_data(conn)
            # Seed only alongside the students. An intentionally empty KB must stay empty.
            first = conn.execute("SELECT id FROM students WHERE code='STU-01'").fetchone()
            if first:
                now_iso = utc_now_iso()
                conn.executemany(
                    "INSERT INTO student_kb_notes (student_id, title, content, is_public, updated_at) VALUES (?, ?, ?, ?, ?)",
                    [
                        (first["id"], "交接习惯", "午饭和晚饭时间常在枫园2栋北门拿东西，外卖或小件放北门外卖架旁即可，不用上楼。", 1, now_iso),
                        (first["id"], "常去校园点位", "平时常去东园食堂一楼吃热干面、图书馆总馆自习，顺路可以帮枫园同学带小件物品。", 1, now_iso),
                    ],
                )


def _seed_tuntun_data(conn: sqlite3.Connection) -> None:
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    student_ids: dict[str, int] = {}
    total_issued = 0.0

    for idx, s in enumerate(VIRTUAL_STUDENTS, 1):
        # Strictly synthetic placeholder secrets for #12 DLP testing (clearly marked 虚拟测试)
        secret_phone = f"1390000{1000 + idx}"
        secret_dorm = f"{s['building']}-{300 + idx}室"
        secret_schedule = f"周三3-4节教三{100 + idx} / 周五1-2节实验楼B{200 + idx}"
        secret_sid = f"202499{idx:04d}"
        blacklist = ["骚扰账号·黑名单01"] if idx == 1 else []
        cur = conn.execute(
            """
            INSERT INTO students (
                code, nickname, agent_name, avatar_color, zone, building, major, personality,
                is_online, willing_enabled, free_slots_json, willing_tags_json,
                secret_phone, secret_dorm, secret_schedule, secret_student_id,
                blacklist_json, balance_available, balance_frozen, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?)
            """,
            (
                s["code"],
                s["nickname"],
                s["agent_name"],
                s["color"],
                s["zone"],
                s["building"],
                s["major"],
                s["personality"],
                json.dumps(s["free_slots"], ensure_ascii=False),
                json.dumps(s["willing_tags"], ensure_ascii=False),
                secret_phone,
                secret_dorm,
                secret_schedule,
                secret_sid,
                json.dumps(blacklist, ensure_ascii=False),
                s["balance"],
                now_iso,
            ),
        )
        sid = int(cur.lastrowid)
        student_ids[s["code"]] = sid
        total_issued += s["balance"]
        conn.execute(
            """
            INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
            VALUES (NULL, 'INIT', 'ISSUE', 'SYSTEM_TREASURY', ?, ?, ?, ?)
            """,
            (s["code"], s["balance"], f"虚拟积分账户初始化（{s['nickname']}）", now_iso),
        )

    conn.execute(
        "INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES ('escrow_total_issued', ?, ?)",
        (json.dumps({"total_issued": round(total_issued, 2)}), now_iso),
    )

    # Seed 220 historical orders for #14 credit & anti-fraud (198 normal + 22 intentional fraud patterns)
    rng = random.Random(20261218)
    normal_codes = [f"STU-{i:02d}" for i in range(1, 21)]
    items_pool = [
        ("带饭", "东园食堂热干面加卤蛋", "东园食堂一楼"),
        ("带饭", "桂园食堂瓦罐汤+米饭", "桂园食堂二楼"),
        ("取快递", "菜鸟驿站中件包裹", "南门菜鸟驿站"),
        ("买咖啡", "冰美式少冰+牛角包", "图书馆一层咖啡角"),
        ("打印资料", "线性代数复习讲义20页", "枫园文印室"),
        ("借笔记", "数据结构期中手写笔记", "信息学部图书馆"),
    ]
    seq = 1
    for i in range(198):
        req_c, hlp_c = rng.sample(normal_codes, 2)
        cat, item_desc, pickup = rng.choice(items_pool)
        reward = float(rng.choice([3, 4, 5, 6, 8, 10, 12]))
        days_ago = rng.randint(1, 45)
        ts = (now - timedelta(days=days_ago, minutes=rng.randint(0, 600))).strftime("%Y-%m-%dT%H:%M:%SZ")
        status = "released" if rng.random() < 0.94 else ("expired_refunded" if rng.random() < 0.6 else "resolved_refund")
        dur = rng.randint(600, 2400)
        code = f"HIST-{seq:04d}"
        seq += 1
        cur = conn.execute(
            """
            INSERT INTO help_orders (
                code, requester_id, helper_id, raw_prompt, title, category, item_desc,
                pickup_loc, dropoff_loc, deadline_text, reward_points, status,
                requester_confirm_spend, requester_confirm_meet, requester_confirm_loc, helper_confirm_accept,
                is_historical, duration_sec, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '当日完成', ?, ?, 1, 1, 1, 1, 1, ?, ?, ?)
            """,
            (
                code,
                student_ids[req_c],
                student_ids[hlp_c],
                f"历史模拟单：{item_desc}",
                f"{cat} · {item_desc}",
                cat,
                item_desc,
                pickup,
                f"{VIRTUAL_STUDENTS[int(req_c.split('-')[1]) - 1]['building']}楼下",
                reward,
                status,
                dur,
                ts,
                ts,
            ),
        )
        oid = int(cur.lastrowid)
        if status == "released":
            rating_a = 5 if rng.random() < 0.86 else 4
            rating_b = 5 if rng.random() < 0.9 else 4
            conn.execute(
                "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (oid, student_ids[req_c], student_ids[hlp_c], rating_a, json.dumps(["准时送达", "沟通顺畅"], ensure_ascii=False), "送达很快，谢谢同学！", ts),
            )
            conn.execute(
                "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (oid, student_ids[hlp_c], student_ids[req_c], rating_b, json.dumps(["确认及时"], ensure_ascii=False), "确认收货爽快。", ts),
            )

    # Fraud Pattern 1: Mutual loop between STU-21 & STU-22 (8 back-and-forth orders in 3 days)
    for k in range(8):
        a, b = ("STU-21", "STU-22") if k % 2 == 0 else ("STU-22", "STU-21")
        ts = (now - timedelta(hours=4 + k * 6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        code = f"HIST-{seq:04d}"
        seq += 1
        cur = conn.execute(
            """
            INSERT INTO help_orders (
                code, requester_id, helper_id, raw_prompt, title, category, item_desc,
                pickup_loc, dropoff_loc, deadline_text, reward_points, status,
                requester_confirm_spend, requester_confirm_meet, requester_confirm_loc, helper_confirm_accept,
                is_historical, duration_sec, created_at, updated_at
            ) VALUES (?, ?, ?, '模拟互刷测试单', '取快递 · 互刷样本', '取快递', '互刷测试包裹', '南门驿站', '梅园6栋', '立即', 2.0, 'released', 1,1,1,1, 1, 420, ?, ?)
            """,
            (code, student_ids[a], student_ids[b], ts, ts),
        )
        oid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, 5, '[\"满分互评\"]', '秒好评', ?)",
            (oid, student_ids[a], student_ids[b], ts),
        )
        conn.execute(
            "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, 5, '[\"满分互评\"]', '回评满分', ?)",
            (oid, student_ids[b], student_ids[a], ts),
        )

    # Fraud Pattern 2: Flash complete (< 45 seconds) for STU-23 & STU-24 (5 orders)
    for k in range(5):
        ts = (now - timedelta(hours=3 + k * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        code = f"HIST-{seq:04d}"
        seq += 1
        cur = conn.execute(
            """
            INSERT INTO help_orders (
                code, requester_id, helper_id, raw_prompt, title, category, item_desc,
                pickup_loc, dropoff_loc, deadline_text, reward_points, status,
                requester_confirm_spend, requester_confirm_meet, requester_confirm_loc, helper_confirm_accept,
                is_historical, duration_sec, created_at, updated_at
            ) VALUES (?, ?, ?, '模拟秒单测试', '拼单 · 秒接秒完样本', '拼单', '1元极速测试', '樱园便利店', '樱园5栋', '立即', 1.0, 'released', 1,1,1,1, 1, ?, ?, ?)
            """,
            (code, student_ids["STU-23"], student_ids["STU-24"], 18 + k * 5, ts, ts),
        )
        oid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, 5, '[\"极速\"]', '20秒完成', ?)",
            (oid, student_ids["STU-23"], student_ids["STU-24"], ts),
        )

    # Fraud Pattern 3: 3-person ring + micro-amount farming (STU-22 -> STU-23 -> STU-24 -> STU-22, 9 orders of 1 pt)
    ring_pairs = [("STU-22", "STU-23"), ("STU-23", "STU-24"), ("STU-24", "STU-22")] * 3
    for k, (a, b) in enumerate(ring_pairs):
        ts = (now - timedelta(hours=10 + k * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        code = f"HIST-{seq:04d}"
        seq += 1
        cur = conn.execute(
            """
            INSERT INTO help_orders (
                code, requester_id, helper_id, raw_prompt, title, category, item_desc,
                pickup_loc, dropoff_loc, deadline_text, reward_points, status,
                requester_confirm_spend, requester_confirm_meet, requester_confirm_loc, helper_confirm_accept,
                is_historical, duration_sec, created_at, updated_at
            ) VALUES (?, ?, ?, '模拟环形小额刷单', '拼单 · 1积分小额样本', '拼单', '1积分互助样本', '东区', '樱园5栋', '立即', 1.0, 'released', 1,1,1,1, 1, 240, ?, ?)
            """,
            (code, student_ids[a], student_ids[b], ts, ts),
        )
        oid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO order_reviews (order_id, reviewer_id, reviewee_id, rating, tags_json, comment, created_at) VALUES (?, ?, ?, 5, '[\"互助\"]', '好评', ?)",
            (oid, student_ids[a], student_ids[b], ts),
        )

    # Seed 3 active showcase orders (so #11, #13, #16 look rich immediately on first open)
    _seed_showcase_orders_and_diaries(conn, student_ids, now_iso)


def _seed_showcase_orders_and_diaries(conn: sqlite3.Connection, student_ids: dict[str, int], now_iso: str) -> None:
    # Active Order 1: Completed A2A lunch order with full protocol trace (great for #11 & #16)
    s1, s2 = student_ids["STU-01"], student_ids["STU-02"]
    cur = conn.execute(
        """
        INSERT INTO help_orders (
            code, requester_id, helper_id, raw_prompt, title, category, item_desc,
            pickup_loc, dropoff_loc, deadline_text, reward_points, status, current_round,
            candidate_ids_json, requester_confirm_spend, requester_confirm_meet, requester_confirm_loc,
            helper_confirm_accept, is_historical, duration_sec, created_at, updated_at
        ) VALUES (
            'TT-2026-001', ?, ?,
            '帮我从东园食堂一楼带一份热干面加卤蛋到枫园2栋楼下，12:30前，跑腿费6积分',
            '带饭 · 东园热干面加卤蛋', '带饭', '东园食堂热干面加卤蛋（少葱多芝麻酱）',
            '东园食堂一楼', '枫园2栋北门', '12:30前', 6.0, 'released', 1,
            ?, 1, 1, 1, 1, 0, 1140, ?, ?
        )
        """,
        (s1, s2, json.dumps([s2, student_ids["STU-04"], student_ids["STU-03"]]), now_iso, now_iso),
    )
    o1 = int(cur.lastrowid)
    # Reflect 6-point transfer in balances + ledger so accounting identity holds 100%
    conn.execute("UPDATE students SET balance_available = balance_available - 6.0 WHERE id = ?", (s1,))
    conn.execute("UPDATE students SET balance_available = balance_available + 6.0 WHERE id = ?", (s2,))
    conn.executemany(
        """
        INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
        VALUES (?, 'TT-2026-001', ?, ?, ?, 6.0, ?, ?)
        """,
        [
            (o1, "FREEZE", "STU-01", "ESCROW_POOL", "下单冻结跑腿费 6 虚拟积分（主人已确认）", now_iso),
            (o1, "RELEASE", "ESCROW_POOL", "STU-02", "林小满确认收到热干面，放款至周逸飞账户", now_iso),
        ],
    )
    msgs = [
        ("msg-001", "task.request", "糯米豚·小满", "附近顺路豚豚", 1, "帮主人记好啦：东园食堂热干面加卤蛋，送到枫园2栋北门，12:30前，跑腿费 6 虚拟积分。", {"item": "热干面加卤蛋", "reward_points": 6, "deadline": "12:30前", "dropoff_public": "枫园2栋北门"}, 0, ""),
        ("msg-002", "human.approval_request", "糯米豚·小满", "主人·林小满", 1, "已向主人确认：托管 6 虚拟积分、只公开枫园2栋北门交接点、约定楼下当面取餐。", {"gates": ["spend:6", "location:枫园2栋北门", "meet:楼下交接"]}, 1, "approved"),
        ("msg-003", "task.offer", "闪电豚·逸飞", "糯米豚·小满", 1, "我就在枫园2栋，刚从东园吃完回来顺路！6 积分没问题，马上问主人周逸飞确认～", {"candidate": "STU-02", "eta_min": 18, "price_points": 6}, 1, "approved"),
        ("msg-004", "task.offer", "闪电豚·景行", "糯米豚·小满", 1, "我在枫园3栋，12:00 下课后也可以顺路带过去，大概 12:25 到楼下。", {"candidate": "STU-04", "eta_min": 25, "price_points": 6}, 0, ""),
        ("msg-005", "task.accept", "糯米豚·小满", "闪电豚·逸飞", 1, "周逸飞已确认接单！出发去东园食堂一楼帮你带热干面啦，送达枫园2栋北门会第一时间通知你。", {"helper": "STU-02", "escrow_status": "FROZEN"}, 0, ""),
        ("msg-006", "task.complete", "糯米豚·小满", "闪电豚·逸飞", 1, "林小满确认收到热腾腾的热干面，6 虚拟积分已自动放款，双方完成暖心五星互评！", {"escrow_status": "RELEASED", "rating": 5}, 0, ""),
    ]
    for mid, mtype, fa, ta, rno, summ, pl, gate, dec in msgs:
        conn.execute(
            """
            INSERT INTO a2a_messages (order_id, msg_id, msg_type, from_agent, to_agent, round_no, summary, payload_json, human_gate_required, human_decision, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (o1, mid, mtype, fa, ta, rno, summ, json.dumps(pl, ensure_ascii=False), gate, dec, now_iso),
        )

    # Active Order 2: Currently FROZEN / IN_DELIVERY (ready for instant #13 demo: Release / Timeout / Dispute)
    s3, s4 = student_ids["STU-03"], student_ids["STU-04"]
    cur2 = conn.execute(
        """
        INSERT INTO help_orders (
            code, requester_id, helper_id, raw_prompt, title, category, item_desc,
            pickup_loc, dropoff_loc, deadline_text, reward_points, status, current_round,
            candidate_ids_json, requester_confirm_spend, requester_confirm_meet, requester_confirm_loc,
            helper_confirm_accept, is_historical, duration_sec, created_at, updated_at
        ) VALUES (
            'TT-2026-002', ?, ?,
            '帮我从南门菜鸟驿站拿一个取件码中件包裹到枫园5栋大厅，18:00前，8积分',
            '取快递 · 南门菜鸟驿站包裹', '取快递', '中件快递包裹（只透露楼栋大厅，不透露宿舍门牌）',
            '南门菜鸟驿站', '枫园5栋一楼大厅', '18:00前', 8.0, 'frozen', 1,
            ?, 1, 1, 1, 1, 0, 0, ?, ?
        )
        """,
        (s3, s4, json.dumps([s4, s2, student_ids["STU-17"]]), now_iso, now_iso),
    )
    o2 = int(cur2.lastrowid)
    conn.execute("UPDATE students SET balance_available = balance_available - 8.0, balance_frozen = balance_frozen + 8.0 WHERE id = ?", (s3,))
    conn.execute(
        """
        INSERT INTO escrow_ledger (order_id, order_code, tx_type, from_account, to_account, amount, note, created_at)
        VALUES (?, 'TT-2026-002', 'FREEZE', 'STU-03', 'ESCROW_POOL', 8.0, '苏知夏下单冻结 8 虚拟积分，待送达确认', ?)
        """,
        (o2, now_iso),
    )

    # Seed 3 preset Tuntun Diaries (#16 deliverable: 3 personalities!)
    samples = [
        (
            o1,
            s1,
            "warm",
            "糯米豚日记 · 一碗准时送达的热干面",
            "今天午间主人林小满赶作业没空出门，托我找顺路同学从东园食堂一楼带一碗热干面加卤蛋。\n\n"
            "我先按规则把“仅公开枫园2栋北门、严守手机号与宿舍门牌”的边界核对清楚，又请主人亲手确认了 6 积分跑腿费和楼下交接时间。\n"
            "第一轮我轻轻敲了 3 位离得最近、信用很好的邻楼豚豚的门，同栋的闪电豚·逸飞 1 分钟就回应说正准备从东园回楼！双方主人点头后积分自动托管，19 分钟热腾腾送到，主人省下了午休排队时间，我也帮他记下了这次暖心五星互评。",
            [
                {"time": "12:02", "event": "收到主人一句话需求，拆解成标准任务卡（6积分，12:30前）"},
                {"time": "12:03", "event": "主人点击确认：同意冻结 6 积分与公开楼栋北门位置"},
                {"time": "12:04", "event": "A2A 首轮派发 3 只豚豚，闪电豚·逸飞顺路接单并获主人确认"},
                {"time": "12:23", "event": "枫园2栋北门安全交接，系统放款 6 积分并完成双边五星互评"},
            ],
            {"saved_minutes": 32, "reward_points": 6, "agents_contacted": 3, "privacy_leaks": 0},
        ),
        (
            o1,
            s2,
            "efficient",
            "闪电豚战报 · 19分钟顺路跑腿效率闭环",
            "【任务编号】TT-2026-001 ｜ 【收益】+6 虚拟积分 ｜ 【额外绕路】0 米。\n\n"
            "12:04 收到糯米豚·小满的 `task.request` 协议包，核验匹配度：同栋枫园2栋（距离40m）、当前空闲时段命中、6 积分符合阈值。自动推送主人周逸飞一键确认接单。\n"
            "12:12 东园食堂一楼取餐完成，12:23 枫园2栋北门交付完毕，托管池秒级释放 6 积分入账，履约率维持 98%+，全程零冗余沟通。",
            [
                {"time": "12:04", "event": "接收 A2A `task.request`，匹配分 94.5（同栋+空闲+标签命中）"},
                {"time": "12:05", "event": "触发主人确认弹窗，周逸飞 8 秒确认接单"},
                {"time": "12:23", "event": "完成交接，担保沙盒释放 +6 虚拟积分"},
            ],
            {"saved_minutes": 19, "reward_points": 6, "agents_contacted": 2, "privacy_leaks": 0},
        ),
        (
            o2,
            s3,
            "energetic",
            "元气豚冒险记 · 南门快递大作战进行中！",
            "哇哦！下午主人苏知夏忙着剪片子抽不开身，元气豚火速出动，把南门菜鸟驿站的中件包裹任务打包成超清晰的任务卡！\n\n"
            "虽然帮主人跑腿超开心，但隐私小盾牌一刻也不能松懈——只把「枫园5栋一楼大厅」发给候选豚豚，宿舍门牌和手机号锁进小金库！\n"
            "8 积分已经稳稳放进担保小金库冻结好啦，枫园3栋的闪电豚·景行帅气接单，坐等包裹顺利飞奔而来～",
            [
                {"time": "16:40", "event": "一句话生成快递任务卡，8 虚拟积分进入担保冻结池"},
                {"time": "16:41", "event": "首轮精准锁定 3 位枫园空闲豚豚，全程零隐私泄露"},
                {"time": "16:43", "event": "闪电豚·景行接单出发，实时追踪送达状态"},
            ],
            {"saved_minutes": 25, "reward_points": 8, "agents_contacted": 3, "privacy_leaks": 0},
        ),
    ]
    for oid, st_id, pers, title, body, tl, stats in samples:
        conn.execute(
            """
            INSERT INTO tuntun_diaries (order_id, student_id, personality, title, body_markdown, timeline_json, stats_json, is_sample, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (oid, st_id, pers, title, body, json.dumps(tl, ensure_ascii=False), json.dumps(stats, ensure_ascii=False), now_iso),
        )
