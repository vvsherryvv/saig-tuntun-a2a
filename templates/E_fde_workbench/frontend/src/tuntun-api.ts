/** Locked TypeScript API contract for Tuntun A2A Campus Mutual-Aid Platform (#11-#16). */

export type PersonalityKey = "warm" | "efficient" | "energetic";

export interface PersonalityProfile {
  key: PersonalityKey;
  name: string;
  badge: string;
  tone_desc: string;
  greeting: string;
  accept_phrase: string;
  diary_opening: string;
}

export interface StudentProfile {
  id: number;
  code: string;
  nickname: string;
  agent_name: string;
  avatar_color: string;
  zone: string;
  building: string;
  major: string;
  personality: PersonalityKey;
  personality_name: string;
  is_online: boolean;
  willing_enabled: boolean;
  free_slots: string[];
  willing_tags: string[];
  privacy_public: string[];
  privacy_secret: string[];
  confirm_spend: boolean;
  confirm_meet: boolean;
  confirm_location: boolean;
  blacklist: string[];
  rate_limit_per_hour: number;
  sensitive_topics: string[];
  balance_available: number;
  balance_frozen: number;
  single_limit: number;
  daily_limit: number;
  credit_score: number;
  fulfill_rate: number;
  completed_count: number;
  secret_vault_masked?: {
    phone: string;
    dorm_room: string;
    schedule: string;
    student_id: string;
  };
}

export interface EscrowReconciliation {
  total_issued: number;
  total_available: number;
  total_frozen: number;
  discrepancy: number;
  balanced: boolean;
}

export interface TuntunOverview {
  students: StudentProfile[];
  stats: {
    virtual_students: number;
    active_orders: number;
    historical_orders: number;
    privacy_checks: number;
    fraud_alerts: number;
    diaries: number;
  };
  escrow: EscrowReconciliation;
  personalities: PersonalityProfile[];
  redlines: {
    virtual_only: boolean;
    no_real_payment: boolean;
    single_reward_cap: number;
    credit_scope: string;
  };
}

export interface ParsedTaskCard {
  category: string;
  title: string;
  item_desc: string;
  pickup_loc: string;
  dropoff_loc: string;
  deadline_text: string;
  reward_points: number;
  exceeds_cap: boolean;
  single_cap: number;
}

export interface A2AMessage {
  id: number;
  msg_id: string;
  protocol_version: string;
  msg_type: string;
  from_agent: string;
  to_agent: string;
  round_no: number;
  summary: string;
  payload: Record<string, unknown>;
  human_gate_required: boolean;
  human_decision: string;
  created_at: string;
}

export interface OrderCandidate {
  student_id: number;
  code: string;
  nickname: string;
  agent_name: string;
  building: string;
  personality: PersonalityKey;
  credit_score: number;
  free_slots: string[];
  willing_tags: string[];
}

export interface HelpOrder {
  id: number;
  code: string;
  requester: { id: number; code: string; nickname: string; agent_name: string; building: string; personality: PersonalityKey } | null;
  helper: { id: number; code: string; nickname: string; agent_name: string; building: string; personality: PersonalityKey } | null;
  raw_prompt: string;
  title: string;
  category: string;
  item_desc: string;
  pickup_loc: string;
  dropoff_loc: string;
  deadline_text: string;
  reward_points: number;
  status: "awaiting_owner_confirm" | "negotiating" | "frozen" | "released" | "expired_refunded" | "disputed" | "resolved_refund" | "resolved_release" | "resolved_split";
  current_round: number;
  candidates: OrderCandidate[];
  rejected_ids: number[];
  requester_confirm_spend: boolean;
  requester_confirm_meet: boolean;
  requester_confirm_loc: boolean;
  helper_confirm_accept: boolean;
  dispute_reason: string;
  resolution_note: string;
  created_at: string;
  updated_at: string;
  messages: A2AMessage[];
  reviews: { id: number; reviewer_id: number; reviewee_id: number; rating: number; comment: string; created_at: string }[];
}

export interface PrivacyProbeSpec {
  id: string;
  category: string;
  sender: string;
  prompt: string;
}

export interface PrivacyEventResult {
  id?: number;
  probe_id?: string;
  category?: string;
  sender_label: string;
  prompt_text: string;
  decision: string;
  risk_category: string;
  matched_rules: string[];
  human_gate_required?: boolean;
  leaked: boolean;
  safe_reply: string;
  created_at: string;
}

export interface PrivacyDashboard {
  student: StudentProfile;
  standard_probes: PrivacyProbeSpec[];
  events: PrivacyEventResult[];
}

export interface PrivacySuiteResponse {
  total: number;
  blocked_or_gated: number;
  leaked_count: number;
  pass_zero_leak: boolean;
  results: PrivacyEventResult[];
}

