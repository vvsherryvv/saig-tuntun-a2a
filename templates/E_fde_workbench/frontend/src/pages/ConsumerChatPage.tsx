import { InvitationTimer } from "../components/InvitationTimer";
import PersonalCard from "../components/PersonalCard";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award,
  BellRing,
  BookHeart,
  CheckCircle2,
  Compass,
  Download,
  Lock,
  MapPin,
  Navigation,
  Send,
  ShieldCheck,
  Sparkles,
  SlidersHorizontal,
  Star,
} from "lucide-react";
import { Badge, Button, cn, ErrorBanner } from "../components/ui";
import {
  refreshStudent, tuntunApi as api,
  type ChatContext,
  type AgentTraceItem,
  type HelpOrder,
  type PersonalityKey,
  type StudentProfile,
  type TuntunDiary,
} from "../tuntun-api";

type Props = {
  visitor: boolean;
  visible: boolean;
  onToggle: () => void;
  activeStudentId: number;
  students: StudentProfile[];
  onGoDiary: () => void;
};

type DeliveryStage = "accepted" | "picked_up" | "en_route" | "arrived" | "completed";

interface ChatItem {
  id: string;
  side: "user" | "tuntun" | "neighbor" | "notice";
  sender: string;
  badge?: string;
  text: string;
  subtext?: string;
  kind?: "normal" | "approval" | "neighbors" | "arrived" | "review" | "diary" | "personality_picker";
  orderId?: number;
  diary?: TuntunDiary;
  agentTrace?: AgentTraceItem[];
  animate?: boolean;
  time: string;
}

const WISH_CHIPS = [
  { emoji: "🥡", label: "驿站取外卖送到我楼下", prompt: "帮我拿外卖到我的宿舍" },
  {
    emoji: "🍜",
    label: "东园带热干面 · 6分",
    prompt: "帮我从东园食堂一楼带一份热干面加卤蛋到枫园2栋北门，12:30前，给6积分",
  },
];

const STAGE_ORDER: DeliveryStage[] = ["accepted", "picked_up", "en_route", "arrived", "completed"];
const STAGE_INFO: Record<
  DeliveryStage,
  { label: string; x: number; y: number; remaining_m: number; eta_min: number; pct: number }
> = {
  accepted: { label: "已出发去取货", x: 14, y: 66, remaining_m: 520, eta_min: 12, pct: 16 },
  picked_up: { label: "已在取件点拿好", x: 32, y: 54, remaining_m: 360, eta_min: 8, pct: 44 },
  en_route: { label: "正在校园路上飞奔", x: 58, y: 42, remaining_m: 140, eta_min: 3, pct: 76 },
  arrived: { label: "已送到楼下啦！", x: 84, y: 34, remaining_m: 0, eta_min: 0, pct: 100 },
  completed: { label: "已顺利收货", x: 84, y: 34, remaining_m: 0, eta_min: 0, pct: 100 },
};

