"""Pydantic v2 OpenAPI schemas (Single Source of Truth for frontend openapi-typescript)."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

ItemStatus = Literal["open", "in_progress", "review", "done"]
ItemPriority = Literal["high", "medium", "low"]
UserRole = Literal["owner", "admin", "member"]


class BrandConfig(BaseModel):
    org_name: str = Field(..., min_length=1, max_length=60)
    product_title: str = Field(..., min_length=1, max_length=60)
    product_subtitle: str = Field(..., min_length=1, max_length=80)
    tagline: str = Field(..., max_length=160)
    description: str = Field(..., max_length=400)
    brand_color: str = Field(..., pattern=r"^#[0-9a-fA-F]{6}$")
    brand_hover: str = Field(..., pattern=r"^#[0-9a-fA-F]{6}$")
    brand_soft: str = Field(..., pattern=r"^#[0-9a-fA-F]{6}$")
    brand_line: str = Field(..., pattern=r"^#[0-9a-fA-F]{6}$")
    monogram: str = Field(..., min_length=1, max_length=4)
    demo_mode: bool = True


class BrandUpdateRequest(BaseModel):
    org_name: str | None = Field(default=None, min_length=1, max_length=60)
    product_title: str | None = Field(default=None, min_length=1, max_length=60)
    product_subtitle: str | None = Field(default=None, min_length=1, max_length=80)
    tagline: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=400)
    brand_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    brand_hover: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    brand_soft: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    brand_line: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    monogram: str | None = Field(default=None, min_length=1, max_length=4)
    demo_mode: bool | None = None


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    id: int
    username: str
    display_name: str
    role: UserRole
    department: str
    is_active: bool = True
    last_login_at: str | None = None


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    display_name: str = Field(..., min_length=1, max_length=40)
    role: UserRole = "member"
    department: str = Field(default="业务部", max_length=40)
    password: str = Field(..., min_length=6, max_length=128)


class UpdateUserRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=40)
    role: UserRole | None = None
    department: str | None = Field(default=None, max_length=40)
    is_active: bool | None = None


class ItemNote(BaseModel):
    id: int
    item_id: int
    author: str
    content: str
    created_at: str


class WorkspaceItem(BaseModel):
    id: int
    code: str
    title: str
    category: str
    owner_name: str
    status: ItemStatus
    priority: ItemPriority
    metric_label: str
    metric_value: float
    source_ref: str
    summary: str
    tags: list[str]
    created_at: str
    updated_at: str
    notes: list[ItemNote] = Field(default_factory=list)


class CreateItemRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="交付项目", min_length=1, max_length=40)
    owner_name: str = Field(default="系统管理员", min_length=1, max_length=40)
    status: ItemStatus = "open"
    priority: ItemPriority = "medium"
    metric_label: str = Field(default="预计金额(万元)", max_length=40)
    metric_value: float = 0.0
    source_ref: str = Field(default="人工录入", max_length=120)
    summary: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list)


class UpdateItemRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=40)
    owner_name: str | None = Field(default=None, min_length=1, max_length=40)
    status: ItemStatus | None = None
    priority: ItemPriority | None = None
    metric_label: str | None = Field(default=None, max_length=40)
    metric_value: float | None = None
    source_ref: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = None


class CreateNoteRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class DocumentInfo(BaseModel):
    id: int
    filename: str
    file_type: str
    chunk_count: int
    size_bytes: int
    uploaded_by: str
    created_at: str


class Citation(BaseModel):
    source: str
    excerpt: str
    kind: Literal["workspace_item", "document"]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class AIRun(BaseModel):
    id: int
    question: str
    answer: str
    citations: list[Citation]
    mode: Literal["online", "offline"]
    model: str
    asked_by: str
    created_at: str


class AuditEntry(BaseModel):
    id: int
    actor: str
    action: str
    target: str
    detail: str
    created_at: str


class StatusCount(BaseModel):
    status: ItemStatus
    label: str
    count: int


class DashboardResponse(BaseModel):
    total_items: int
    high_priority_open: int
    completed_items: int
    total_metric_value: float
    document_count: int
    chunk_count: int
    ai_run_count: int
    status_breakdown: list[StatusCount]
    priority_items: list[WorkspaceItem]
    recent_audit: list[AuditEntry]


class LLMStatusResponse(BaseModel):
    base_url: str
    model: str
    api_key_masked: str
    configured: bool
    max_calls: int
    max_tokens: int
    usage: dict[str, int]


class LLMUpdateRequest(BaseModel):
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    max_calls: int | None = Field(default=None, ge=1, le=5000)
    max_tokens: int | None = Field(default=None, ge=1000, le=50_000_000)
