"""SQLite storage, schema migrations, and enterprise seed data for Template E."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_BRAND = {
    "org_name": "数智领航企业工作台",
    "product_title": "FDE 智能业务协同平台",
    "product_subtitle": "ENTERPRISE FDE WORKBENCH",
    "tagline": "从一线业务单据，到可审计、可署名的企业级决策协同。",
    "description": "融合业务台账、知识文档溯源、AI 协同问答与分级权限审计；支持 10 秒企业换皮与单端口独立交付。",
    "brand_color": "#1d4ed8",
    "brand_hover": "#1e40af",
    "brand_soft": "#eff6ff",
    "brand_line": "#bfdbfe",
    "monogram": "FD",
    "demo_mode": True,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt_hex}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, expected = stored.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(actual, expected)
    except ValueError:
        return False


class Database:
    """Thread-safe SQLite wrapper (connection per call, WAL mode)."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'member',
                    department TEXT NOT NULL DEFAULT '业务部',
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workspace_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    owner_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    metric_label TEXT NOT NULL DEFAULT '预计金额(万元)',
                    metric_value REAL NOT NULL DEFAULT 0,
                    source_ref TEXT NOT NULL DEFAULT '人工录入',
                    summary TEXT NOT NULL DEFAULT '',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS item_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER NOT NULL,
                    author TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (item_id) REFERENCES workspace_items(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    uploaded_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS doc_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    source_label TEXT NOT NULL,
                    content TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS ai_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    mode TEXT NOT NULL DEFAULT 'offline',
                    model TEXT NOT NULL DEFAULT '',
                    asked_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            self._seed_defaults(conn)

    def _seed_defaults(self, conn: sqlite3.Connection) -> None:
        now = utc_now_iso()
        if not conn.execute("SELECT 1 FROM app_settings WHERE key='brand'").fetchone():
            conn.execute(
                "INSERT INTO app_settings (key, value_json, updated_at) VALUES ('brand', ?, ?)",
                (json.dumps(DEFAULT_BRAND, ensure_ascii=False), now),
            )

        if not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            # shortcut: default demo password for instant on-site trial; override with FDE_ADMIN_PASSWORD in prod.
            admin_pwd = os.getenv("FDE_ADMIN_PASSWORD", "admin123")
            conn.execute(
                """
                INSERT INTO users (username, display_name, role, department, password_hash, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                ("admin", "系统管理员", "owner", "交付与运营中心", hash_password(admin_pwd), now),
            )
            conn.execute(
                """
                INSERT INTO users (username, display_name, role, department, password_hash, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                ("analyst", "林悦（业务专员）", "member", "客户运营部", hash_password("demo1234"), now),
            )

        if not conn.execute("SELECT 1 FROM workspace_items LIMIT 1").fetchone():
            seed_items = [
                (
                    "ORD-2026-001",
                    "华中制造产线视觉质检与异常闭环工单",
                    "交付项目",
                    "张明远",
                    "in_progress",
                    "high",
                    "合同预算(万元)",
                    48.5,
                    "客户需求访谈纪要 / 第2页",
                    "需打通车间 MES 不良品拍照上传、缺陷自动归因及班组长审核闭环，要求离线局域网可用。",
                    ["智能制造", "局域网部署", "视觉质检"],
                ),
                (
                    "ORD-2026-002",
                    "供应链季度对账差异核查与发票归档台",
                    "风控审计",
                    "林悦",
                    "review",
                    "high",
                    "核对差异(万元)",
                    12.4,
                    "Q4供应商对账单.xlsx / Sheet1#R14",
                    "识别出 3 笔跨月入库单与发票含税价偏差超过 2%，需采购复核并导出盖章版核查报告。",
                    ["财务对账", "确定性校验", "高优先级"],
                ),
                (
                    "ORD-2026-003",
                    "重点客户续约风险预警与跟进清单",
                    "客户运营",
                    "陈思琪",
                    "open",
                    "medium",
                    "年续约额(万元)",
                    86.0,
                    "CRM月度活跃快照 / 2026-12",
                    "近 30 天登录频次下降超 40% 的 6 家客户已自动进入跟进队列，待安排客户经理回访。",
                    ["客户成功", "流失预警"],
                ),
                (
                    "ORD-2026-004",
                    "门店备货损耗分析与周度补货策略",
                    "经营分析",
                    "林悦",
                    "done",
                    "medium",
                    "月均降本(万元)",
                    6.8,
                    "门店经营实验数据.xlsx / 门店实验",
                    "试点 12 家门店启用临期提醒与分时段备货后，综合食材损耗率由 8.0% 降至 5.1%。",
                    ["连锁零售", "降本增效", "已验收"],
                ),
                (
                    "ORD-2026-005",
                    "招投标文件合规条款比对与评分自检",
                    "法务合规",
                    "张明远",
                    "review",
                    "low",
                    "标的金额(万元)",
                    120.0,
                    "招标技术规范书.docx / 第8条",
                    "已完成 28 项实质性响应条款逐条映射，仍有 2 项资质有效期证明需补充原件扫描件。",
                    ["招投标", "条款溯源"],
                ),
            ]
            for code, title, cat, owner, status, priority, mlabel, mval, src, summary, tags in seed_items:
                cur = conn.execute(
                    """
                    INSERT INTO workspace_items (
                        code, title, category, owner_name, status, priority,
                        metric_label, metric_value, source_ref, summary, tags_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (code, title, cat, owner, status, priority, mlabel, mval, src, summary, json.dumps(tags, ensure_ascii=False), now, now),
                )
                item_id = cur.lastrowid
                conn.execute(
                    "INSERT INTO item_notes (item_id, author, content, created_at) VALUES (?, ?, ?, ?)",
                    (item_id, owner, f"系统初始化建档，来源：{src}。", now),
                )

            conn.execute(
                "INSERT INTO audit_logs (actor, action, target, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                ("system", "seed_workspace", "workspace_items", "初始化 5 条企业示例业务单据与默认管理员账号", now),
            )

    def get_brand(self) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key='brand'").fetchone()
            data = json.loads(row["value_json"]) if row else {}
            merged = {**DEFAULT_BRAND, **data}
            return merged

    def update_brand(self, updates: dict[str, Any], actor: str) -> dict[str, Any]:
        current = self.get_brand()
        merged = {**current, **{k: v for k, v in updates.items() if v is not None}}
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at) VALUES ('brand', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                """,
                (json.dumps(merged, ensure_ascii=False), now),
            )
            self.log_audit_conn(conn, actor, "update_brand", "brand", f"更新品牌为「{merged['org_name']}」")
        return merged

    def create_session(self, user_id: int, days: int = 7) -> str:
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires = (now + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, user_id, now.strftime("%Y-%m-%dT%H:%M:%SZ"), expires),
            )
            conn.execute("UPDATE users SET last_login_at=? WHERE id=?", (now.strftime("%Y-%m-%dT%H:%M:%SZ"), user_id))
        return token

    def get_user_by_token(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role, u.department, u.is_active, u.last_login_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ? AND s.expires_at > ? AND u.is_active = 1
                """,
                (token, now),
            ).fetchone()
            return dict(row) if row else None

    def delete_session(self, token: str | None) -> None:
        if not token:
            return
        with self.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def log_audit_conn(self, conn: sqlite3.Connection, actor: str, action: str, target: str, detail: str = "") -> None:
        conn.execute(
            "INSERT INTO audit_logs (actor, action, target, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (actor, action, target, detail, utc_now_iso()),
        )

    def log_audit(self, actor: str, action: str, target: str, detail: str = "") -> None:
        with self.connect() as conn:
            self.log_audit_conn(conn, actor, action, target, detail)