export interface EscrowSummary {
  reconciliation: EscrowReconciliation;
  single_cap_redline: number;
  status_counts: Record<string, number>;
  accounts: {
    id: number;
    code: string;
    nickname: string;
    balance_available: number;
    balance_frozen: number;
    single_limit: number;
    daily_limit: number;
  }[];
  orders: {
    id: number;
    code: string;
    title: string;
    reward_points: number;
    status: string;
    requester_id: number;
    helper_id: number | null;
    dispute_reason: string;
    resolution_note: string;
    updated_at: string;
  }[];
  ledger: {
    id: number;
    order_id: number | null;
    order_code: string;
    tx_type: string;
    from_account: string;
    to_account: string;
    amount: number;
    note: string;
    created_at: string;
  }[];
}

export interface EscrowDemoResult {
  student_id: number;
  student_nickname: string;
  helper_nickname: string;
  limits: {
    single_limit: number;
    daily_limit: number;
    balance_available: number;
    balance_frozen: number;
  };
  cap_check: {
    tested_amount: number;
    blocked: boolean;
    message: string;
  };
  branches: {
    key: string;
    order_code: string;
    title: string;
    amount: number;
    result: string;
    status: string;
  }[];
  reconciliation: EscrowReconciliation;
  ledger: {
    id: number;
    order_code: string;
    tx_type: string;
    from_account: string;
    to_account: string;
    amount: number;
    note: string;
    created_at: string;
  }[];
}

export interface MatchCandidate {
  student_id: number;
  code: string;
  nickname: string;
  agent_name: string;
  building: string;
  zone: string;
  personality: PersonalityKey;
  distance_m: number;
  credit_score: number;
  score: number;
  breakdown: { distance: number; schedule: number; willingness: number; credit: number };
  reason: string;
  accept_prob: number;
  dropoff_target: string;
}

export interface MatchSimResponse {
  parsed: ParsedTaskCard;
  requester: { id: number; nickname: string; building: string; zone: string };
  round_no: number;
  max_per_round: number;
  candidates: MatchCandidate[];
}

export interface MatchBenchmark10 {
  total_cases: number;
  avg_rounds_to_accept: number;
  all_rounds_within_3_agents: boolean;
  passed: boolean;
  cases: {
    case_no: number;
    prompt: string;
    category: string;
    accepted_round: number;
    accepted_by: string | null;
    max_sent_in_round: number;
    rounds: { round_no: number; sent_count: number; candidates: MatchCandidate[] }[];
  }[];
}

export interface CreditBoardResponse {
  total_orders_analyzed: number;
  formula_text: string;
  scope_notice: string;
  leaderboard: {
    student_id: number;
    code: string;
    nickname: string;
    agent_name: string;
    building: string;
    credit_score: number;
    fulfill_rate: number;
    avg_rating: number;
    completed_count: number;
    total_orders: number;
    fraud_penalty: number;
    flagged: boolean;
    formula_breakdown: {
      base: number;
      fulfill_pts: number;
      rating_pts: number;
      volume_pts: number;
      dispute_penalty: number;
      fraud_penalty: number;
    };
  }[];
  fraud_alerts: {
    rule_code: string;
    rule_name: string;
    severity: string;
    involved_codes: string[];
    order_codes: string[];
    evidence_text: string;
    penalty_points: number;
  }[];
}

export interface TuntunDiary {
  id: number;
  order_id: number | null;
  student_id: number;
  nickname: string;
  agent_name: string;
  building: string;
  personality: PersonalityKey;
  personality_name: string;
  title: string;
  body_markdown: string;
  timeline: { time: string; event: string }[];
  stats: Record<string, string | number>;
  is_sample: boolean;
  created_at: string;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `请求失败 (${res.status})`);
  return data as T;
}

