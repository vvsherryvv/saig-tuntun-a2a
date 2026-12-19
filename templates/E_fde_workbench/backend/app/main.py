"""FastAPI application for Template E (Commercial FDE Workbench Starter Shell)."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

TEMPLATE_ROOT = Path(__file__).resolve().parents[2]
SAIG_ROOT = Path(__file__).resolve().parents[4]
for candidate in (TEMPLATE_ROOT, SAIG_ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from core import exporters
from core.doc_parser import ensure_size, parse_document_bytes, parse_tabular_bytes, safe_filename
from core.llm_client import LLMClient
from backend.app.db import Database, hash_password, utc_now_iso, verify_password
from backend.app.tuntun_db import init_tuntun_schema
from backend.app.tuntun_routes import build_tuntun_router
from backend.app.tuntun_timeout import timeout_lifespan
from backend.app.schemas import (
    AIRun,
    AskRequest,
    AuditEntry,
    BrandConfig,
    BrandUpdateRequest,
    Citation,
    CreateItemRequest,
    CreateNoteRequest,
    CreateUserRequest,
    DashboardResponse,
    DocumentInfo,
    ItemNote,
    LLMStatusResponse,
    LLMUpdateRequest,
    LoginRequest,
    StatusCount,
    UpdateItemRequest,
    UpdateUserRequest,
    UserProfile,
    WorkspaceItem,
)

SESSION_COOKIE = "fde_session"
STATUS_LABELS = {
    "open": "待启动",
    "in_progress": "推进中",
    "review": "待复核",
    "done": "已闭环",
}
ROLE_RANK = {"member": 1, "admin": 2, "owner": 3}


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    words = re.findall(r"[a-z0-9_]{2,}", lowered)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]{2,}", lowered)
    grams: list[str] = list(words)
    for run in cjk_runs:
        grams.append(run)
        if len(run) > 2:
            grams.extend(run[i : i + 2] for i in range(len(run) - 1))
    return list(dict.fromkeys(grams))


def _excerpt_around(text: str, terms: list[str], limit: int = 220) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    lowered = clean.lower()
    pos = -1
    for term in terms:
        idx = lowered.find(term)
        if idx != -1:
            pos = idx
            break
    if pos == -1 or pos < limit // 2:
        return clean[:limit] + "…"
    start = max(0, pos - 60)
    end = min(len(clean), start + limit)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


def _row_to_item(row: Any, notes: list[ItemNote] | None = None) -> WorkspaceItem:
    return WorkspaceItem(
        id=row["id"],
        code=row["code"],
        title=row["title"],
        category=row["category"],
        owner_name=row["owner_name"],
        status=row["status"],
        priority=row["priority"],
        metric_label=row["metric_label"],
        metric_value=float(row["metric_value"]),
        source_ref=row["source_ref"],
        summary=row["summary"],
        tags=json.loads(row["tags_json"] or "[]"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        notes=notes or [],
    )


def create_app(db_path: Path | None = None, frontend_dist: Path | None = None, *, tuntun_demo: bool = False) -> FastAPI:
    resolved_db = db_path or Path(os.getenv("FDE_DB_PATH", str(TEMPLATE_ROOT / "data" / "workbench.db")))
    resolved_dist = frontend_dist or (TEMPLATE_ROOT / "frontend" / "dist")
    db = Database(resolved_db)
    init_tuntun_schema(db)
    llm = LLMClient()
    if llm.config.base_url == "https://api.openai.com/v1" and not llm.config.api_key:
        llm.config.base_url = "https://api.deepseek.com"
        llm.config.model = "deepseek-flash"

    app = FastAPI(
        lifespan=timeout_lifespan(db, tuntun_demo),
        title="Tuntun A2A Campus Mutual-Aid Platform API",
        version="1.0.0",
        description="Wuhan Youth Card Tuntun A2A Campus Mutual-Aid Platform (#11-#16).",
    )
    app.state.db = db
    app.state.llm = llm
    def require_demo():
        if not tuntun_demo:
            raise HTTPException(403, "虚拟同学体验仅支持本机演示，请使用 run.sh 启动")

    app.include_router(build_tuntun_router(db, llm), dependencies=[Depends(require_demo)])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/tuntun/"):
            return JSONResponse({"detail": "参数格式或长度不正确，请检查后重试。"}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    def _extract_token(request: Request) -> str | None:
        cookie_token = request.cookies.get(SESSION_COOKIE)
        if cookie_token:
            return cookie_token
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return None

    def require_user(request: Request) -> UserProfile:
        user = db.get_user_by_token(_extract_token(request))
        if not user:
            raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
        return UserProfile(
            id=user["id"],
            username=user["username"],
            display_name=user["display_name"],
            role=user["role"],
            department=user["department"],
            is_active=bool(user["is_active"]),
            last_login_at=user["last_login_at"],
        )

    def require_admin(user: UserProfile = Depends(require_user)) -> UserProfile:
        if ROLE_RANK.get(user.role, 0) < ROLE_RANK["admin"]:
            raise HTTPException(status_code=403, detail="需要管理员权限")
        return user

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "db": str(resolved_db), "llm_configured": llm.config.configured}

    @app.get("/api/brand", response_model=BrandConfig)
    def get_brand() -> BrandConfig:
        return BrandConfig(**db.get_brand())

    @app.put("/api/brand", response_model=BrandConfig)
    def update_brand(body: BrandUpdateRequest, user: UserProfile = Depends(require_admin)) -> BrandConfig:
        updated = db.update_brand(body.model_dump(exclude_none=True), actor=user.username)
        return BrandConfig(**updated)

    @app.post("/api/auth/login", response_model=UserProfile)
    def login(body: LoginRequest, response: Response) -> UserProfile:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (body.username.strip(),)
            ).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="账号或密码错误")
        if not row["is_active"]:
            raise HTTPException(status_code=403, detail="该账号已被停用，请联系管理员")
        token = db.create_session(row["id"])
        db.log_audit(row["username"], "login", "session", "用户登录工作台")
        response.set_cookie(
            key=SESSION_COOKIE,
            value=token,
            httponly=True,
            samesite="lax",
            max_age=7 * 24 * 3600,
        )
        return UserProfile(
            id=row["id"],
            username=row["username"],
            display_name=row["display_name"],
            role=row["role"],
            department=row["department"],
            is_active=True,
            last_login_at=utc_now_iso(),
        )

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response) -> dict[str, bool]:
        token = _extract_token(request)
        user = db.get_user_by_token(token)
        if user:
            db.log_audit(user["username"], "logout", "session", "退出登录")
        db.delete_session(token)
        response.delete_cookie(SESSION_COOKIE)
        return {"ok": True}

    @app.get("/api/auth/session")
    def session_probe(request: Request) -> dict[str, UserProfile | None]:
        user = db.get_user_by_token(_extract_token(request))
        if not user:
            return {"user": None}
        return {
            "user": UserProfile(
                id=user["id"],
                username=user["username"],
                display_name=user["display_name"],
                role=user["role"],
                department=user["department"],
                is_active=bool(user["is_active"]),
                last_login_at=user["last_login_at"],
            )
        }

    @app.get("/api/auth/me", response_model=UserProfile)
    def me(user: UserProfile = Depends(require_user)) -> UserProfile:
        return user

    @app.get("/api/dashboard", response_model=DashboardResponse)
    def dashboard(_: UserProfile = Depends(require_user)) -> DashboardResponse:
        with db.connect() as conn:
            items = conn.execute("SELECT * FROM workspace_items ORDER BY updated_at DESC, id DESC").fetchall()
            doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunk_count = conn.execute("SELECT COUNT(*) FROM doc_chunks").fetchone()[0]
            ai_count = conn.execute("SELECT COUNT(*) FROM ai_runs").fetchone()[0]
            audit_rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 12").fetchall()

        counts = {k: 0 for k in STATUS_LABELS}
        total_val = 0.0
        high_open = 0
        priority_items: list[WorkspaceItem] = []
        for row in items:
            st = row["status"]
            if st in counts:
                counts[st] += 1
            total_val += float(row["metric_value"])
            if row["priority"] == "high" and st != "done":
                high_open += 1
            if len(priority_items) < 6:
                priority_items.append(_row_to_item(row))

        return DashboardResponse(
            total_items=len(items),
            high_priority_open=high_open,
            completed_items=counts["done"],
            total_metric_value=round(total_val, 2),
            document_count=doc_count,
            chunk_count=chunk_count,
            ai_run_count=ai_count,
            status_breakdown=[
                StatusCount(status=k, label=label, count=counts[k])  # type: ignore[arg-type]
                for k, label in STATUS_LABELS.items()
            ],
            priority_items=priority_items,
            recent_audit=[AuditEntry(**dict(r)) for r in audit_rows],
        )

    @app.get("/api/items", response_model=list[WorkspaceItem])
    def list_items(
        q: str = Query(default="", max_length=120),
        status: str = Query(default="", max_length=30),
        category: str = Query(default="", max_length=40),
        _: UserProfile = Depends(require_user),
    ) -> list[WorkspaceItem]:
        sql = "SELECT * FROM workspace_items WHERE 1=1"
        params: list[Any] = []
        if status and status in STATUS_LABELS:
            sql += " AND status = ?"
            params.append(status)
        if category:
            sql += " AND category = ?"
            params.append(category)
        if q.strip():
            like = f"%{q.strip()}%"
            sql += " AND (code LIKE ? OR title LIKE ? OR owner_name LIKE ? OR summary LIKE ? OR source_ref LIKE ?)"
            params.extend([like, like, like, like, like])
        sql += " ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, updated_at DESC, id DESC"
        with db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            notes_by_item: dict[int, list[ItemNote]] = {}
            if rows:
                ids = [r["id"] for r in rows]
                placeholders = ",".join("?" for _ in ids)
                note_rows = conn.execute(
                    f"SELECT * FROM item_notes WHERE item_id IN ({placeholders}) ORDER BY id DESC",
                    ids,
                ).fetchall()
                for nr in note_rows:
                    notes_by_item.setdefault(nr["item_id"], []).append(ItemNote(**dict(nr)))
        return [_row_to_item(r, notes_by_item.get(r["id"], [])) for r in rows]

    @app.post("/api/items", response_model=WorkspaceItem, status_code=201)
    def create_item(body: CreateItemRequest, user: UserProfile = Depends(require_user)) -> WorkspaceItem:
        now = utc_now_iso()
        with db.connect() as conn:
            next_seq = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM workspace_items").fetchone()[0]
            code = f"ORD-2026-{next_seq:03d}"
            cur = conn.execute(
                """
                INSERT INTO workspace_items (
                    code, title, category, owner_name, status, priority,
                    metric_label, metric_value, source_ref, summary, tags_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    body.title.strip(),
                    body.category.strip(),
                    body.owner_name.strip(),
                    body.status,
                    body.priority,
                    body.metric_label.strip(),
                    body.metric_value,
                    body.source_ref.strip() or "人工录入",
                    body.summary.strip(),
                    json.dumps([t.strip() for t in body.tags if t.strip()], ensure_ascii=False),
                    now,
                    now,
                ),
            )
            item_id = cur.lastrowid
            conn.execute(
                "INSERT INTO item_notes (item_id, author, content, created_at) VALUES (?, ?, ?, ?)",
                (item_id, user.display_name, "创建业务单据", now),
            )
            db.log_audit_conn(conn, user.username, "create_item", code, body.title.strip())
            row = conn.execute("SELECT * FROM workspace_items WHERE id=?", (item_id,)).fetchone()
            note_rows = conn.execute("SELECT * FROM item_notes WHERE item_id=? ORDER BY id DESC", (item_id,)).fetchall()
        return _row_to_item(row, [ItemNote(**dict(n)) for n in note_rows])

    @app.patch("/api/items/{item_id}", response_model=WorkspaceItem)
    def update_item(item_id: int, body: UpdateItemRequest, user: UserProfile = Depends(require_user)) -> WorkspaceItem:
        updates = body.model_dump(exclude_none=True)
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM workspace_items WHERE id=?", (item_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="单据不存在")
            cols: list[str] = []
            vals: list[Any] = []
            for field in ("title", "category", "owner_name", "status", "priority", "metric_label", "metric_value", "source_ref", "summary"):
                if field in updates:
                    cols.append(f"{field} = ?")
                    vals.append(updates[field].strip() if isinstance(updates[field], str) else updates[field])
            if "tags" in updates:
                cols.append("tags_json = ?")
                vals.append(json.dumps([t.strip() for t in updates["tags"] if t.strip()], ensure_ascii=False))
            if cols:
                cols.append("updated_at = ?")
                vals.append(utc_now_iso())
                vals.append(item_id)
                conn.execute(f"UPDATE workspace_items SET {', '.join(cols)} WHERE id = ?", vals)
                db.log_audit_conn(conn, user.username, "update_item", existing["code"], f"更新字段: {', '.join(updates.keys())}")
            row = conn.execute("SELECT * FROM workspace_items WHERE id=?", (item_id,)).fetchone()
            note_rows = conn.execute("SELECT * FROM item_notes WHERE item_id=? ORDER BY id DESC", (item_id,)).fetchall()
        return _row_to_item(row, [ItemNote(**dict(n)) for n in note_rows])

    @app.delete("/api/items/{item_id}")
    def delete_item(item_id: int, user: UserProfile = Depends(require_user)) -> dict[str, bool]:
        with db.connect() as conn:
            existing = conn.execute("SELECT code, title FROM workspace_items WHERE id=?", (item_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="单据不存在")
            conn.execute("DELETE FROM workspace_items WHERE id=?", (item_id,))
            db.log_audit_conn(conn, user.username, "delete_item", existing["code"], existing["title"])
        return {"ok": True}

    @app.post("/api/items/{item_id}/notes", response_model=ItemNote, status_code=201)
    def add_note(item_id: int, body: CreateNoteRequest, user: UserProfile = Depends(require_user)) -> ItemNote:
        now = utc_now_iso()
        with db.connect() as conn:
            existing = conn.execute("SELECT code FROM workspace_items WHERE id=?", (item_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="单据不存在")
            cur = conn.execute(
                "INSERT INTO item_notes (item_id, author, content, created_at) VALUES (?, ?, ?, ?)",
                (item_id, user.display_name, body.content.strip(), now),
            )
            conn.execute("UPDATE workspace_items SET updated_at=? WHERE id=?", (now, item_id))
            db.log_audit_conn(conn, user.username, "add_note", existing["code"], body.content.strip()[:60])
            row = conn.execute("SELECT * FROM item_notes WHERE id=?", (cur.lastrowid,)).fetchone()
        return ItemNote(**dict(row))

    def _store_document(filename: str, data: bytes, uploaded_by: str) -> DocumentInfo:
        safe_name = safe_filename(filename)
        ensure_size(data)
        ext = Path(safe_name).suffix.lower()
        chunks: list[tuple[str, str]] = []
        if ext in (".xlsx", ".xlsm", ".xls", ".csv"):
            sheets = parse_tabular_bytes(safe_name, data)
            for sheet in sheets:
                summary = f"工作表 {sheet.sheet_name}，共 {len(sheet.rows)} 行，字段：{'、'.join(sheet.headers)}。"
                sample_lines = [
                    " | ".join(f"{h}: {r.get(h, '')}" for h in sheet.headers[:6])
                    for r in sheet.rows[:12]
                ]
                chunks.append((f"{safe_name} / {sheet.sheet_name}", summary + "\n" + "\n".join(sample_lines)))
        elif ext in (".pdf", ".docx", ".txt", ".md"):
            parsed = parse_document_bytes(safe_name, data)
            for item in parsed:
                chunks.append((item.source, item.text))
        else:
            raise HTTPException(status_code=400, detail=f"暂不支持该文件格式：{ext}")

        if not chunks:
            raise HTTPException(status_code=400, detail=f"文件 {safe_name} 未提取到有效文本")

        now = utc_now_iso()
        with db.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO documents (filename, file_type, chunk_count, size_bytes, uploaded_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (safe_name, ext.lstrip(".") or "txt", len(chunks), len(data), uploaded_by, now),
            )
            doc_id = cur.lastrowid
            conn.executemany(
                "INSERT INTO doc_chunks (document_id, source_label, content) VALUES (?, ?, ?)",
                [(doc_id, src, content) for src, content in chunks],
            )
            db.log_audit_conn(conn, uploaded_by, "upload_document", safe_name, f"解析 {len(chunks)} 个溯源片段")
            row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        return DocumentInfo(**dict(row))

    @app.get("/api/documents", response_model=list[DocumentInfo])
    def list_documents(_: UserProfile = Depends(require_user)) -> list[DocumentInfo]:
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
        return [DocumentInfo(**dict(r)) for r in rows]

    @app.post("/api/documents/upload", response_model=list[DocumentInfo])
    async def upload_documents(
        files: list[UploadFile] = File(...),
        user: UserProfile = Depends(require_user),
    ) -> list[DocumentInfo]:
        if not files:
            raise HTTPException(status_code=400, detail="请至少选择一个文件")
        created: list[DocumentInfo] = []
        for uf in files[:15]:
            raw = await uf.read()
            created.append(_store_document(uf.filename or "document.txt", raw, user.username))
        return created

    @app.post("/api/documents/sample", response_model=list[DocumentInfo])
    def load_sample_documents(user: UserProfile = Depends(require_user)) -> list[DocumentInfo]:
        sample_sop = (
            "一、供应商对账差异处置规范\n"
            "当入库单与发票含税单价偏差超过 2% 或金额偏差超过 5000 元时，系统必须冻结付款审批并生成风控复核单，由采购与财务双签确认。\n\n"
            "二、重点客户续约预警响应机制\n"
            "连续 30 天活跃度下降超过 40% 的签约客户自动标记为高风险，客户经理须在 48 小时内完成电话回访并记录跟进纪要。\n\n"
            "三、离线局域网交付安全基线\n"
            "所有本地交付工作台均采用 SQLite WAL 持久化与 PBKDF2-SHA256 密码散列存储，关键操作自动写入审计日志。"
        ).encode("utf-8")
        sample_review = (
            "Q4 交付复盘摘要：12 家试点门店启用临期提醒与分时段补货策略后，食材损耗率由 8.0% 降至 5.1%，月均降本 6.8 万元。\n"
            "同时华中制造产线质检工单明确要求所有缺陷照片本地留存、支持离线推理并导出可盖章 Word/Excel 报告。"
        ).encode("utf-8")
        return [
            _store_document("企业交付与风控制度手册.txt", sample_sop, user.username),
            _store_document("Q4业务试点复盘纪要.txt", sample_review, user.username),
        ]

    @app.delete("/api/documents/{doc_id}")
    def delete_document(doc_id: int, user: UserProfile = Depends(require_user)) -> dict[str, bool]:
        with db.connect() as conn:
            row = conn.execute("SELECT filename FROM documents WHERE id=?", (doc_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="文档不存在")
            conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            db.log_audit_conn(conn, user.username, "delete_document", row["filename"], "移除知识库文档")
        return {"ok": True}

    @app.get("/api/assistant/history", response_model=list[AIRun])
    def assistant_history(_: UserProfile = Depends(require_user)) -> list[AIRun]:
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM ai_runs ORDER BY id DESC LIMIT 20").fetchall()
        result: list[AIRun] = []
        for r in rows:
            result.append(
                AIRun(
                    id=r["id"],
                    question=r["question"],
                    answer=r["answer"],
                    citations=[Citation(**c) for c in json.loads(r["citations_json"] or "[]")],
                    mode=r["mode"],
                    model=r["model"],
                    asked_by=r["asked_by"],
                    created_at=r["created_at"],
                )
            )
        return result

    @app.post("/api/assistant/ask", response_model=AIRun)
    def ask_assistant(body: AskRequest, user: UserProfile = Depends(require_user)) -> AIRun:
        question = body.question.strip()
        terms = _tokenize(question)
        candidates: list[tuple[int, Citation, str]] = []

        with db.connect() as conn:
            item_rows = conn.execute("SELECT * FROM workspace_items ORDER BY updated_at DESC").fetchall()
            chunk_rows = conn.execute("SELECT source_label, content FROM doc_chunks ORDER BY id DESC").fetchall()

        for row in item_rows:
            blob = (
                f"{row['code']} {row['title']} 分类:{row['category']} 负责人:{row['owner_name']} "
                f"状态:{STATUS_LABELS.get(row['status'], row['status'])} {row['metric_label']}:{row['metric_value']} "
                f"摘要:{row['summary']} 来源:{row['source_ref']}"
            )
            score = sum(2 if t in row["title"].lower() else 1 for t in terms if t in blob.lower())
            candidates.append(
                (
                    score,
                    Citation(
                        source=f"业务单据 {row['code']} · {row['source_ref']}",
                        excerpt=_excerpt_around(blob, terms),
                        kind="workspace_item",
                    ),
                    blob,
                )
            )

        for row in chunk_rows:
            blob = row["content"]
            score = sum(2 for t in terms if t in blob.lower())
            candidates.append(
                (
                    score,
                    Citation(
                        source=row["source_label"],
                        excerpt=_excerpt_around(blob, terms),
                        kind="document",
                    ),
                    blob,
                )
            )

        candidates.sort(key=lambda x: x[0], reverse=True)
        matched = [c for c in candidates if c[0] > 0][:5]
        if not matched:
            matched = candidates[:3]
        citations = [c[1] for c in matched]

        mode: str = "offline"
        model_name = "本机确定性检索"
        answer = ""

        if llm.config.configured and matched:
            context_block = "\n\n".join(
                f"[{i}] 来源: {c.source}\n内容: {full}" for i, (_, c, full) in enumerate(matched, 1)
            )
            try:
                reply = llm.chat(
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "你是严谨的企业级 FDE 业务协同助理。必须仅基于给定证据回答问题，"
                                "每条核心结论后用 [1][2] 标明证据编号；若证据不足请明确说明缺失项，严禁编造数字。"
                            ),
                        },
                        {"role": "user", "content": f"用户问题：{question}\n\n可用证据：\n{context_block}"},
                    ],
                    temperature=0.1,
                    max_tokens=900,
                )
                answer = str(reply.get("content") or "").strip()
                mode = "online"
                model_name = llm.config.model
            except Exception as exc:
                answer = f"在线模型调用失败（{exc}），已自动切换本机溯源汇总：\n\n"

        if mode == "offline" or not answer.strip():
            if not matched:
                answer = "当前工作台尚未检索到相关业务单据或文档片段。请先在左侧导入企业制度/业务文档或新建台账记录。"
            else:
                lines = [f"基于当前工作台检索到的 {len(matched)} 条高相关证据，为您汇总如下（离线确定性模式）："]
                for idx, (_, cit, _) in enumerate(matched, 1):
                    lines.append(f"{idx}. 【{cit.source}】{cit.excerpt}")
                lines.append("\n如需语义归纳与多文档深度综合，可在「品牌与运行」中配置在线大模型接口。")
                answer = answer + "\n".join(lines)

        now = utc_now_iso()
        with db.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO ai_runs (question, answer, citations_json, mode, model, asked_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    question,
                    answer,
                    json.dumps([c.model_dump() for c in citations], ensure_ascii=False),
                    mode,
                    model_name,
                    user.username,
                    now,
                ),
            )
            run_id = cur.lastrowid
            db.log_audit_conn(conn, user.username, "ai_ask", f"run#{run_id}", question[:60])
        return AIRun(
            id=run_id,
            question=question,
            answer=answer,
            citations=citations,
            mode=mode,  # type: ignore[arg-type]
            model=model_name,
            asked_by=user.username,
            created_at=now,
        )

    @app.get("/api/export/{fmt}")
    def export_report(fmt: str, user: UserProfile = Depends(require_user)) -> Response:
        brand = db.get_brand()
        with db.connect() as conn:
            items = conn.execute("SELECT * FROM workspace_items ORDER BY id ASC").fetchall()
            runs = conn.execute("SELECT * FROM ai_runs ORDER BY id DESC LIMIT 5").fetchall()

        headers = ["编号", "事项标题", "分类", "负责人", "状态", "优先级", "核心指标", "指标数值", "数据来源", "摘要"]
        rows = [
            [
                r["code"],
                r["title"],
                r["category"],
                r["owner_name"],
                STATUS_LABELS.get(r["status"], r["status"]),
                r["priority"],
                r["metric_label"],
                r["metric_value"],
                r["source_ref"],
                r["summary"],
            ]
            for r in items
        ]
        title = f"{brand['org_name']} · {brand['product_title']} 交付台账报告"
        summary_lines = [
            f"共汇集 {len(items)} 条持久化业务单据，导出人：{user.display_name}（{user.username}）。",
            f"累计指标合计：{sum(float(r['metric_value']) for r in items):.2f}。",
        ]
        if runs:
            summary_lines.append(f"最近 AI 溯源结论（{runs[0]['question']}）：{runs[0]['answer'][:180]}")
        summary_line = " ".join(summary_lines)
        sections = [("业务单据明细", headers, rows)]
        note = f"生成时间：{utc_now_iso()} · 来源：本地 SQLite 持久化台账（所有条目保留原始证据引用）"
        fmt_lower = fmt.lower()
        db.log_audit(user.username, "export_report", fmt_lower, f"导出 {len(items)} 条单据")
        if fmt_lower == "csv":
            return Response(
                content=exporters.export_csv_bytes(headers, rows),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="fde_workbench_report.csv"'},
            )
        if fmt_lower == "xlsx":
            return Response(
                content=exporters.export_xlsx_bytes([("业务台账", headers, rows)]),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": 'attachment; filename="fde_workbench_report.xlsx"'},
            )
        if fmt_lower == "docx":
            return Response(
                content=exporters.export_docx_bytes(title, summary_line, sections, note=note),
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": 'attachment; filename="fde_workbench_report.docx"'},
            )
        if fmt_lower == "pptx":
            highlights = [
                f"{r['code']} {r['title']}（{r['owner_name']} · {STATUS_LABELS.get(r['status'], r['status'])}）"
                for r in items[:8]
            ]
            return Response(
                content=exporters.export_pptx_bytes(title, summary_lines, highlights),
                media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                headers={"Content-Disposition": 'attachment; filename="fde_workbench_report.pptx"'},
            )
        if fmt_lower == "html":
            return HTMLResponse(
                content=exporters.render_html_report(title, summary_line, sections, note=note),
                headers={"Content-Disposition": 'attachment; filename="fde_workbench_report.html"'},
            )
        raise HTTPException(status_code=400, detail=f"不支持的导出格式：{fmt}")

    @app.get("/api/operations/llm", response_model=LLMStatusResponse)
    def llm_status(_: UserProfile = Depends(require_user)) -> LLMStatusResponse:
        return LLMStatusResponse(**llm.config.public_dict(), usage=llm.usage.snapshot())

    @app.put("/api/operations/llm", response_model=LLMStatusResponse)
    def update_llm(body: LLMUpdateRequest, user: UserProfile = Depends(require_admin)) -> LLMStatusResponse:
        llm.update_config(
            base_url=body.base_url,
            api_key=body.api_key if body.api_key else None,
            model=body.model,
            max_calls=body.max_calls,
            max_tokens=body.max_tokens,
        )
        if body.api_key == "":
            llm.config.api_key = ""
        db.log_audit(user.username, "update_llm", llm.config.model, f"configured={llm.config.configured}")
        return LLMStatusResponse(**llm.config.public_dict(), usage=llm.usage.snapshot())

    @app.get("/api/operations/audit", response_model=list[AuditEntry])
    def list_audit(_: UserProfile = Depends(require_admin)) -> list[AuditEntry]:
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50").fetchall()
        return [AuditEntry(**dict(r)) for r in rows]

    @app.get("/api/accounts", response_model=list[UserProfile])
    def list_accounts(_: UserProfile = Depends(require_admin)) -> list[UserProfile]:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT id, username, display_name, role, department, is_active, last_login_at FROM users ORDER BY id ASC"
            ).fetchall()
        return [UserProfile(**{**dict(r), "is_active": bool(r["is_active"])}) for r in rows]

    @app.post("/api/accounts", response_model=UserProfile, status_code=201)
    def create_account(body: CreateUserRequest, admin: UserProfile = Depends(require_admin)) -> UserProfile:
        now = utc_now_iso()
        with db.connect() as conn:
            exists = conn.execute("SELECT 1 FROM users WHERE username=?", (body.username,)).fetchone()
            if exists:
                raise HTTPException(status_code=409, detail="该账号名已存在")
            cur = conn.execute(
                """
                INSERT INTO users (username, display_name, role, department, password_hash, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (body.username, body.display_name.strip(), body.role, body.department.strip(), hash_password(body.password), now),
            )
            db.log_audit_conn(conn, admin.username, "create_user", body.username, f"角色={body.role}")
            row = conn.execute(
                "SELECT id, username, display_name, role, department, is_active, last_login_at FROM users WHERE id=?",
                (cur.lastrowid,),
            ).fetchone()
        return UserProfile(**{**dict(row), "is_active": bool(row["is_active"])})

    @app.patch("/api/accounts/{user_id}", response_model=UserProfile)
    def update_account(user_id: int, body: UpdateUserRequest, admin: UserProfile = Depends(require_admin)) -> UserProfile:
        updates = body.model_dump(exclude_none=True)
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="账号不存在")
            if existing["id"] == admin.id and updates.get("is_active") is False:
                raise HTTPException(status_code=400, detail="不能停用当前登录的管理员账号")
            cols: list[str] = []
            vals: list[Any] = []
            for key in ("display_name", "role", "department"):
                if key in updates:
                    cols.append(f"{key} = ?")
                    vals.append(updates[key].strip() if isinstance(updates[key], str) else updates[key])
            if "is_active" in updates:
                cols.append("is_active = ?")
                vals.append(1 if updates["is_active"] else 0)
            if cols:
                vals.append(user_id)
                conn.execute(f"UPDATE users SET {', '.join(cols)} WHERE id=?", vals)
                db.log_audit_conn(conn, admin.username, "update_user", existing["username"], str(updates))
            row = conn.execute(
                "SELECT id, username, display_name, role, department, is_active, last_login_at FROM users WHERE id=?",
                (user_id,),
            ).fetchone()
        return UserProfile(**{**dict(row), "is_active": bool(row["is_active"])})

    # Production single-port SPA serving (FastAPI serves Vite frontend/dist)
    assets_dir = resolved_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index_html = resolved_dist / "index.html"
        if not index_html.is_file():
            return HTMLResponse(
                "<h1>FDE Workbench Frontend Not Built</h1>"
                "<p>Run <code>npm --prefix frontend install && npm --prefix frontend run build</code>.</p>",
                status_code=503,
            )
        target = (resolved_dist / full_path).resolve()
        if full_path and target.is_file() and str(target).startswith(str(resolved_dist.resolve())):
            return FileResponse(target)
        return FileResponse(index_html)

    return app


app = create_app(tuntun_demo=os.environ.get("TUNTUN_LOCAL_DEMO") == "1")