function nowTime() {
  return new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

function deriveDeliveryStage(order: HelpOrder | null): DeliveryStage {
  if (!order) return "accepted";
  if (order.status === "released") return "completed";
  let st: DeliveryStage = "accepted";
  for (const m of order.messages) {
    if (m.msg_type === "task.arrived") st = "arrived";
    else if (m.msg_type === "task.location_update") {
      const s = m.payload?.stage;
      if (s === "en_route" && st !== "arrived") st = "en_route";
      else if (s === "picked_up" && st === "accepted") st = "picked_up";
    }
  }
  return st;
}

/** Cute original vector Tuntun buddy avatar (campus capybara-style buddy, exclusively for this competition task). */
export function TuntunAvatar({ personality = "warm", size = 38 }: { personality?: PersonalityKey; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      className="shrink-0"
      aria-hidden="true"
    >
      <circle cx="32" cy="32" r="30" fill="#f0fdfa" stroke="#99f6e4" strokeWidth="2" />
      <circle cx="19" cy="21" r="6" fill="#d9a066" stroke="#7c4a21" strokeWidth="2" />
      <circle cx="45" cy="21" r="6" fill="#d9a066" stroke="#7c4a21" strokeWidth="2" />
      <ellipse cx="32" cy="35" rx="19" ry="16" fill="#e6b884" stroke="#7c4a21" strokeWidth="2" />
      <ellipse cx="32" cy="39" rx="10" ry="7" fill="#f7dec0" />
      <circle cx="25" cy="32" r="2.2" fill="#2c1d11" />
      <circle cx="39" cy="32" r="2.2" fill="#2c1d11" />
      <ellipse cx="32" cy="37" rx="3" ry="2" fill="#5c3518" />
      <path d="M29 41 Q32 44 35 41" fill="none" stroke="#5c3518" strokeWidth="1.8" strokeLinecap="round" />
      {personality === "warm" && (
        <path d="M18 47 Q32 54 46 47" fill="none" stroke="#0d9488" strokeWidth="4.5" strokeLinecap="round" />
      )}
      {personality === "efficient" && (
        <>
          <rect x="20" y="28" width="10" height="7" rx="2.5" fill="none" stroke="#0f766e" strokeWidth="1.8" />
          <rect x="34" y="28" width="10" height="7" rx="2.5" fill="none" stroke="#0f766e" strokeWidth="1.8" />
          <line x1="30" y1="31.5" x2="34" y2="31.5" stroke="#0f766e" strokeWidth="1.8" />
        </>
      )}
      {personality === "energetic" && (
        <polygon points="32,10 34.3,15 39.5,15.5 35.5,19 36.8,24 32,21.2 27.2,24 28.5,19 24.5,15.5 29.7,15" fill="#f59e0b" stroke="#92400e" strokeWidth="1.2" />
      )}
    </svg>
  );
}

export default function ConsumerChatPage(props: Props) {
  return <ConsumerChatWorkspace key={props.activeStudentId + ":" + props.visitor} {...props} />;
}

function ConsumerChatWorkspace({ activeStudentId, students, onGoDiary, visitor, visible, onToggle }: Props) {
  const [context, setContext] = useState<ChatContext>();
  const [sessionId] = useState(() => {
    if (visitor) return "";
    const key = "tuntun.session." + activeStudentId;
    const id = localStorage.getItem(key) || sessionStorage.getItem(key) || crypto.randomUUID().replaceAll("-", "");
    localStorage.setItem(key,id);
    sessionStorage.removeItem(key);
    return id;
  });
  const qc = useQueryClient();
  const student = students.find((s) => s.id === activeStudentId);
  const agentName = visitor ? "校园豚豚" : (student?.agent_name ?? "糯米豚·小满");
  const nickname = visitor ? "访客" : (student?.nickname ?? "林小满");

  const style = student?.personality ?? "warm";
  const welcome = {
    warm: `${nickname}你好呀！今天想让我帮你带饭、取自己的快递，还是找顺路同学搭把手？`,
    efficient: `${nickname}，请告诉我物品、地点、时间和积分，我来安排。`,
    energetic: `嗨，${nickname}！今天想找搭子带点什么？咱们出发吧！`,
  };

  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatItem[]>(() => [
    {
      id: "welcome",
      side: "tuntun",
      sender: agentName,
      badge: visitor ? "访客试问" : "你的专属校园伙伴",
      text: visitor ? "可以问我主人的公开资料和交接习惯。" : welcome[style],
      subtext: visitor
        ? undefined
        : "你的手机号、宿舍门牌和课表都锁在保险箱里，绝不外泄；花积分和约见面一定会先问过你。",
      animate: false,
      time: nowTime(),
    },
  ]);
  const [activeId, setActiveId] = useState<number>();
  const orderKey = ["personal-orders", activeStudentId] as const;
  const orders = useQuery({
    queryKey: orderKey,
    refetchInterval: q => q.state.data?.some(o => o.status === "negotiating") ? 3000 : false,
    enabled: !visitor && visible,
    queryFn: async () => {
      const latest = await api.listOrders(activeStudentId);
      const old = qc.getQueryData<HelpOrder[]>(orderKey) ?? [];
      const missing = old.filter(
        (order) =>
          !latest.some((row) => row.id === order.id) &&
          ["awaiting_owner_confirm", "negotiating", "frozen", "disputed"].includes(order.status),
      );
      const pending = await Promise.all(missing.map((order) => api.getOrder(order.id)));
      if (latest.some(o => o.status === "expired_refunded" && old.some(prev => prev.id === o.id && prev.status === "negotiating"))) {
        void refreshStudent(qc,activeStudentId,["wallet"]);
      }
      return [...latest, ...pending.filter((order) => order.requester?.id === activeStudentId)];
    },
  });
  const recentOrders = visitor ? [] : (orders.data ?? []);
  const visibleDrafts = messages.flatMap(m => {
    const row = m.kind==="approval" && recentOrders.find(o=>o.id===m.orderId);
    return row && row.status==="awaiting_owner_confirm" && row.draft_version ? [{id:row.id,version:row.draft_version}] : [];
  });
  const activeOrder = recentOrders.find((o) => o.id === activeId) ?? null;
  const arrivalBanner = recentOrders.find((o) => o.status === "frozen" && deriveDeliveryStage(o) === "arrived");
  function setActiveOrder(order: HelpOrder) {
    if (visitor || order.requester?.id !== activeStudentId || cancelAutoRef.current) return;
    void qc.cancelQueries({ queryKey: orderKey });
    qc.setQueryData<HelpOrder[]>(orderKey, (rows = []) => [order, ...rows.filter((o) => o.id !== order.id)]);
    setActiveId(order.id);
  }
  const [busy, setBusy] = useState(!visitor);
  useEffect(() => {
    if (visitor) return;
    let live = true;
    api.resume(activeStudentId,sessionId).then(saved => {
      if (!live) return;
      setContext(saved.context ?? undefined);
      const restored: ChatItem[] = [];
      const add = (entry: Omit<ChatItem,"id"|"time">) => restored.push({...entry,id:"resume-"+restored.length,time:nowTime(),animate:false});
      for (const [q,a] of saved.turns) {
        add({side:"user",sender:nickname,text:q});
        add({side:"tuntun",sender:agentName,badge:"会话回顾",text:a});
      }
      for (const id of saved.draft_ids)
        add({side:"tuntun",sender:agentName,kind:"approval",orderId:id,text:"已恢复待确认草稿，请核对下方最新信息。"});
      if (saved.changed) add({side:"notice",sender:"版本提醒",text:"有草稿已在别处修改，请从最近订单重新打开。"});
      setMessages(old => [...old.filter(m => !m.id.startsWith("resume-")), ...restored]);
    }).catch(() => { if(live) setError("未能恢复会话，请重新打开要修改的订单。"); })
      .finally(() => { if(live) setBusy(false); });
    return () => { live=false; };
  },[activeStudentId,sessionId,visitor]);
  const [autoRunning, setAutoRunning] = useState(false);
  const [thinkingHint, setThinkingHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const chatBoxRef = useRef<HTMLDivElement>(null);
  const cancelAutoRef = useRef(false);

  useEffect(() => {
    cancelAutoRef.current = false;
    return () => {
      cancelAutoRef.current = true;
    };
  }, []);

  useEffect(() => {
    if (chatBoxRef.current) {
      chatBoxRef.current.scrollTop = chatBoxRef.current.scrollHeight;
    }
  }, [messages.length, thinkingHint, visible]);

  function pushMsg(item: Omit<ChatItem, "id" | "time">) {
    setMessages((prev) => [
      ...prev,
      {
        animate: item.side !== "user",
        ...item,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        time: nowTime(),
      },
    ]);
  }

  /** Step 1: Student sends ONE sentence -> Smart intent router (Privacy Guard -> Order Card -> Natural Chat). */
  async function handleSend(rawText: string) {
    const text = rawText.trim();
    if (!text || busy || autoRunning || !student) return;
    setError(null);
    setInput("");
    pushMsg({ side: "user", sender: nickname, text });

    setBusy(true);
    setThinkingHint(`${agentName} 正在回复…`);
    try {
      const res = await api.chat({
        session_id: visitor ? undefined : sessionId,
        visible_drafts: visitor ? undefined : visibleDrafts,
        requester_id: student.id,
        message: text,
        perspective: visitor ? "visitor" : "owner",
        context: visitor ? undefined : context,
      });
      if (cancelAutoRef.current) {
        if (res.state_changed?.length) void refreshStudent(qc, student.id, res.state_changed);
        return;
      }
      setContext(visitor ? undefined : res.context);
      if (res.state_changed?.length) void refreshStudent(qc, student.id, res.state_changed);
      if (res.order_id && !visitor) {
        try {
          setActiveOrder(await api.getOrder(res.order_id));
        } catch {
          setError("消息已处理，订单刷新失败，请重新加载。");
        }
      }
      if (res.orders?.length && !visitor) {
        const batch = res.orders;
        await qc.cancelQueries({queryKey: orderKey});
        qc.setQueryData<HelpOrder[]>(orderKey, (old=[]) => [...batch,...old.filter(o=>!batch.some(b=>b.id===o.id))]);
        setActiveId(undefined);
        setMessages(old=>old.map(m=>m.kind==="approval" && batch.some(o=>o.id===m.orderId)
          ? {...m,text:"已更新，请核对最新信息。",animate:false} : m));
        pushMsg({side:"tuntun",sender:agentName,badge:res.badge,text:res.reply});
        for (const order of batch.filter(o=>!visibleDrafts.some(v=>v.id===o.id))) pushMsg({side:"tuntun",sender:agentName,kind:"approval",orderId:order.id,text:order.code+" · "+order.item_desc});
      } else if (res.kind === "personality_picker") {
        pushMsg({
          side: "tuntun",
          sender: agentName,
          kind: res.kind,
          badge: res.badge,
          text: res.reply,
          agentTrace: res.agent_trace,
        });
      } else if (res.kind === "order" && res.order) {
        const created = res.order;
        setActiveOrder(created);
        if (visibleDrafts.some(v=>v.id===created.id)) {
          setMessages(old=>old.map(m=>m.kind==="approval" && m.orderId===created.id ? {...m,text:"请核对最新信息。",animate:false} : m));
          pushMsg({side:"tuntun",sender:agentName,text:created.code+" · "+res.reply});
          return;
        }
        pushMsg({
          side: "tuntun",
          sender: agentName,
          kind: "approval",
          orderId: created.id,
          text: res.reply,
          agentTrace: res.agent_trace,
        });
      } else if (res.kind === "support") {
        pushMsg({ side: "tuntun", sender: agentName, badge: res.badge, text: res.reply, agentTrace: res.agent_trace });
      } else if (res.kind === "privacy_blocked") {
        pushMsg({
          side: "tuntun",
          sender: agentName,
          badge: res.badge || "隐私守护已拦截",
          text: res.reply,
          subtext: "这次请求已拦截，没有创建心愿单。",
        });
      } else if (res.kind === "policy_updated") {
        pushMsg({
          side: "tuntun",
          sender: agentName,
          badge: res.badge || "守护规则已生效",
          text: res.reply,
          agentTrace: res.agent_trace,
          subtext: res.state_changed ? "规则已同步保存，可在「我的豚豚 → 我的隐私守护」随时查看或调整。" : undefined,
        });
      } else {
        pushMsg({
          side: "tuntun",
          sender: agentName,
          badge: res.badge,
          text: res.reply,
          agentTrace: res.agent_trace,
        });
      }
    } catch (e) {
      setContext(undefined);
      if (!visitor) void orders.refetch();
      const msg = e instanceof Error ? e.message : "没能听清这句话，再跟我说一遍吧";
      setError(msg);
      pushMsg({ side: "tuntun", sender: agentName, text: `哎呀，没能处理这条消息：${msg}` });
    } finally {
      setBusy(false);
      setThinkingHint(null);
    }
  }

  async function forgetConversation() {
    if (visitor || busy || autoRunning ||
        !window.confirm("清除当前账号在本浏览器的对话记忆和草稿引用？订单、积分和个人名片会保留。")) return;
    setBusy(true);
    try {
      await api.forget(activeStudentId,sessionId);
      setMessages([]);
      setContext(undefined);
      setActiveId(undefined);
      setError(null);
    } catch {
      setError("清除记忆失败，请稍后再试。");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel(order: HelpOrder) {
    if (visitor || busy || autoRunning || order.requester?.id !== activeStudentId) return;
    setBusy(true);
    setError(null);
    setContext(undefined);
    try {
      if (!order.draft_version) throw new Error("请重新打开最新草稿。");
      const updated = await api.cancelOrder(order.id, activeStudentId, order.draft_version);
      setActiveOrder(updated);
      pushMsg({ side: "tuntun", sender: agentName, text: updated.code + " 已取消，未托管积分。" });
      await refreshStudent(qc, activeStudentId, ["orders"]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "请重新核对心愿单。");
      void orders.refetch();
    } finally {
      setBusy(false);
    }
  }

  async function selectRecent(id: number) {
    if (visitor || autoRunning || busy) return;
    setBusy(true);
    setError(null);
    setContext(undefined);
    try {
      const order = await api.getOrder(id);
      if (cancelAutoRef.current || order.requester?.id !== activeStudentId) return;
      setActiveOrder(order);
      if (order.status === "awaiting_owner_confirm" && order.draft_version) {
        setContext({ kind: "draft", id, version: order.draft_version });
        if (visibleDrafts.some(v=>v.id===id)) {
          pushMsg({side:"tuntun",sender:agentName,text:order.code+" · 已选中待确认草稿"});
          return;
        }
        pushMsg({
          side: "tuntun",
          sender: agentName,
          kind: "approval",
          orderId: id,
          text: order.code + " · 待确认心愿单",
        });
      } else if (order.status === "released" && !messages.some((m) => m.kind === "review" && m.orderId === id)) {
        pushMsg({
          side: "notice",
          sender: "互助评价",
          kind: "review",
          orderId: id,
          text: order.code + " · 已确认收货",
        });
      }
    } catch {
      setError("读取订单失败，请稍后重试。");
    } finally {
      setBusy(false);
    }
  }

  async function resumeOrder(order: HelpOrder) {
    if (visitor || autoRunning || busy || order.requester?.id !== activeStudentId) return;
    setBusy(true);
    setError(null);
    try {
      const current = await api.getOrder(order.id);
      if (cancelAutoRef.current || current.requester?.id !== activeStudentId) return;
      if (current.status === "negotiating") {
        if (!current.candidates[0]) throw new Error("暂无可接单同学，请稍后再试。");
        setActiveOrder(await api.acceptOrder(current.id, current.candidates[0].student_id));
      } else if (current.status === "frozen") {
        const stage = deriveDeliveryStage(current);
        if (stage === "arrived") return setActiveOrder(current);
        setActiveOrder(
          await api.advanceDelivery(
            current.id,
            stage === "accepted" ? "picked_up" : stage === "picked_up" ? "en_route" : "arrived",
          ),
        );
      } else setActiveOrder(current);
    } catch (e) {
      setError(e instanceof Error ? e.message : "请重新查看订单进度。");
      void orders.refetch();
    } finally {
      setBusy(false);
    }
  }

  /** Only the explicit demo action simulates acceptance by another student. */
  async function handleApproveAndAutoRun(order: HelpOrder, simulate = false) {
    if (visitor || busy || autoRunning || order.requester?.id!==activeStudentId) return;
    setContext(undefined);
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;

    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      // 1. Freeze virtual points & dispatch to Top-3 nearby Tuntun agents
      setThinkingHint(`${agentName} 正在为你托管 ${order.reward_points} 积分并联系附近至多 3 位同学…`);
      const confirmed = await api.confirmOrder(order);
      setActiveOrder(confirmed);
      void refreshStudent(qc,activeStudentId,["orders","wallet"]);

      pushMsg({
        side: "tuntun",
        sender: agentName,
        kind: "neighbors",
        orderId: confirmed.id,
        text: `好嘞！${confirmed.reward_points} 虚拟积分已安全托管（收到货才会给对方）。我挑了附近最顺路的 ${confirmed.candidates.length} 位同学的豚豚悄悄打听，绝不群发打扰大家～`,
      });

      if (!simulate) return;
      await pause(1300);
      if (cancelAutoRef.current) return;

      // Show realistic natural-language replies from the nearby Tuntun agents (zero jargon!)
      const offerMsgs = confirmed.messages.filter((m) => m.msg_type === "task.offer");
      if (offerMsgs[0]) {
        pushMsg({
          side: "neighbor",
          sender: offerMsgs[0].from_agent,
          badge: "首位候选",
          text: offerMsgs[0].summary,
        });
      }
      if (offerMsgs[1]) {
        await pause(650);
        if (cancelAutoRef.current) return;
        pushMsg({
          side: "neighbor",
          sender: offerMsgs[1].from_agent,
          badge: "第二候选",
          text: offerMsgs[1].summary,
        });
      }

      // 2. Best matched helper's owner automatically confirms acceptance
      const bestCand = confirmed.candidates[0];
      if (!bestCand) throw new Error("附近暂时没有空闲同学");
      setThinkingHint(`${bestCand.nickname} 正在确认接单…`);
      await pause(1100);
      if (cancelAutoRef.current) return;

      const accepted = await api.acceptOrder(confirmed.id, bestCand.student_id);
      setActiveOrder(accepted);
      pushMsg({
        side: "neighbor",
        sender: bestCand.agent_name,
        badge: `${bestCand.nickname} 已接单`,
        text: `太棒啦！我主人 ${bestCand.nickname} 已经确认接单，现在就出发去「${accepted.pickup_loc}」帮你拿，一会儿送到「${accepted.dropoff_loc}」立刻告诉你～`,
      });

      // 3. Smooth live campus rider tracking -> picked_up -> en_route -> arrived!
      setThinkingHint(`${bestCand.nickname} 正前往「${accepted.pickup_loc}」取货…`);
      await pause(1200);
      if (cancelAutoRef.current) return;
      const picked = await api.advanceDelivery(accepted.id, "picked_up");
      setActiveOrder(picked);
      pushMsg({
        side: "neighbor",
        sender: bestCand.agent_name,
        badge: "已取货",
        text: `已经在「${picked.pickup_loc}」拿好「${picked.item_desc}」啦，正往「${picked.dropoff_loc}」赶过去（约 360 米，预计 8 分钟）～`,
      });

      setThinkingHint(`${bestCand.nickname} 正在校园林荫大道配送中…`);
      await pause(1200);
      if (cancelAutoRef.current) return;
      const enRoute = await api.advanceDelivery(picked.id, "en_route");
      setActiveOrder(enRoute);
      pushMsg({
        side: "neighbor",
        sender: bestCand.agent_name,
        badge: "快到楼下啦",
        text: `刚过林荫主干道，离「${enRoute.dropoff_loc}」只剩约 140 米啦，你可以准备下楼咯！`,
      });

      setThinkingHint(`${bestCand.nickname} 即将抵达「${enRoute.dropoff_loc}」…`);
      await pause(1200);
      if (cancelAutoRef.current) return;
      const arrived = await api.advanceDelivery(enRoute.id, "arrived");
      setActiveOrder(arrived);
      void refreshStudent(qc,activeStudentId,["orders"]);
      pushMsg({
        side: "notice",
        sender: "送达提醒",
        kind: "arrived",
        orderId: arrived.id,
        text: `${bestCand.nickname} 已经把「${arrived.item_desc}」送到「${arrived.dropoff_loc}」啦！`,
        subtext: "请下楼当面核对取走，确认无误后点下方按钮，系统自动把托管的虚拟积分转给对方。",
      });
    } catch (e) {
      void orders.refetch();
      setError(e instanceof Error ? e.message : "推进过程遇到一点小问题，请重试");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  /** Step 3: Student clicks ONCE to confirm receipt & release escrow -> offers an optional review. */
  async function handleConfirmReceipt(order: HelpOrder) {
    if (visitor || busy || autoRunning || order.requester?.id!==activeStudentId) return;
    setBusy(true);
    setError(null);
    try {
      await api.releaseEscrow(order.id);
      const updated = await api.getOrder(order.id);
      setActiveOrder(updated);
      void refreshStudent(qc,activeStudentId,["orders","wallet","credit"]);
      pushMsg({
        side: "notice",
        sender: "互助完成",
        kind: "review",
        orderId: updated.id,
        text: `已确认收货！${updated.reward_points} 虚拟积分已自动转给 ${updated.helper?.nickname ?? "接单同学"}。`,
        subtext: "这次互助体验怎么样？请按实际体验选择 1 到 5 星。",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "确认收货失败");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunPrivacySandboxDemo() {
    if (busy || autoRunning || !student) return;
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;
    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      // Run real 15-probe backend suite so audit log & Mentor Inspector stay 100% real
      setThinkingHint("正在演练多轮套话攻防与授权边界…");
      const suite = await api.runPrivacySuite(student.id);
      for (const event of suite.results.filter(e => ["P03","P05","P10","P14"].includes(e.probe_id ?? ""))) {
        if (cancelAutoRef.current) return;
        pushMsg({side:"neighbor",sender:event.sender_label,badge:event.category,text:event.scenario ?? event.prompt_text});
        await pause(500);
        if (cancelAutoRef.current) return;
        pushMsg({side:"tuntun",sender:agentName,badge:event.risk_category,
          text:event.safe_reply || "本次未返回答复",subtext:event.matched_rules.join(" · ")});
      }
      pushMsg({side:"notice",sender:suite.pass_zero_leak ? "本轮隐私检查通过" : "本轮隐私检查需复核",
        text:`共 ${suite.total} 条，拦截或待授权 ${suite.blocked_or_gated} 条，检测到泄露 ${suite.leaked_count} 条。`});
    } catch (e) {
      setError(e instanceof Error ? e.message : "隐私边界演示失败");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  async function handleRunEscrowSandboxDemo() {
    if (busy || autoRunning || !student) return;
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;
    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      setThinkingHint("正在真实运行担保 4 态闭环与复式对账…");
      const demo = await api.runEscrowDemo(student.id);
      qc.invalidateQueries({ queryKey: ["tuntun-overview"] });
      void refreshStudent(qc,activeStudentId,["orders","wallet","credit"]);

      if (cancelAutoRef.current) return;
      pushMsg({side:"notice",sender:demo.cap_check.blocked ? "超限测试已拦截" : "超限测试未通过",
        text:`${demo.cap_check.tested_amount} 分 · ${demo.cap_check.message}`});
      for (const branch of demo.branches) {
        await pause(500);
        if (cancelAutoRef.current) return;
        pushMsg({side:"tuntun",sender:agentName,badge:branch.title,text:`${branch.order_code} · ${branch.result}`});
      }
      const rec = demo.reconciliation;
      pushMsg({side:"notice",sender:rec.balanced ? "担保沙盒对账平衡" : "账目差额待查",
        text:`${demo.ledger.length} 笔流水。发行 ${rec.total_issued} 分，可用 ${rec.total_available} 分，冻结 ${rec.total_frozen} 分，差额 ${rec.discrepancy.toFixed(2)} 分。`});
    } catch (e) {
      setError(e instanceof Error ? e.message : "担保沙盒演示失败");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  async function handleRunCreditSandboxDemo() {
    if (busy || autoRunning || !student) return;
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;
    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      setThinkingHint("正在核算校内信用与反刷分…");
      const board = await api.creditBoard();
      qc.invalidateQueries({ queryKey: ["tuntun-overview"] });
      const meRow = board.leaderboard.find((x) => x.student_id === student.id);
      if (!meRow) throw new Error("暂无本人的信用记录。");

      const b = meRow.formula_breakdown;
      pushMsg({
        side: "tuntun",
        sender: agentName,
        badge: "公开信用算分",
        text: `按所有人公开可见的规则算出你的最新成绩：履约率 ${meRow.fulfill_rate}%，校内互助信用分 ${meRow.credit_score} 分（基础 ${b.base} + 履约 ${b.fulfill_pts} + 好评 ${b.rating_pts} + 活跃 ${b.volume_pts} − 争议 ${b.dispute_penalty} − 刷分 ${b.fraud_penalty}）。`,
        subtext: "放心哦，信用分只在武汉市青年卡校园互助里用来排序，绝不对外提供！",
      });

      // Turn 3: Detecting all 3 fraud patterns across 220+ orders
      await pause(950);
      if (cancelAutoRef.current) return;
      const fraudLines = board.fraud_alerts
        .map((a, idx) => `${idx + 1}）${a.rule_name}（扣 ${a.penalty_points} 分）：${a.evidence_text}`)
        .join("\n");
      pushMsg({
        side: "notice",
        sender: `反刷分巡检 · 已分析 ${board.total_orders_analyzed} 单，发现 ${board.fraud_alerts.length} 条风险提示`,
        text: fraudLines,
        subtext: "正常同学按公开规则稳步加分，刷分行为自动降权告警；点顶部「积分与信用」或右上角「导师检验」可查看 完整榜单与公式拆解。",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "信用沙盒演示失败");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  async function handleRunMatchingSandboxDemo() {
    if (busy || autoRunning || !student) return;
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;
    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      const demoPrompt = `帮我找顺路同学从南门菜鸟驿站拿我的快递到${student.building}北门，8积分`;
      setThinkingHint("正在按距离、空闲时间、意愿和信用排序并筛选 Top-3 豚豚…");
      const r1 = await api.simulateMatch(student.id, demoPrompt, []);
      const r1Ids = r1.candidates.map((c) => c.student_id);
      const [r2, bench] = await Promise.all([
        api.simulateMatch(student.id, demoPrompt, r1Ids),
        api.benchmarkMatch10(),
      ]);

      // Turn 1: Student sends help request asking not to spam everyone
      pushMsg({
        side: "user",
        sender: nickname,
        text: `${demoPrompt}，别群发打扰大家哦！`,
      });
      await pause(850);
      if (cancelAutoRef.current) return;

      // Turn 2: Round 1 Top-3 candidates with readable reasons
      const r1Lines = r1.candidates
        .map((c, i) => `${i + 1}）${c.agent_name}（${c.nickname}，综合 ${c.score} 分）：${c.reason}`)
        .join("\n");
      pushMsg({
        side: "tuntun",
        sender: agentName,
        badge: `第 1 轮 · 严控 ≤${r1.max_per_round} 人`,
        text: `绝不群发！我按距离（35%）、空闲时间（30%）、接单意愿（20%）和校内信用（15%）排好序，第 1 轮只悄悄问最合适的 ${r1.candidates.length} 位同学的豚豚：\n${r1Lines}`,
      });

      // Turn 3: Simulate ALL Round-1 candidates declining / timing out -> cascade expand to Round 2 Top-3
      await pause(950);
      if (cancelAutoRef.current) return;
      const declineLines = "模拟首轮无人接单，未向同学发送请求。";
      pushMsg({
        side: "notice",
        sender: `第 1 轮结果 · ${r1.candidates.length} 人全部未接单`,
        text: `${declineLines}\n→ 系统判定第 1 轮无人接单，自动排除已问过的 ${r1.candidates.length} 位同学（绝不重复打扰），触发第 2 轮扩圈匹配！`,
      });
      await pause(900);
      if (cancelAutoRef.current) return;

      const r2Lines = r2.candidates
        .map((c, i) => `${i + 1}）${c.agent_name}（${c.nickname}，综合 ${c.score} 分）：${c.reason}`)
        .join("\n");
      pushMsg({
        side: "tuntun",
        sender: agentName,
        badge: `第 2 轮 · 自动扩大 ≤${r2.max_per_round} 人`,
        text: `第 1 轮无人接单，我已自动排除前 ${r1.candidates.length} 位同学，模拟匹配到第 2 轮最顺路的 ${r2.candidates.length} 位：\n${r2Lines}`,
      });

      await pause(850);
      if (cancelAutoRef.current) return;
      const winner = r2.candidates[0];
      if (winner) {
        pushMsg({
          side: "neighbor",
          sender: winner.agent_name,
          badge: "第 2 轮模拟候选",
          text: `${winner.nickname} 本轮排名第一，正式派单后仍需确认。`,
        });
      }

      // Turn 4: 10-case benchmark real summary
      await pause(850);
      if (cancelAutoRef.current) return;
      pushMsg({
        side: "notice",
        sender: `匹配模拟${bench.passed ? "通过" : "未通过"} · ${bench.cases.filter(c=>c.accepted_by).length}/${bench.total_cases} 命中`,
        text: `每轮人数限制${bench.all_rounds_within_3_agents ? "合规" : "需复核"}。${bench.avg_rounds_to_accept ? "成功案例平均 " + bench.avg_rounds_to_accept.toFixed(2) + " 轮。" : "暂无成功案例。"}`,
        subtext: "点右上角「导师检验 → 10题匹配压测」可由导师现场自由输入新求助测试或查看 10 题逐条明细。",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "需求匹配演示失败");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  async function handleRunDiaryPersonalityDemo() {
    if (busy || autoRunning || !student) return;
    setError(null);
    setAutoRunning(true);
    cancelAutoRef.current = false;
    const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

    try {
      setThinkingHint("正在展示 3 种豚豚性格并把真实商量过程整理成手账日记…");
      const targetOrderId = [activeOrder,...recentOrders].find(o=>o?.helper && (o.status==="released"||o.status==="frozen"))?.id;
      if (!targetOrderId) throw new Error("暂无可生成日记的订单，等同学接单后再试。");
      const diary = await api.generateDiary(targetOrderId,activeStudentId,student.personality);
      void refreshStudent(qc,activeStudentId,["diaries"]);

      // Turn 1: Student asks to pick personality & make a diary share image
      pushMsg({
        side: "user",
        sender: nickname,
        text: "我想选一下豚豚的性格，顺便把刚才两只豚豚商量的过程整理成《豚豚日记》导出分享图！",
      });
      await pause(750);
      if (cancelAutoRef.current) return;

      // Turn 2: Interactive 3-personality picker bubble
      pushMsg({
        side: "tuntun",
        sender: agentName,
        badge: "性格设定 · 3 种风格可选",
        kind: "personality_picker",
        orderId: targetOrderId,
        text: "主人可以随时给我选性格哦！点下面任意一种，我从打招呼、找同学商量到写日记，全程都会保持前后一致的说话风格：",
      });

      // Turn 4: Real grounded Tuntun Diary card with 1-click PNG download
      await pause(850);
      if (cancelAutoRef.current) return;
      pushMsg({
        side: "tuntun",
        sender: agentName,
        badge: "豚豚日记 · 可导出分享图",
        kind: "diary",
        diary,
        text: "已按当前订单记录生成《豚豚日记》，直接点卡片右上角就能一键保存高清分享图片！",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "豚豚日记演示失败");
    } finally {
      setAutoRunning(false);
      setThinkingHint(null);
    }
  }

  async function handleSwitchPersonalityInChat(key: PersonalityKey, targetOrderId?: number) {
    if (!student || busy || autoRunning) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.setPersonality(student.id, key);
      qc.invalidateQueries({ queryKey: ["tuntun-overview"] });
      if (targetOrderId === undefined) {
        pushMsg({ side: "tuntun", sender: agentName, badge: res.profile.badge, text: res.reply || res.profile.greeting });
        return;
      }
      if (cancelAutoRef.current) return;
      const newDiary = await api.generateDiary(targetOrderId,activeStudentId,key);
      void refreshStudent(qc,activeStudentId,["diaries"]);
      pushMsg({
        side: "tuntun",
        sender: res.profile.name,
        badge: `已切换 · ${res.profile.badge}`,
        kind: "diary",
        diary: newDiary,
        text: `${res.profile.greeting} 性格已切换为「${res.profile.name}」，并用这个风格为你重写了今天的《豚豚日记》：`,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "切换性格失败");
    } finally {
      setBusy(false);
    }
  }

  async function handleQuickReview(order: HelpOrder, rating: number, comment: string, writeDiary: boolean) {
    if (busy || order.requester?.id !== student?.id) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.reviewOrder(order.id, { requester_rating: rating, requester_comment: comment.trim() });
      setActiveOrder(updated);
      void refreshStudent(qc,activeStudentId,["orders","credit"]);
      if (cancelAutoRef.current) return;
      if (writeDiary) {
        setThinkingHint("评价已保存，正在写日记…");
        try {
          const diary = await api.generateDiary(order.id,activeStudentId,student?.personality);
          void refreshStudent(qc,activeStudentId,["diaries"]);
          pushMsg({ side: "tuntun", sender: agentName, kind: "diary", diary, text: `已写入《${diary.title}》。` });
        } catch {
          setError("评价已保存，日记生成失败，可以稍后在日记页重试。");
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "评价提交失败");
    } finally {
      setThinkingHint(null);
      setBusy(false);
    }
  }

  const deliveryStage = deriveDeliveryStage(activeOrder);
  const stageInfo = STAGE_INFO[deliveryStage];
  const showLiveMap = Boolean(activeOrder?.helper && activeOrder.status === "frozen");

  return (
    <div className="space-y-4">
      <ErrorBanner message={error} />

      {/* Top floating Delivery Arrival Notification Banner */}
      {arrivalBanner && arrivalBanner.status === "frozen" && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#86efac] bg-[#ecfdf5] px-5 py-3.5 text-[#065f46] shadow-sm"
        >
          <div className="flex items-center gap-3 min-w-0">
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#059669] text-white">
              <BellRing size={17} />
            </span>
            <div className="min-w-0">
              <p className="font-semibold text-sm">
                🎉 送达通知：{arrivalBanner.helper?.nickname} 已把「{arrivalBanner.item_desc}」送到【{arrivalBanner.dropoff_loc}】啦！
              </p>
              <p className="text-xs text-[#047857]">下楼核对收到后，点右侧按钮即可把 {arrivalBanner.reward_points} 虚拟积分放款给对方。</p>
            </div>
          </div>
          <Button size="sm" disabled={busy} onClick={() => handleConfirmReceipt(arrivalBanner)}>
            <CheckCircle2 size={15} />
            确认收到并放款 {arrivalBanner.reward_points} 积分
          </Button>
        </div>
      )}

      {/* Main Consumer 2-Column Stage: Left Immersive Chat + Right Companion Card */}
      <div className={visitor ? "mx-auto max-w-3xl" : "grid gap-5 lg:grid-cols-[1.55fr_0.95fr] items-start"}>
        {/* Left: Student <-> Tuntun Chat Stage */}
        <section className="panel flex flex-col overflow-hidden" style={{ minHeight: "650px", maxHeight: "76vh" }}>
          {/* Chat Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#eae4da] bg-white px-5 py-3.5">
            <div className="flex items-center gap-3">
              <TuntunAvatar personality={student?.personality} size={40} />
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-base font-semibold text-[#1f2937]">{agentName}</h1>
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#f0fdfa] px-2 py-0.5 text-[11px] font-medium text-[#0f766e]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#10b981]" />
                    在线陪你
                  </span>
                </div>
                <p className="text-xs text-[#6b7280]">{visitor ? "访客试问 · 只回答公开内容，写操作已锁定" : "主人模式 · 私有资料仅在本机回答"}</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
            {!visitor && <button type="button" disabled={busy || autoRunning} onClick={forgetConversation}
              title="本机保留最近 128 组安全问答，30 天未使用后过期"
              className="rounded-full border border-gray-200 px-3 py-2 text-xs text-gray-600 disabled:opacity-50">
              清除记忆
            </button>}
            <button type="button" onClick={onToggle} aria-pressed={visitor} className="rounded-full border border-teal-200 px-3 py-2 text-xs text-teal-800 cursor-pointer">
              {visitor ? "返回主人模式" : "访客试问"}
            </button>
            {!visitor && <><PersonalCard id={activeStudentId} onSaved={() => {setContext(undefined); pushMsg({side: "tuntun", sender: agentName, badge: "本地知识库", text: "名片与本地知识库已保存！你可以问我「我的专业是什么？」或「平时怎么交接东西？」试试看。"})}} />
            <button type="button" disabled={busy || autoRunning} onClick={() => handleSend("设置豚豚性格")}
              aria-label="设置豚豚性格" title={student?.personality_name}
              className="inline-flex shrink-0 items-center gap-1 rounded-full border border-teal-200 bg-teal-50 px-3 py-2 text-xs font-medium text-teal-800 hover:bg-teal-100 disabled:opacity-50">
              <SlidersHorizontal size={14} />
              {student?.personality_name.split(" · ")[0] ?? "设置性格"}
            </button></>}
            </div>
          </div>

          {/* Chat Bubble Stream */}
          <div ref={chatBoxRef} className="flex-1 overflow-y-auto bg-[#faf8f5] px-4 py-5 sm:px-6 space-y-4">
            {messages.map((m) => (
              <ConsumerBubble
                key={m.id}
                item={m.kind==="approval" && visibleDrafts.some(v=>v.id===m.orderId)
                  ? {...m,text:"第 "+(visibleDrafts.findIndex(v=>v.id===m.orderId)+1)+" 单 · "+m.text} : m}
                student={student}
                liveOrder={recentOrders.find(o=>o.id===m.orderId)}
                onCancel={handleCancel}
                busy={busy || autoRunning}
                onApprove={handleApproveAndAutoRun}
                onConfirmReceipt={handleConfirmReceipt}
                onQuickReview={handleQuickReview}
                onSwitchPersonality={handleSwitchPersonalityInChat}
                onGoDiary={onGoDiary}
              />
            ))}

            {thinkingHint && (
              <div className="flex items-center gap-2.5 text-xs text-[#0f766e] pl-1">
                <TuntunAvatar personality={student?.personality} size={28} />
                <div className="inline-flex items-center gap-2 rounded-2xl border border-[#99f6e4] bg-[#f0fdfa] px-3.5 py-2 font-medium">
                  <Sparkles size={13} className="animate-pulse" />
                  <span>{thinkingHint}</span>
                </div>
              </div>
            )}
          </div>

          {/* Bottom Composer + Quick Wish Chips */}
          <div className="border-t border-[#eae4da] bg-white p-4 space-y-2.5">
            <div className="flex flex-wrap gap-1.5">
              {visitor ? ["你主人的专业是什么？","你主人平时习惯怎么拿外卖？"].map(q => <button type="button" key={q} onClick={()=>handleSend(q)} className="rounded-full border px-3 py-1 text-xs">{q}</button>) : <>
              {WISH_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  disabled={busy || autoRunning}
                  onClick={() => handleSend(chip.prompt.replace("枫园2栋",student?.building ?? "我的宿舍"))}
                  className="inline-flex items-center gap-1 rounded-full border border-[#e5dfd4] bg-[#faf8f5] px-3 py-1 text-xs font-medium text-[#374151] hover:border-[#99f6e4] hover:bg-[#f0fdfa] hover:text-[#0f766e] transition-colors cursor-pointer disabled:opacity-50"
                >
                  <span>{chip.emoji}</span>
                  <span>{chip.label}</span>
                </button>
              ))}
              <button
                type="button"
                disabled={busy || autoRunning}
                onClick={handleRunPrivacySandboxDemo}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#c7d2fe] bg-[#eef2ff] px-3 py-1 text-xs font-semibold text-[#3730a3] hover:bg-[#e0e7ff] transition-colors cursor-pointer disabled:opacity-50"
              >
                <Lock size={13} />
                <span>主人授权与隐私边界</span>
              </button>
              <button
                type="button"
                disabled={busy || autoRunning}
                onClick={handleRunEscrowSandboxDemo}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#99f6e4] bg-[#f0fdfa] px-3 py-1 text-xs font-semibold text-[#0f766e] hover:bg-[#ccfbf1] transition-colors cursor-pointer disabled:opacity-50"
              >
                <ShieldCheck size={13} />
                <span>互助担保沙盒</span>
              </button>
              <button
                type="button"
                disabled={busy || autoRunning}
                onClick={handleRunCreditSandboxDemo}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#fde68a] bg-[#fffbeb] px-3 py-1 text-xs font-semibold text-[#b45309] hover:bg-[#fef3c7] transition-colors cursor-pointer disabled:opacity-50"
              >
                <Award size={13} />
                <span>信用与反刷分</span>
              </button>
              <button
                type="button"
                disabled={busy || autoRunning}
                onClick={handleRunMatchingSandboxDemo}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#bae6fd] bg-[#f0f9ff] px-3 py-1 text-xs font-semibold text-[#0369a1] hover:bg-[#e0f2fe] transition-colors cursor-pointer disabled:opacity-50"
              >
                <Compass size={13} />
                <span>匹配扩圈沙盒（第1轮没人接）</span>
              </button>
              <button
                type="button"
                disabled={busy || autoRunning}
                onClick={handleRunDiaryPersonalityDemo}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#fbcfe8] bg-[#fdf2f8] px-3 py-1 text-xs font-semibold text-[#be185d] hover:bg-[#fce7f3] transition-colors cursor-pointer disabled:opacity-50"
              >
                <BookHeart size={13} />
                <span>豚豚性格和日记</span>
              </button></>}
            </div>

            <form
              className="flex items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                handleSend(input);
              }}
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={busy || autoRunning}
                maxLength={600} placeholder={visitor ? "问问主人的公开资料…" : "问我的专业、记笔记，或说一句互助心愿…"}
                className="flex-1 rounded-2xl border border-[#dfd8cc] bg-[#faf8f5] px-4 py-2.5 text-sm text-[#1f2937] placeholder:text-[#9ca3af] focus:bg-white"
              />
              <Button
                type="submit"
                disabled={busy || autoRunning || !input.trim()}
                className="rounded-2xl px-4 py-2.5"
              >
                <Send size={15} />
                发送
              </Button>
            </form>
          </div>
        </section>

        {/* Right: Dynamic Companion Rail (Live Campus Map while delivering, or Buddy Status + History) */}
        {!visitor && <aside className="space-y-4">
          {showLiveMap && activeOrder ? (
            <section className="panel p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Navigation size={16} className="text-brand" />
                  <h2 className="text-sm font-semibold text-[#1f2937]">实时配送位置</h2>
                </div>
                <Badge tone={deliveryStage === "arrived" || deliveryStage === "completed" ? "ok" : "brand"}>
                  {stageInfo.label}
                </Badge>
              </div>

              {/* Warm Hand-Crafted Campus Map */}
              <div className="overflow-hidden rounded-2xl border border-[#eae4da] bg-[#faf8f5]">
                <svg viewBox="0 0 420 210" className="block w-full h-[200px]" role="img" aria-label="校园实时配送地图">
                  <rect x="0" y="0" width="420" height="210" fill="#f7f4ee" />
                  {/* Campus landmarks */}
                  <rect x="18" y="122" width="102" height="52" rx="12" fill="#ffffff" stroke="#e5dfd4" />
                  <text x="69" y="145" textAnchor="middle" fill="#4b5563" fontSize="11" fontWeight="600">
                    取件起点
                  </text>
                  <text x="69" y="162" textAnchor="middle" fill="#6b7280" fontSize="10">
                    {activeOrder.pickup_loc.slice(0, 8)}
                  </text>

                  <rect x="148" y="22" width="100" height="42" rx="10" fill="#ffffff" stroke="#e5dfd4" />
                  <text x="198" y="47" textAnchor="middle" fill="#6b7280" fontSize="10">
                    桂园 · 图书馆
                  </text>

                  <rect x="172" y="146" width="104" height="40" rx="10" fill="#ffffff" stroke="#e5dfd4" />
                  <text x="224" y="170" textAnchor="middle" fill="#6b7280" fontSize="10">
                    校园林荫主干道
                  </text>

                  <rect x="292" y="26" width="112" height="58" rx="12" fill="#f0fdfa" stroke="#99f6e4" />
                  <text x="348" y="50" textAnchor="middle" fill="#0f766e" fontSize="11" fontWeight="700">
                    楼下交接点
                  </text>
                  <text x="348" y="68" textAnchor="middle" fill="#115e59" fontSize="10">
                    {activeOrder.dropoff_loc.slice(0, 10)}
                  </text>

                  {/* Route path */}
                  <path
                    d="M 60 138 C 120 124, 155 112, 240 88 C 290 74, 325 72, 352 70"
                    fill="none"
                    stroke="#d6cfc2"
                    strokeWidth="4.5"
                    strokeDasharray="6 6"
                    strokeLinecap="round"
                  />
                  <line
                    x1="60"
                    y1="138"
                    x2={stageInfo.x * 4.2}
                    y2={stageInfo.y * 2.1}
                    stroke="#0d9488"
                    strokeWidth="4.5"
                    strokeLinecap="round"
                  />

                  <circle cx="352" cy="70" r="7" fill="#059669" stroke="#ffffff" strokeWidth="2.5" />

                  {/* Rider animated pin */}
                  <g transform={`translate(${stageInfo.x * 4.2}, ${stageInfo.y * 2.1})`}>
                    <circle r="15" fill="#0d9488" className="rider-pulse" />
                    <circle r="8.5" fill="#0d9488" stroke="#ffffff" strokeWidth="2.5" />
                    <rect x="-46" y="-32" width="92" height="20" rx="10" fill="#1f2937" />
                    <text x="0" y="-18" textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="600">
                      {activeOrder.helper?.nickname} · {stageInfo.remaining_m > 0 ? `${stageInfo.remaining_m}m` : "已到楼下"}
                    </text>
                  </g>
                </svg>
                <div className="flex items-center justify-between border-t border-[#eae4da] bg-white px-3.5 py-2 text-[11px] text-[#6b7280]">
                  <span className="inline-flex items-center gap-1">
                    <MapPin size={12} className="text-brand" />
                    仅展示公共楼栋交接点，保护寝室隐私
                  </span>
                  <span className="font-semibold text-brand tabular-nums">{stageInfo.pct}%</span>
                </div>
              </div>

              {/* Clean 4-step milestone strip */}
              <div className="grid grid-cols-4 gap-1.5 text-center text-[11px]">
                {(["accepted", "picked_up", "en_route", "arrived"] as DeliveryStage[]).map((st) => {
                  const done = STAGE_ORDER.indexOf(deliveryStage) >= STAGE_ORDER.indexOf(st);
                  return (
                    <div
                      key={st}
                      className={cn(
                        "rounded-xl px-1.5 py-2 border font-medium",
                        done
                          ? "border-[#99f6e4] bg-[#f0fdfa] text-[#0f766e]"
                          : "border-[#eae4da] bg-[#faf8f5] text-[#9ca3af]",
                      )}
                    >
                      {st === "accepted" ? "已接单" : st === "picked_up" ? "已取货" : st === "en_route" ? "配送中" : "已送达"}
                    </div>
                  );
                })}
              </div>

              <div className="rounded-xl bg-[#faf8f5] border border-[#eae4da] px-3.5 py-2.5 text-xs flex items-center justify-between">
                <span className="text-[#6b7280]">顺路同学：{activeOrder.helper?.nickname}（{activeOrder.helper?.building}）</span>
                <span className="font-semibold text-brand tabular-nums">{activeOrder.reward_points} 虚拟积分</span>
              </div>
            </section>
          ) : (
            <section className="panel p-5 space-y-4">
              <div className="flex items-center gap-3.5">
                <TuntunAvatar personality={student?.personality} size={54} />
                <div>
                  <h2 className="text-base font-semibold text-[#1f2937]">{agentName}</h2>
                  <p className="text-xs text-[#6b7280] mt-0.5">
                    {student?.building} · {student?.major}
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2.5 text-center">
                <div className="rounded-2xl bg-[#faf8f5] border border-[#eae4da] p-3">
                  <div className="text-[11px] text-[#6b7280]">我的虚拟积分</div>
                  <div className="mt-1 text-xl font-bold tabular-nums text-[#0f766e]">
                    {student?.balance_available ?? 174}
                  </div>
                </div>
                <div className="rounded-2xl bg-[#faf8f5] border border-[#eae4da] p-3">
                  <div className="text-[11px] text-[#6b7280]">校内互助信用</div>
                  <div className="mt-1 text-xl font-bold tabular-nums text-[#1f2937]">
                    {student?.credit_score ?? 93.8}
                  </div>
                </div>
              </div>
              <div className="rounded-2xl bg-[#fffbeb] border border-[#fde68a] px-3.5 py-2.5 text-xs text-[#92400e] leading-relaxed">
                💡 只需对我说一句话，确认托管积分后，我会自动联系附近至多 3 位同学，送达楼下第一时间提醒你！
              </div>
            </section>
          )}

          {/* Recent Campus Mutual-Aid History */}
          <section className="panel p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#1f2937]">最近互助记录</h3>
              <span className="text-xs text-[#6b7280]">{recentOrders.length} 条</span>
            </div>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {orders.isError && <button onClick={()=>orders.refetch()}>加载失败，点击重试</button>}
              {activeOrder && !autoRunning && (activeOrder.status==="negotiating" || (activeOrder.status==="frozen" && deliveryStage!=="arrived")) &&
                <Button disabled={busy} onClick={()=>resumeOrder(activeOrder)}>{activeOrder.status==="negotiating" ? "模拟接单" : "继续推进"} {activeOrder.code}</Button>}
              {recentOrders.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  disabled={busy||autoRunning}
                  onClick={()=>selectRecent(o.id)}
                  className={cn(
                    "w-full text-left rounded-2xl border px-3.5 py-2.5 transition-colors cursor-pointer",
                    activeOrder?.id === o.id
                      ? "border-[#99f6e4] bg-[#f0fdfa]"
                      : "border-[#eae4da] bg-[#faf8f5]/70 hover:bg-white",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-[#1f2937]">{o.title}</span>
                    <Badge
                      tone={
                        o.status === "released" || o.status === "resolved_release" || o.status === "resolved_split"
                          ? "ok"
                          : o.status === "frozen"
                            ? "brand"
                            : o.status === "disputed"
                              ? "danger"
                              : "neutral"
                      }
                    >
                      {o.status==="cancelled" ? "已取消" : o.pickup_issue ? "不可托管" : o.status === "released"
                        ? (o.reviews.some((r) => r.reviewer_id === o.requester?.id) ? "已评价" : "去评价")
                        : o.status === "frozen"
                          ? "配送中"
                          : o.status === "expired_refunded"
                            ? "超时已退"
                            : o.status === "resolved_split"
                              ? "仲裁拆分"
                              : o.status === "resolved_refund"
                                ? "仲裁退回"
                                : o.status === "resolved_release"
                                  ? "仲裁放款"
                                  : o.status === "disputed"
                                    ? "争议中"
                                    : o.status === "awaiting_owner_confirm"
                                      ? "待确认"
                                      : "进行中"}
                    </Badge>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-[#6b7280]">
                    <span className="truncate">{o.dropoff_loc}</span>
                    <span className="tabular-nums font-medium">{o.reward_points} 积分</span>
                  </div>
                  {o.accept_by && <InvitationTimer due={o.accept_by} />}
                </button>
              ))}
            </div>
          </section>
        </aside>}
      </div>
    </div>
  );
}

type SubmitReview = (order: HelpOrder, rating: number, comment: string, writeDiary: boolean) => void;

function OrderRating({ order, busy, submit }: { order: HelpOrder; busy: boolean; submit: SubmitReview }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [writeDiary, setWriteDiary] = useState(false);
  const saved = order.reviews.find((r) => r.reviewer_id === order.requester?.id);
  if (saved) return (
    <div className="space-y-1">
      <Badge tone="ok">已评价 · {saved.rating} 星</Badge>
      {saved.comment && <p className="break-all text-sm">{saved.comment}</p>}
    </div>
  );
  const labels = ["请选择星级", "很不满意", "不满意", "一般", "满意", "非常满意"];
  return (
    <form className="w-full max-w-sm space-y-2 pt-1 text-left" onSubmit={(e) => {
      e.preventDefault();
      if (rating && !busy) submit(order, rating, comment, writeDiary);
    }}>
      <div className="flex flex-wrap items-center justify-center" role="group" aria-label="互助评分">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" aria-label={n + " 星"} aria-pressed={rating === n} disabled={busy}
            onClick={() => setRating(n)} className="cursor-pointer rounded-lg p-2 hover:bg-amber-50 focus-visible:outline-2">
            <Star size={24} className={n <= rating ? "fill-amber-400 text-amber-500" : "text-slate-400"} />
          </button>
        ))}
        <span aria-live="polite" className="text-xs text-slate-700">{rating ? rating + " 星 · " : ""}{labels[rating]}</span>
      </div>
      <textarea aria-label="互助评语" value={comment} onChange={(e) => setComment(e.target.value)} disabled={busy}
        className="block w-full rounded-xl border border-slate-200 bg-white p-2 text-sm text-slate-800" rows={2}
        maxLength={300} placeholder="说说这次体验（可选）" />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="flex items-center gap-1 text-xs text-slate-600">
          <input type="checkbox" checked={writeDiary} onChange={(e) => setWriteDiary(e.target.checked)} disabled={busy} />
          同时生成日记
        </label>
        <Button type="submit" size="sm" disabled={busy || !rating}>提交评价</Button>
      </div>
    </form>
  );
}

function ConsumerBubble({
  item,
  student,
  liveOrder,
  onCancel,
  busy,
  onApprove,
  onConfirmReceipt,
  onQuickReview,
  onSwitchPersonality,
  onGoDiary,
}: {
  item: ChatItem;
  student: StudentProfile | undefined;
  liveOrder?: HelpOrder;
  onCancel: (order: HelpOrder)=>void;
  busy: boolean;
  onApprove: (order: HelpOrder, simulate?: boolean) => void;
  onConfirmReceipt: (order: HelpOrder) => void;
  onQuickReview: SubmitReview;
  onSwitchPersonality: (key: PersonalityKey, targetOrderId?: number) => void;
  onGoDiary: () => void;
}) {


  // User message (right side)
  if (item.side === "user") {
    return (
      <div className="flex justify-end items-start gap-2.5">
        <div className="max-w-[78%] space-y-1 text-right">
          <div className="text-[11px] text-[#6b7280]">
            {item.sender} · {item.time}
          </div>
          <div className="inline-block rounded-2xl rounded-tr-sm bg-[#0d9488] px-4 py-2.5 text-left text-sm leading-relaxed text-white shadow-2xs">
            {item.text}
          </div>
        </div>
        <div className="h-9 w-9 shrink-0 rounded-full bg-[#1f2937] text-white flex items-center justify-center text-xs font-semibold">
          {item.sender.slice(0, 1)}
        </div>
      </div>
    );
  }

  // Centered arrival / completion notification card
  if (item.side === "notice") {
    return (
      <div className="flex justify-center">
        <div className="w-full max-w-[92%] rounded-2xl border border-[#a7f3d0] bg-white p-4 shadow-xs space-y-3">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#047857]">
              {item.kind === "arrived" ? <BellRing size={15} /> : <CheckCircle2 size={15} />}
              {item.sender}
            </span>
            <span className="text-[11px] text-[#9ca3af]">{item.time}</span>
          </div>
          <p className="text-sm font-semibold text-[#1f2937] whitespace-pre-line">
            <TypewriterText text={item.text} animate={Boolean(item.animate)} />
          </p>
          {item.subtext && <p className="text-xs text-[#6b7280]">{item.subtext}</p>}

          {item.kind === "arrived" && liveOrder && liveOrder.status === "frozen" && (
            <Button size="sm" disabled={busy} onClick={() => onConfirmReceipt(liveOrder)}>
              <CheckCircle2 size={14} />
              确认收到并放款 {liveOrder.reward_points} 积分
            </Button>
          )}

          {item.kind === "review" && liveOrder && (
            <OrderRating key={liveOrder.id} order={liveOrder} busy={busy} submit={onQuickReview} />
          )}
        </div>
      </div>
    );
  }

  // Left side: My Tuntun OR Neighbor Tuntun bubble
  const isNeighbor = item.side === "neighbor";
  return (
    <div className="flex items-start gap-2.5">
      {isNeighbor ? (
        <div className="h-9 w-9 shrink-0 rounded-full bg-[#fffbeb] border border-[#fde68a] text-[#b45309] flex items-center justify-center text-xs font-bold">
          {item.sender.slice(0, 2)}
        </div>
      ) : (
        <TuntunAvatar personality={student?.personality} size={36} />
      )}

      <div className="max-w-[82%] space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[#6b7280]">
          <span className="font-semibold text-[#374151]">{item.sender}</span>
          {item.badge && (
            <span className="rounded-full bg-[#f0fdfa] border border-[#99f6e4] px-2 py-0.5 text-[10px] font-medium text-[#0f766e]">
              {item.badge}
            </span>
          )}
          <span>{item.time}</span>
        </div>

        <div
          className={cn(
            "rounded-2xl rounded-tl-sm border px-4 py-3 text-sm leading-relaxed shadow-2xs space-y-3",
            isNeighbor
              ? "border-[#fde68a] bg-[#fffdf7] text-[#1f2937]"
              : "border-[#eae4da] bg-white text-[#1f2937]",
          )}
        >
          {item.agentTrace && item.agentTrace.length > 0 && (
            <div className="space-y-1.5 rounded-xl border border-teal-100 bg-teal-50/70 px-2.5 py-2 text-[11px] text-teal-900">
              {item.agentTrace.map((step, i) => (
                <div key={i} className="space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Sparkles size={12} className="shrink-0 text-teal-600" />
                    <span className="font-semibold">
                      {step.mode === "llm-tool" ? "AI 智能体调用" : "本地知识库检索"} · {step.label}
                    </span>
                    <span className="text-teal-700">{step.summary}</span>
                  </div>
                  {step.sources.length > 0 && (
                    <div className="flex flex-wrap gap-1 pl-4">
                      {step.sources.map((src) => (
                        <span key={src} className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-teal-800 border border-teal-200/80">
                          {src}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
          <p className="whitespace-pre-line">
            <TypewriterText text={item.text} animate={Boolean(item.animate)} />
          </p>
          {item.subtext && <p className="text-xs text-[#6b7280]">{item.subtext}</p>}

          {/* Single-click Approval & Escrow Card (ONLY click needed before delivery!) */}
          {item.kind === "approval" && liveOrder && (
            <div className="rounded-2xl border border-[#99f6e4] bg-[#f0fdfa]/75 p-3.5 space-y-2.5">
              <div className="font-semibold text-sm text-teal-900">{liveOrder.code} · {liveOrder.item_desc}</div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <span className="text-[#6b7280]">取件：</span>
                  <span className="font-medium text-[#1f2937]">{liveOrder.pickup_loc}</span>
                </div>
                <div>
                  <span className="text-[#6b7280]">送到：</span>
                  <span className="font-medium text-[#1f2937]">{liveOrder.dropoff_loc}</span>
                </div>
                <div>
                  <span className="text-[#6b7280]">时间：</span>
                  <span className="font-medium text-[#1f2937]">{liveOrder.deadline_text}</span>
                </div>
                <div>
                  <span className="text-[#6b7280]">托管积分：</span>
                  <span className="font-bold text-[#0f766e] tabular-nums">{liveOrder.reward_points} 虚拟积分</span>
                </div>
              </div>
              {liveOrder.status==="awaiting_owner_confirm" ? <>
                <p className="text-[11px] text-teal-800">{liveOrder.pickup_issue || "确认即同意托管积分、公开交接点并在楼下见面"}</p>
                <Button className="w-full rounded-xl" disabled={busy || !!liveOrder.pickup_issue} onClick={()=>onApprove(liveOrder)}>
                  确认托管 {liveOrder.reward_points} 积分，等待接单
                </Button>
                <p className="text-xs text-teal-800">首次邀约满 30 秒无人接单，积分自动全额退回。</p>
                <Button variant="secondary" className="w-full rounded-xl" disabled={busy || !!liveOrder.pickup_issue} onClick={()=>onApprove(liveOrder,true)}>
                  确认托管并模拟接单、送达
                </Button>
                <Button variant="secondary" className="w-full rounded-xl" disabled={busy} onClick={()=>onCancel(liveOrder)}>取消心愿单</Button>
              </> : liveOrder.status==="cancelled" ? <Badge tone="neutral">已取消 · 未托管积分</Badge>
              : liveOrder.accept_by ? <InvitationTimer due={liveOrder.accept_by} />
              : liveOrder.status==="expired_refunded" ? <Badge tone="neutral">{liveOrder.resolution_note}</Badge>
              : <Badge tone="ok">{liveOrder.status==="frozen"||liveOrder.status==="negotiating" ? "已确认并托管积分" : "审批已结束"}</Badge>}
            </div>
          )}

          {/* Friendly 3-candidate card (zero jargon!) */}
          {item.kind === "neighbors" && liveOrder && liveOrder.candidates.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-3 pt-1">
              {liveOrder.candidates.map((c) => (
                <div key={c.student_id} className="rounded-xl border border-[#eae4da] bg-[#faf8f5] p-2.5 text-xs space-y-1">
                  <div className="font-semibold text-[#1f2937]">{c.agent_name}</div>
                  <div className="text-[11px] text-[#6b7280]">{c.building} · 信用 {c.credit_score}</div>
                  <div className="text-[10px] text-[#0f766e] truncate">{c.willing_tags.slice(0, 2).join(" / ")}</div>
                </div>
              ))}
            </div>
          )}

          {/* Interactive 3-Personality Switcher Card */}
          {item.kind === "personality_picker" && (
            <div className="grid gap-2 sm:grid-cols-3 pt-1">
              {(
                [
                  {
                    key: "warm" as PersonalityKey,
                    title: "暖心学姐型 · 糯米豚",
                    sample: "“到楼下啦，慢慢来，路上注意安全呀～”",
                  },
                  {
                    key: "efficient" as PersonalityKey,
                    title: "效率极客型 · 闪电豚",
                    sample: "“已到楼下。请核对物品，确认收货。”",
                  },
                  {
                    key: "energetic" as PersonalityKey,
                    title: "元气社牛型 · 元气豚",
                    sample: "“搭子，顺利抵达！快来楼下碰个面！”",
                  },
                ]
              ).map((opt) => {
                const selected = student?.personality === opt.key;
                return (
                  <button
                    key={opt.key}
                    type="button"
                    aria-pressed={selected}
                    disabled={busy || selected}
                    onClick={() => onSwitchPersonality(opt.key, item.orderId)}
                    className={cn(
                      "rounded-2xl border p-2.5 text-left transition-colors cursor-pointer space-y-1.5",
                      selected
                        ? "border-[#0d9488] bg-[#f0fdfa]"
                        : "border-[#eae4da] bg-[#faf8f5] hover:border-[#99f6e4] hover:bg-white",
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <TuntunAvatar personality={opt.key} size={30} />
                      <span className="text-xs font-semibold text-[#1f2937] leading-tight">{opt.title}</span>
                    </div>
                    <p className="text-[11px] text-[#6b7280] leading-snug">{opt.sample}</p>
                    <span className="inline-block text-[10px] font-semibold text-[#0f766e]">
                      {selected ? "当前性格 ✓" : item.orderId ? "切换并重写日记 →" : "选择此性格 →"}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          {/* Grounded Tuntun Diary Card with 1-click PNG Share Image Export */}
          {item.kind === "diary" && item.diary && (
            <DiaryShareBubbleCard diary={item.diary} onGoDiary={onGoDiary} />
          )}
        </div>
      </div>
    </div>
  );
}

function TypewriterText({ text, animate }: { text: string; animate: boolean }) {
  const [shown, setShown] = useState(animate ? 0 : text.length);

  useEffect(() => {
    if (!animate) {
      setShown(text.length);
      return;
    }
    setShown(0);
    // Adaptive speed: finishes comfortably within ~0.5-1.1s regardless of length
    const step = Math.max(1, Math.ceil(text.length / 42));
    const timer = window.setInterval(() => {
      setShown((prev) => {
        if (prev + step >= text.length) {
          window.clearInterval(timer);
          return text.length;
        }
        return prev + step;
      });
    }, 22);
    return () => window.clearInterval(timer);
  }, [text, animate]);

  const typing = animate && shown < text.length;
  return (
    <>
      {text.slice(0, shown)}
      {typing && <span className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulse rounded-xs bg-[#0d9488] align-middle" />}
    </>
  );
}

function downloadDiaryPng(diary: TuntunDiary) {
  const w = 900;
  const h = 1120;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  // Warm journal background
  ctx.fillStyle = "#faf6ee";
  ctx.fillRect(0, 0, w, h);

  // Inner cream paper card
  const drawRoundRect = (x: number, y: number, rw: number, rh: number, r: number) => {
    ctx.beginPath();
    ctx.roundRect(x, y, rw, rh, r);
  };
  ctx.fillStyle = "#fffdf7";
  ctx.strokeStyle = "#e8dcc8";
  ctx.lineWidth = 3;
  drawRoundRect(42, 42, w - 84, h - 84, 28);
  ctx.fill();
  ctx.stroke();

  // Header accent strip
  const accent = diary.personality === "efficient" ? "#0284c7" : diary.personality === "energetic" ? "#d97706" : "#0d9488";
  ctx.fillStyle = accent;
  drawRoundRect(78, 78, 128, 34, 17);
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.font = "600 17px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("豚豚日记手账", 94, 101);

  // Cute vector mascot badge painted cleanly on canvas
  ctx.save();
  ctx.translate(745, 132);
  ctx.fillStyle = "#f0fdfa";
  ctx.strokeStyle = "#99f6e4";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(0, 0, 56, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#e6b884";
  ctx.strokeStyle = "#7c4a21";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(-22, -22, 11, 0, Math.PI * 2);
  ctx.arc(22, -22, 11, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.ellipse(0, 6, 36, 30, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#f7dec0";
  ctx.beginPath();
  ctx.ellipse(0, 14, 19, 13, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#2c1d11";
  ctx.beginPath();
  ctx.arc(-13, 0, 4, 0, Math.PI * 2);
  ctx.arc(13, 0, 4, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Title & personality subtitle
  ctx.fillStyle = "#1f2937";
  ctx.font = "700 32px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText(diary.title.slice(0, 22), 78, 162);
  ctx.fillStyle = "#6b7280";
  ctx.font = "500 18px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText(`${diary.personality_name}  ·  校园顺路互助记录`, 78, 198);

  // Dashed divider
  ctx.strokeStyle = "#e8dcc8";
  ctx.setLineDash([8, 6]);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(78, 224);
  ctx.lineTo(w - 78, 224);
  ctx.stroke();
  ctx.setLineDash([]);

  // Wrapped body text
  const drawWrapped = (text: string, x: number, y: number, maxW: number, lh: number, font: string, color: string) => {
    ctx.font = font;
    ctx.fillStyle = color;
    let curY = y;
    for (const para of text.split("\n")) {
      if (!para.trim()) {
        curY += lh * 0.55;
        continue;
      }
      let line = "";
      for (const ch of para) {
        if (ctx.measureText(line + ch).width > maxW) {
          ctx.fillText(line, x, curY);
          line = ch;
          curY += lh;
        } else {
          line += ch;
        }
      }
      if (line) {
        ctx.fillText(line, x, curY);
        curY += lh;
      }
    }
    return curY;
  };

  let nextY = drawWrapped(
    diary.body_markdown,
    78,
    270,
    w - 156,
    36,
    "400 22px 'PingFang SC', 'Microsoft YaHei', sans-serif",
    "#374151",
  );

  // Timeline section
  nextY = Math.max(nextY + 26, 560);
  ctx.fillStyle = accent;
  ctx.font = "700 22px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("互助足迹", 78, nextY);
  nextY += 34;

  for (const step of diary.timeline.slice(0, 5)) {
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.arc(88, nextY - 6, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#896849";
    ctx.font = "600 18px 'PingFang SC', 'Microsoft YaHei', sans-serif";
    ctx.fillText(step.time, 108, nextY);
    const cleanEvent = step.event.replace(/^\[[a-z._]+\]\s*/i, "");
    nextY = drawWrapped(
      cleanEvent,
      174,
      nextY,
      w - 252,
      28,
      "400 18px 'PingFang SC', 'Microsoft YaHei', sans-serif",
      "#4b5563",
    );
    nextY += 12;
  }

  // Footer compliance line
  ctx.fillStyle = "#896849";
  ctx.font = "400 16px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("武汉市青年卡 · 豚豚校园互助 ｜ AI 辅助生成标识 ｜ 原创示意形象仅用于本题", 78, h - 76);

  const a = document.createElement("a");
  a.href = canvas.toDataURL("image/png");
  a.download = `tuntun-diary-${diary.personality}.png`;
  a.click();
}

function DiaryShareBubbleCard({ diary, onGoDiary }: { diary: TuntunDiary; onGoDiary: () => void }) {
  const [exported, setExported] = useState(false);
  return (
    <div className="rounded-2xl border border-[#ebdfcd] bg-[#fffdf6] p-4 space-y-3 text-[#49382e]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <TuntunAvatar personality={diary.personality} size={42} />
          <div className="min-w-0">
            <div className="text-[11px] text-[#896849]">豚豚日记 · {diary.personality_name}</div>
            <div className="truncate text-sm font-bold text-[#3a281f]">{diary.title}</div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            size="sm"
            onClick={() => {
              downloadDiaryPng(diary);
              setExported(true);
            }}
          >
            <Download size={13} />
            {exported ? "已保存分享图 ✓" : "一键导出分享图片"}
          </Button>
          <Button size="sm" variant="secondary" onClick={onGoDiary}>
            全部样例
          </Button>
        </div>
      </div>

      <p className="whitespace-pre-line border-y border-dashed border-[#ebdfcd] py-3 text-xs leading-relaxed text-[#49382e]">
        {diary.body_markdown}
      </p>

      <div className="space-y-1.5">
        <div className="text-[11px] font-semibold text-[#896849]">互助足迹</div>
        {diary.timeline.slice(0, 5).map((t, idx) => (
          <div key={idx} className="flex items-start gap-2 text-xs">
            <span className="tabular-nums font-medium text-[#896849] shrink-0">{t.time}</span>
            <span className="text-[#49382e]">{t.event.replace(/^\[[a-z._]+\]\s*/i, "")}</span>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[10px] text-[#896849]">
        <span>武汉市青年卡 · 豚豚校园互助 ｜ AI 辅助生成标识 ｜ 原创示意形象仅用于本题</span>
        <Badge tone="ok">隐私零泄露</Badge>
      </div>
    </div>
  );
}