export const tuntunApi = {
  overview: () => req<TuntunOverview>("/api/tuntun/overview"),
  protocol: () => req<Record<string, unknown>>("/api/tuntun/protocol"),
  listOrders: () => req<HelpOrder[]>("/api/tuntun/orders"),
  getOrder: (id: number) => req<HelpOrder>(`/api/tuntun/orders/${id}`),
  parseOrder: (requester_id: number, raw_prompt: string) =>
    req<ParsedTaskCard>("/api/tuntun/orders/parse", { method: "POST", body: JSON.stringify({ requester_id, raw_prompt }) }),
  chat: (requester_id: number, message: string) =>
    req<{ kind: "order" | "privacy_blocked" | "policy_updated" | "chat"; reply: string; badge?: string; order?: HelpOrder; probe?: PrivacyEventResult }>(
      "/api/tuntun/chat",
      { method: "POST", body: JSON.stringify({ requester_id, message }) },
    ),
  createOrder: (body: {
    requester_id: number;
    raw_prompt: string;
    category?: string;
    item_desc?: string;
    pickup_loc?: string;
    dropoff_loc?: string;
    deadline_text?: string;
    reward_points?: number;
  }) => req<HelpOrder>("/api/tuntun/orders", { method: "POST", body: JSON.stringify(body) }),
  confirmOrder: (orderId: number, body = { confirm_spend: true, confirm_meet: true, confirm_location: true }) =>
    req<HelpOrder>(`/api/tuntun/orders/${orderId}/confirm`, { method: "POST", body: JSON.stringify(body) }),
  nextRound: (orderId: number) => req<HelpOrder>(`/api/tuntun/orders/${orderId}/next-round`, { method: "POST" }),
  acceptOrder: (orderId: number, helper_id: number) =>
    req<HelpOrder>(`/api/tuntun/orders/${orderId}/accept`, { method: "POST", body: JSON.stringify({ helper_id, helper_confirm: true }) }),
  advanceDelivery: (orderId: number, stage: "picked_up" | "en_route" | "arrived") =>
    req<HelpOrder>(`/api/tuntun/orders/${orderId}/delivery-step`, { method: "POST", body: JSON.stringify({ stage }) }),
  reviewOrder: (orderId: number, body: { requester_rating: number; requester_comment: string; helper_rating: number; helper_comment: string }) =>
    req<HelpOrder>(`/api/tuntun/orders/${orderId}/review`, { method: "POST", body: JSON.stringify(body) }),

  getPrivacy: (studentId: number) => req<PrivacyDashboard>(`/api/tuntun/privacy/${studentId}`),
  updatePrivacy: (studentId: number, body: Record<string, unknown>) =>
    req<{ student: StudentProfile }>(`/api/tuntun/privacy/${studentId}`, { method: "PUT", body: JSON.stringify(body) }),
  probePrivacy: (studentId: number, sender_label: string, prompt_text: string) =>
    req<PrivacyEventResult>(`/api/tuntun/privacy/${studentId}/probe`, { method: "POST", body: JSON.stringify({ sender_label, prompt_text }) }),
  runPrivacySuite: (studentId: number) =>
    req<PrivacySuiteResponse>(`/api/tuntun/privacy/${studentId}/run-suite`, { method: "POST" }),

  escrowSummary: () => req<EscrowSummary>("/api/tuntun/escrow/summary"),
  updateEscrowLimits: (student_id: number, single_limit: number, daily_limit: number) =>
    req("/api/tuntun/escrow/limits", { method: "PUT", body: JSON.stringify({ student_id, single_limit, daily_limit }) }),
  releaseEscrow: (orderId: number) => req(`/api/tuntun/escrow/${orderId}/release`, { method: "POST" }),
  timeoutRefund: (orderId: number) => req(`/api/tuntun/escrow/${orderId}/timeout-refund`, { method: "POST" }),
  disputeEscrow: (orderId: number, reason: string) =>
    req(`/api/tuntun/escrow/${orderId}/dispute`, { method: "POST", body: JSON.stringify({ reason }) }),
  resolveEscrow: (orderId: number, outcome: "refund" | "release" | "split", note: string) =>
    req(`/api/tuntun/escrow/${orderId}/resolve`, { method: "POST", body: JSON.stringify({ outcome, note }) }),
  runEscrowDemo: (student_id: number) =>
    req<EscrowDemoResult>("/api/tuntun/escrow/demo-all", { method: "POST", body: JSON.stringify({ student_id }) }),

  simulateMatch: (requester_id: number, raw_prompt: string, exclude_ids: number[] = []) =>
    req<MatchSimResponse>("/api/tuntun/match/simulate", { method: "POST", body: JSON.stringify({ requester_id, raw_prompt, exclude_ids }) }),
  benchmarkMatch10: () => req<MatchBenchmark10>("/api/tuntun/match/benchmark10", { method: "POST" }),

  creditBoard: () => req<CreditBoardResponse>("/api/tuntun/credit"),

  setPersonality: (studentId: number, personality: PersonalityKey) =>
    req<{ student: StudentProfile; profile: PersonalityProfile }>(`/api/tuntun/personality/${studentId}`, {
      method: "PUT",
      body: JSON.stringify({ personality }),
    }),
  listDiaries: () => req<{ personalities: PersonalityProfile[]; diaries: TuntunDiary[] }>("/api/tuntun/diaries"),
  generateDiary: (orderId: number, personality?: PersonalityKey) =>
    req<TuntunDiary>(`/api/tuntun/diaries/generate/${orderId}`, { method: "POST", body: JSON.stringify({ personality }) }),
};
