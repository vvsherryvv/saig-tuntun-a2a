export type ItemStatus = "open" | "in_progress" | "review" | "done";
export type ItemPriority = "high" | "medium" | "low";
export type UserRole = "owner" | "admin" | "member";

export interface BrandConfig {
  org_name: string;
  product_title: string;
  product_subtitle: string;
  tagline: string;
  description: string;
  brand_color: string;
  brand_hover: string;
  brand_soft: string;
  brand_line: string;
  monogram: string;
  demo_mode: boolean;
}

export interface UserProfile {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
  department: string;
  is_active: boolean;
  last_login_at: string | null;
}

export interface ItemNote {
  id: number;
  item_id: number;
  author: string;
  content: string;
  created_at: string;
}

export interface WorkspaceItem {
  id: number;
  code: string;
  title: string;
  category: string;
  owner_name: string;
  status: ItemStatus;
  priority: ItemPriority;
  metric_label: string;
  metric_value: number;
  source_ref: string;
  summary: string;
  tags: string[];
  created_at: string;
  updated_at: string;
  notes: ItemNote[];
}

export interface DocumentInfo {
  id: number;
  filename: string;
  file_type: string;
  chunk_count: number;
  size_bytes: number;
  uploaded_by: string;
  created_at: string;
}

export interface Citation {
  source: string;
  excerpt: string;
  kind: "workspace_item" | "document";
}

export interface AIRun {
  id: number;
  question: string;
  answer: string;
  citations: Citation[];
  mode: "online" | "offline";
  model: string;
  asked_by: string;
  created_at: string;
}

export interface AuditEntry {
  id: number;
  actor: string;
  action: string;
  target: string;
  detail: string;
  created_at: string;
}

export interface DashboardResponse {
  total_items: number;
  high_priority_open: number;
  completed_items: number;
  total_metric_value: number;
  document_count: number;
  chunk_count: number;
  ai_run_count: number;
  status_breakdown: { status: ItemStatus; label: string; count: number }[];
  priority_items: WorkspaceItem[];
  recent_audit: AuditEntry[];
}

export interface LLMStatusResponse {
  base_url: string;
  model: string;
  api_key_masked: string;
  configured: boolean;
  max_calls: number;
  max_tokens: number;
  usage: Record<string, number>;
}

export const STATUS_META: Record<ItemStatus, { label: string; tone: "neutral" | "brand" | "warn" | "ok" }> = {
  open: { label: "待启动", tone: "neutral" },
  in_progress: { label: "推进中", tone: "brand" },
  review: { label: "待复核", tone: "warn" },
  done: { label: "已闭环", tone: "ok" },
};

export const PRIORITY_META: Record<ItemPriority, { label: string; tone: "danger" | "warn" | "neutral" }> = {
  high: { label: "高优先", tone: "danger" },
  medium: { label: "中优先", tone: "warn" },
  low: { label: "低优先", tone: "neutral" },
};

export const ROLE_LABELS: Record<UserRole, string> = {
  owner: "系统所有者",
  admin: "管理员",
  member: "业务专员",
};

export const AUTH_EXPIRED_EVENT = "fde:auth-expired";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const headers: Record<string, string> = isFormData ? {} : { "Content-Type": "application/json" };
  const res = await fetch(path, {
    credentials: "include",
    ...init,
    headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
  });
  if (res.status === 401 && !path.includes("/auth/login") && !path.includes("/auth/me")) {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
  }
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : `请求失败 (${res.status})`);
  }
  return data as T;
}

export const api = {
  getBrand: () => request<BrandConfig>("/api/brand"),
  updateBrand: (body: Partial<BrandConfig>) =>
    request<BrandConfig>("/api/brand", { method: "PUT", body: JSON.stringify(body) }),
  me: () => request<UserProfile>("/api/auth/me"),
  session: async () => (await request<{ user: UserProfile | null }>("/api/auth/session")).user,
  login: (username: string, password: string) =>
    request<UserProfile>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  dashboard: () => request<DashboardResponse>("/api/dashboard"),
  listItems: (params?: { q?: string; status?: string; category?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set("q", params.q);
    if (params?.status) sp.set("status", params.status);
    if (params?.category) sp.set("category", params.category);
    const qs = sp.toString();
    return request<WorkspaceItem[]>(`/api/items${qs ? `?${qs}` : ""}`);
  },
  createItem: (body: {
    title: string;
    category: string;
    owner_name: string;
    status: ItemStatus;
    priority: ItemPriority;
    metric_label: string;
    metric_value: number;
    source_ref: string;
    summary: string;
    tags: string[];
  }) => request<WorkspaceItem>("/api/items", { method: "POST", body: JSON.stringify(body) }),
  updateItem: (id: number, body: Partial<WorkspaceItem>) =>
    request<WorkspaceItem>(`/api/items/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteItem: (id: number) => request<{ ok: boolean }>(`/api/items/${id}`, { method: "DELETE" }),
  addNote: (id: number, content: string) =>
    request<ItemNote>(`/api/items/${id}/notes`, { method: "POST", body: JSON.stringify({ content }) }),
  listDocuments: () => request<DocumentInfo[]>("/api/documents"),
  uploadDocuments: (files: FileList | File[]) => {
    const form = new FormData();
    Array.from(files).forEach((f) => form.append("files", f));
    return request<DocumentInfo[]>("/api/documents/upload", { method: "POST", body: form });
  },
  loadSampleDocuments: () => request<DocumentInfo[]>("/api/documents/sample", { method: "POST" }),
  deleteDocument: (id: number) => request<{ ok: boolean }>(`/api/documents/${id}`, { method: "DELETE" }),
  assistantHistory: () => request<AIRun[]>("/api/assistant/history"),
  askAssistant: (question: string) =>
    request<AIRun>("/api/assistant/ask", { method: "POST", body: JSON.stringify({ question }) }),
  llmStatus: () => request<LLMStatusResponse>("/api/operations/llm"),
  updateLlm: (body: { base_url?: string; model?: string; api_key?: string | null; max_calls?: number; max_tokens?: number }) =>
    request<LLMStatusResponse>("/api/operations/llm", { method: "PUT", body: JSON.stringify(body) }),
  listAudit: () => request<AuditEntry[]>("/api/operations/audit"),
  listAccounts: () => request<UserProfile[]>("/api/accounts"),
  createAccount: (body: { username: string; display_name: string; role: UserRole; department: string; password: string }) =>
    request<UserProfile>("/api/accounts", { method: "POST", body: JSON.stringify(body) }),
  updateAccount: (id: number, body: { display_name?: string; role?: UserRole; department?: string; is_active?: boolean }) =>
    request<UserProfile>(`/api/accounts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
};

export function applyBrandTheme(brand: BrandConfig) {
  const root = document.documentElement;
  root.style.setProperty("--brand", brand.brand_color);
  root.style.setProperty("--brand-hover", brand.brand_hover);
  root.style.setProperty("--brand-soft", brand.brand_soft);
  root.style.setProperty("--brand-line", brand.brand_line);
  document.title = `${brand.org_name} · ${brand.product_title}`;
}

export function formatShortTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
