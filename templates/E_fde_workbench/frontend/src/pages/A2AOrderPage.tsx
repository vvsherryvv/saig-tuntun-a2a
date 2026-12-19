import { InvitationTimer } from "../components/InvitationTimer";
import { useEffect, useRef, useState } from "react";
import {
  BellRing,
  Braces,
  CheckCircle2,
  Copy,
  MapPin,
  MessageSquare,
  Navigation,
  Play,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Badge, Button, cn, ErrorBanner, Modal, Spinner } from "../components/ui";
import {
  tuntunApi as api,
  type A2AMessage,
  type HelpOrder,
  type ParsedTaskCard,
  type StudentProfile,
} from "../tuntun-api";

type Props = { activeStudentId: number; students: StudentProfile[] };
type DeliveryStage = "accepted" | "picked_up" | "en_route" | "arrived" | "completed";

const field =
  "block w-full min-w-0 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-[#20242b]";
const panel = "panel min-w-0 space-y-4 p-5";

const presets = [
  "帮我从东园食堂一楼带一份热干面加卤蛋到枫园2栋北门，12:30前，给6积分",
  "帮我从南门菜鸟驿站拿我的快递到枫园5栋大厅，18:00前，8积分",
  "去图书馆咖啡角带一杯冰美式到桂园2栋楼下，半小时内，7积分",
];
const statuses: Record<HelpOrder["status"], string> = {
  cancelled: "已取消 · 未托管",
  awaiting_owner_confirm: "待主人确认",
  negotiating: "协商中",
  frozen: "配送中 · 待收货",
  released: "已放款",
  expired_refunded: "超时已退",
  disputed: "争议中",
  resolved_refund: "仲裁全退",
  resolved_release: "仲裁放款",
  resolved_split: "仲裁拆分",
};
const fields = {
  category: "类别",
  item_desc: "物品",
  pickup_loc: "取件地点",
  dropoff_loc: "交接地点",
  deadline_text: "送达时间",
};
const json = (data: unknown) => JSON.stringify(data, null, 2);
const pre = "rounded-lg bg-slate-50 p-3 text-xs whitespace-pre-wrap break-all font-mono";

const STAGE_ORDER: DeliveryStage[] = ["accepted", "picked_up", "en_route", "arrived", "completed"];
const STAGE_INFO: Record<
  DeliveryStage,
  { label: string; x: number; y: number; remaining_m: number; eta_min: number; pct: number }
> = {
  accepted: { label: "已接单出发", x: 14, y: 66, remaining_m: 520, eta_min: 12, pct: 12 },
  picked_up: { label: "已到点取件", x: 32, y: 54, remaining_m: 360, eta_min: 8, pct: 40 },
  en_route: { label: "校园配送途中", x: 58, y: 42, remaining_m: 140, eta_min: 3, pct: 74 },
  arrived: { label: "已抵达楼下交接点", x: 84, y: 34, remaining_m: 0, eta_min: 0, pct: 100 },
  completed: { label: "已确认收货放款", x: 84, y: 34, remaining_m: 0, eta_min: 0, pct: 100 },
};

function deriveDeliveryStage(order: HelpOrder): DeliveryStage {
  if (order.status === "released") return "completed";
  let stage: DeliveryStage = "accepted";
  for (const m of order.messages) {
    if (m.msg_type === "task.arrived") stage = "arrived";
    else if (m.msg_type === "task.location_update") {
      const s = m.payload?.stage;
      if (s === "en_route" && stage !== "arrived") stage = "en_route";
      else if (s === "picked_up" && stage === "accepted") stage = "picked_up";
    }
  }
  return stage;
}

export default function A2AOrderPage(props: Props) {
  return <Workspace key={props.activeStudentId} {...props} />;
}

function Workspace({ activeStudentId: id, students }: Props) {
  const student = students.find((s) => s.id === id);
  const [prompt, setPrompt] = useState(presets[0]);
  const [card, setCard] = useState<ParsedTaskCard>();
  const [orders, setOrders] = useState<HelpOrder[]>([]);
  const [selected, select] = useState<number>();
  const [raw, setRaw] = useState(false);
  const [open, setOpen] = useState(false);
  const [protocol, setProtocol] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [autoSimulating, setAutoSimulating] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [error, setError] = useState("");
  const chatBoxRef = useRef<HTMLDivElement>(null);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError(e instanceof Error ? e.message : "操作失败，请重试");
    } finally {
      setBusy(false);
    }
  }

  const order =
    orders.find((o) => o.id === selected) ??
    orders.find((o) => o.status === "frozen") ??
    orders.find((o) => o.requester?.id === id) ??
    orders[0];

  useEffect(() => {
    if (busy || !orders.some(o => o.status === "negotiating")) return;
    const timer = window.setTimeout(() => {
      run(async () => setOrders(await api.listOrders()));
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [orders, busy]);
  const refresh = () => run(async () => setOrders(await api.listOrders()));
  useEffect(() => {
    refresh();
  }, []);

  useEffect(() => {
    if (chatBoxRef.current) {
      chatBoxRef.current.scrollTop = chatBoxRef.current.scrollHeight;
    }
  }, [order?.messages.length]);

  function change(action: () => Promise<HelpOrder>, notifyText?: string) {
    run(async () => {
      const next = await action();
      setOrders((prev) => [next, ...prev.filter((o) => o.id !== next.id)]);
      select(next.id);
      if (notifyText) setToastMsg(notifyText);
    });
  }

  async function runAutoDelivery(targetOrder: HelpOrder) {
    if (autoSimulating || targetOrder.status !== "frozen") return;
    setAutoSimulating(true);
    setError("");
    try {
      const current = deriveDeliveryStage(targetOrder);
      const steps: ("picked_up" | "en_route" | "arrived")[] = [];
      if (STAGE_ORDER.indexOf(current) < STAGE_ORDER.indexOf("picked_up")) steps.push("picked_up");
      if (STAGE_ORDER.indexOf(current) < STAGE_ORDER.indexOf("en_route")) steps.push("en_route");
      if (STAGE_ORDER.indexOf(current) < STAGE_ORDER.indexOf("arrived")) steps.push("arrived");
      for (const st of steps) {
        const next = await api.advanceDelivery(targetOrder.id, st);
        setOrders((prev) => [next, ...prev.filter((o) => o.id !== next.id)]);
        select(next.id);
        if (st === "arrived") {
          setToastMsg(
            `送达通知：${next.helper?.agent_name ?? "骑手豚豚"}已抵达「${next.dropoff_loc}」，请主人下楼取货并确认放款！`,
          );
        } else {
          await new Promise((r) => setTimeout(r, 950));
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "配送模拟失败");
    } finally {
      setAutoSimulating(false);
    }
  }

  function edit(value: string) {
    setPrompt(value);
    setCard(undefined);
  }

  const cap = Math.min(50, student?.single_limit ?? 50, card?.single_cap ?? 50);
  const deliveryStage = order ? deriveDeliveryStage(order) : "accepted";
  const showArrivedBanner = order && order.status === "frozen" && deliveryStage === "arrived";

  return (
    <div className="space-y-5 text-sm tabular-nums">
      <header className="flex flex-wrap items-center gap-3">
        <Badge tone="brand">#11 · S级 100分</Badge>
        <h1 className="text-xl font-semibold">A2A 互助单全流程</h1>
        <Badge className="whitespace-normal">
          全部虚拟同学 · 虚拟积分单笔≤50 · 关键决定主人确认
        </Badge>
        <Button
          variant="secondary"
          disabled={busy}
          className="ml-auto"
          onClick={() => {
            setOpen(true);
            setCopied(false);
            setProtocol("");
            run(async () => setProtocol(json(await api.protocol())));
          }}
        >
          <Braces size={16} />
          查看 A2A 协议
        </Button>
      </header>

      <Modal open={open} onOpenChange={setOpen} title="A2A 协议规范" description="/api/tuntun/protocol">
        <ErrorBanner message={error} />
        {protocol ? (
          <>
            <pre className={pre + " max-h-[55vh] overflow-auto"}>{protocol}</pre>
            <Button
              className="mt-3"
              onClick={() =>
                run(async () => {
                  await navigator.clipboard.writeText(protocol);
                  setCopied(true);
                })
              }
            >
              <Copy size={15} />
              {copied ? "已复制" : "复制 JSON"}
            </Button>
          </>
        ) : (
          busy && <Spinner />
        )}
      </Modal>

      <ErrorBanner message={error} />

      {/* Live Arrival / Delivery Notification Toast Banner */}
      {(showArrivedBanner || toastMsg) && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#abefc6] bg-[#ecfdf3] px-4 py-3 text-sm text-[#067647] shadow-xs"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#067647] text-white">
              <BellRing size={16} />
            </span>
            <div className="min-w-0">
              <p className="font-semibold">
                {showArrivedBanner
                  ? `送达通知：${order.helper?.agent_name ?? "接单骑手"}已携「${order.item_desc}」抵达【${order.dropoff_loc}】`
                  : toastMsg}
              </p>
              <p className="text-xs text-[#067647]/85">
                {showArrivedBanner
                  ? `已通过 A2A 协议（task.arrived）通知主人 ${order.requester?.nickname ?? ""} 下楼交接，确认无误后可一键放款 ${order.reward_points} 虚拟积分。`
                  : "消息已实时写入 A2A 协议气泡总线。"}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {showArrivedBanner && (
              <Button
                size="sm"
                disabled={busy}
                onClick={() =>
                  change(
                    async () => {
                      await api.releaseEscrow(order.id);
                      return api.getOrder(order.id);
                    },
                    `已确认收货并放款 ${order.reward_points} 虚拟积分至 ${order.helper?.nickname ?? "骑手"}！`,
                  )
                }
              >
                <CheckCircle2 size={14} />
                立即确认收货并放款
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setToastMsg(null)}>
              知道了
            </Button>
          </div>
        </div>
      )}

      {/* One-sentence Request Composer */}
      <fieldset className={panel} disabled={busy}>
        <h2 className="font-semibold">一句话发起互助 · {student?.nickname}</h2>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => setCard(await api.parseOrder(id, prompt.trim())));
          }}
        >
          <input
            aria-label="互助需求"
            className={field + " flex-1 basis-64"}
            value={prompt}
            onChange={(e) => edit(e.target.value)}
            required
          />
          <Button disabled={!student || !prompt.trim()}>解析任务卡</Button>
        </form>
        <div className="flex flex-wrap gap-2">
          {presets.map((p, i) => (
            <Button key={p} title={p} variant="secondary" size="sm" onClick={() => edit(p)}>
              {["东园热干面 · 6 分", "南门取快递 · 8 分", "图书馆冰美式 · 7 分"][i]}
            </Button>
          ))}
        </div>
        {card && (
          <form
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
            onSubmit={(e) => {
              e.preventDefault();
              const { category, item_desc, pickup_loc, dropoff_loc, deadline_text, reward_points } = card;
              change(async () => {
                const created = await api.createOrder({
                  requester_id: id,
                  raw_prompt: prompt,
                  category,
                  item_desc,
                  pickup_loc,
                  dropoff_loc,
                  deadline_text,
                  reward_points,
                });
                edit("");
                return created;
              });
            }}
          >
            <h3 className="col-span-full font-semibold">{card.title} · 核对任务卡</h3>
            {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => (
              <label key={k}>
                {fields[k]}
                <input
                  required
                  pattern=".*\S.*"
                  className={field}
                  value={card[k]}
                  onChange={(e) => setCard({ ...card, [k]: e.target.value })}
                />
              </label>
            ))}
            <label>
              虚拟积分（上限 {cap}）
              <input
                className={field}
                type="number"
                required
                min=".01"
                step=".01"
                max={cap}
                value={card.reward_points || ""}
                onChange={(e) => setCard({ ...card, reward_points: Number(e.target.value) })}
              />
            </label>
            <Button>发起 A2A 互助单</Button>
          </form>
        )}
      </fieldset>

      {/* Orders Strip */}
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">互助单 · {orders.length}</h2>
        <Button size="sm" variant="ghost" disabled={busy} onClick={refresh}>
          <RefreshCw size={14} />
          刷新
        </Button>
      </div>
      <div className="flex gap-2 overflow-x-auto p-1">
        {orders.map((o) => (
          <button
            key={o.id}
            disabled={busy}
            aria-pressed={order === o}
            onClick={() => {
              select(o.id);
              setToastMsg(null);
            }}
            className="flex shrink-0 cursor-pointer items-center gap-3 rounded-xl border border-gray-200 bg-white p-3 aria-pressed:border-[var(--brand)] aria-pressed:bg-[var(--brand-soft)]"
          >
            <span className="font-mono text-xs">{o.code}</span>
            <Badge tone={order === o ? "brand" : "neutral"}>{o.pickup_issue ? "不可托管" : statuses[o.status]}</Badge>
            <span className="font-medium">{o.reward_points} 分</span>
          </button>
        ))}
      </div>

      {/* Rider Live Campus Location Map (shown whenever a helper has accepted) */}
      {order && order.helper && (
        <RiderLocationPanel
          order={order}
          stage={deliveryStage}
          busy={busy || autoSimulating}
          autoSimulating={autoSimulating}
          onStep={(nextStage) =>
            change(
              () => api.advanceDelivery(order.id, nextStage),
              nextStage === "arrived"
                ? `送达通知：${order.helper?.agent_name}已抵达「${order.dropoff_loc}」，请主人确认收货！`
                : undefined,
            )
          }
          onAutoPlay={() => runAutoDelivery(order)}
        />
      )}

      {!order ? (
        busy ? (
          <Spinner />
        ) : (
          <p className={panel}>暂无互助单，选择上方示例并解析任务卡即可开始。</p>
        )
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[0.95fr_1.55fr_0.95fr]">
          <Task key={order.id} order={order} busy={busy} change={change} />

          {/* Center: Chat-Bubble A2A Message Bus */}
          <section className={panel}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 font-semibold">
                <MessageSquare size={17} className="text-brand" />
                A2A 协同对话气泡 · {order.messages.length}
              </h2>
              <div className="flex flex-wrap gap-1">
                {["聊天气泡视图", "原始 A2A JSON 视图"].map((label, i) => (
                  <Button
                    key={label}
                    size="sm"
                    variant={raw === !!i ? "primary" : "ghost"}
                    onClick={() => setRaw(!!i)}
                  >
                    {label}
                  </Button>
                ))}
              </div>
            </div>

            <div
              ref={chatBoxRef}
              className="max-h-[620px] overflow-y-auto rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-4 space-y-3.5"
            >
              {raw ? (
                <pre className={pre}>{json(order.messages)}</pre>
              ) : (
                order.messages.map((m) => <ChatBubble key={m.id} msg={m} order={order} />)
              )}
            </div>
          </section>

          {/* Right: Online Candidate Tuntun Agents */}
          <section className={panel}>
            <h2 className="flex items-center gap-2 font-semibold">
              <Users size={17} className="text-brand" />
              在线候选豚豚 · {order.candidates.length}
            </h2>
            {!order.candidates.length && <p className="text-[#667085]">暂无候选，派单后显示匹配结果。</p>}
            {order.candidates.map((c) => {
              const isChosen = order.helper?.id === c.student_id;
              return (
                <article
                  key={c.student_id}
                  className={cn(
                    "space-y-2 rounded-xl border p-4",
                    isChosen ? "border-[var(--brand)] bg-[var(--brand-soft)]/60" : "border-gray-200 bg-white",
                  )}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <b className="flex items-center gap-1.5">
                      {c.agent_name}
                      {isChosen && <Badge tone="ok">已接单骑手</Badge>}
                    </b>
                    <Badge tone="brand">信用 {c.credit_score}</Badge>
                  </div>
                  <p>
                    {c.nickname} · {c.building}
                  </p>
                  <p className="text-xs text-[#667085]">空闲时段 · {c.free_slots.join("、") || "未填写"}</p>
                  <div className="flex flex-wrap gap-1">
                    {c.willing_tags.map((t) => (
                      <Badge key={t}>{t}</Badge>
                    ))}
                  </div>
                  {order.status === "negotiating" && (
                    <Button
                      size="sm"
                      disabled={busy}
                      onClick={() => change(() => api.acceptOrder(order.id, c.student_id))}
                    >
                      模拟对方主人确认接单
                    </Button>
                  )}
                </article>
              );
            })}
            {order.accept_by && <InvitationTimer due={order.accept_by} />}
            {order.status === "expired_refunded" && <p>{order.resolution_note}</p>}
            {order.status === "negotiating" && (
              <Button disabled={busy} variant="secondary" onClick={() => change(() => api.nextRound(order.id))}>
                本轮无人接单 → 扩大第 {order.current_round + 1} 轮
              </Button>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function ChatBubble({ msg: m, order }: { msg: A2AMessage; order: HelpOrder }) {
  const reqAgent = order.requester?.agent_name ?? "";
  const reqNick = order.requester?.nickname ?? "";
  const isRequesterSide =
    m.from_agent === reqAgent ||
    m.from_agent.includes(reqNick) ||
    m.from_agent.startsWith("主人·");
  const isArrival = m.msg_type === "task.arrived";
  const isLocation = m.msg_type === "task.location_update";
  const isGate = m.msg_type === "human.approval_request" || m.msg_type === "human.approval_response";
  const isComplete = m.msg_type === "task.complete";
  const timeStr = m.created_at?.slice(11, 16) || "";

  // Centered system / arrival / gate notification pill bubble
  if (isArrival || isComplete) {
    return (
      <div className="flex justify-center">
        <div
          className={cn(
            "w-full max-w-[92%] rounded-2xl border px-4 py-3 text-xs shadow-2xs space-y-1.5",
            isArrival
              ? "border-[#abefc6] bg-[#ecfdf3] text-[#067647]"
              : "border-[#bfdbfe] bg-[#eff6ff] text-[#1e40af]",
          )}
        >
          <div className="flex items-center justify-between gap-2 font-semibold">
            <span className="inline-flex items-center gap-1.5">
              {isArrival ? <BellRing size={14} /> : <CheckCircle2 size={14} />}
              {isArrival ? "实时送达通知 · task.arrived" : "订单结算闭环 · task.complete"}
            </span>
            <span className="opacity-70">{timeStr}</span>
          </div>
          <p className="text-sm leading-relaxed font-medium">{m.summary}</p>
          <details className="pt-0.5">
            <summary className="cursor-pointer opacity-80">查看 A2A 载荷 JSON</summary>
            <pre className={pre + " mt-1.5 text-[#20242b]"}>{json(m.payload)}</pre>
          </details>
        </div>
      </div>
    );
  }

  return (
    <div className={cn("flex items-start gap-2.5", isRequesterSide ? "flex-row-reverse" : "flex-row")}>
      <div
        className={cn(
          "h-8 w-8 shrink-0 rounded-full flex items-center justify-center text-[11px] font-bold border",
          isRequesterSide
            ? "bg-brand text-white border-brand"
            : isLocation
              ? "bg-[#ecfdf3] text-[#067647] border-[#abefc6]"
              : "bg-white text-[#344054] border-[#d0d5dd]",
        )}
      >
        {isLocation ? <Navigation size={13} /> : m.from_agent.slice(0, 2)}
      </div>

      <div className={cn("max-w-[82%] space-y-1", isRequesterSide ? "items-end text-right" : "items-start text-left")}>
        <div
          className={cn(
            "flex flex-wrap items-center gap-1.5 text-[11px] text-[#667085]",
            isRequesterSide ? "justify-end" : "justify-start",
          )}
        >
          <span className="font-medium text-[#344054]">{m.from_agent}</span>
          <span>→ {m.to_agent}</span>
          <span className="font-mono text-[10px] opacity-75">{m.msg_type}</span>
          {m.human_gate_required && (
            <Badge tone={m.human_decision === "approved" ? "ok" : "warn"}>
              {m.human_decision === "approved" ? "主人已确认" : m.human_decision==="rejected" ? "已取消" : "待主人确认"}
            </Badge>
          )}
          <span className="opacity-65">{timeStr}</span>
        </div>

        <div
          className={cn(
            "inline-block rounded-2xl px-3.5 py-2.5 text-left text-sm leading-relaxed shadow-2xs break-words",
            isGate
              ? "border border-[#fedf89] bg-[#fffaeb] text-[#7a2e0e]"
              : isLocation
                ? "border border-[#99f6e4] bg-[#f0fdfa] text-[#115e59]"
                : isRequesterSide
                  ? "rounded-tr-sm bg-[var(--brand)] text-white"
                  : "rounded-tl-sm border border-[#e5e7eb] bg-white text-[#20242b]",
          )}
        >
          <p>{m.summary}</p>
          <details className="mt-1.5">
            <summary
              className={cn(
                "cursor-pointer text-[11px]",
                isRequesterSide && !isGate ? "text-white/80" : "text-brand",
              )}
            >
              A2A 载荷 JSON
            </summary>
            <pre className={pre + " mt-1.5 text-[#20242b]"}>{json(m.payload)}</pre>
          </details>
        </div>
      </div>
    </div>
  );
}

function RiderLocationPanel({
  order,
  stage,
  busy,
  autoSimulating,
  onStep,
  onAutoPlay,
}: {
  order: HelpOrder;
  stage: DeliveryStage;
  busy: boolean;
  autoSimulating: boolean;
  onStep: (next: "picked_up" | "en_route" | "arrived") => void;
  onAutoPlay: () => void;
}) {
  const info = STAGE_INFO[stage];
  const stageIdx = STAGE_ORDER.indexOf(stage);
  const nextStage: "picked_up" | "en_route" | "arrived" | null =
    order.status !== "frozen"
      ? null
      : stage === "accepted"
        ? "picked_up"
        : stage === "picked_up"
          ? "en_route"
          : stage === "en_route"
            ? "arrived"
            : null;

  return (
    <section className={panel}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Navigation size={17} className="text-brand" />
          <h2 className="font-semibold">
            骑手校园实时定位演示 · {order.helper?.agent_name}（{order.helper?.nickname}）
          </h2>
          <Badge tone={stage === "arrived" || stage === "completed" ? "ok" : "brand"}>{info.label}</Badge>
          <span className="text-xs text-[#667085]">
            {info.remaining_m > 0
              ? `距【${order.dropoff_loc}】约 ${info.remaining_m}m · 预计 ${info.eta_min} 分钟`
              : `已抵达公开交接点【${order.dropoff_loc}】`}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {nextStage && (
            <>
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => onStep(nextStage)}>
                <MapPin size={14} />
                {nextStage === "picked_up"
                  ? "推进：已到点取件"
                  : nextStage === "en_route"
                    ? "推进：配送途中"
                    : "推进：模拟送达并通知主人"}
              </Button>
              <Button size="sm" disabled={busy} onClick={onAutoPlay}>
                <Play size={14} />
                {autoSimulating ? "正在模拟骑手配送…" : "一键演示配送到送达"}
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Campus SVG Live Route Map */}
      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr] items-center">
        <div className="relative overflow-hidden rounded-xl border border-[#e5e7eb] bg-[#f8fafc]">
          <svg viewBox="0 0 600 190" className="block w-full h-[185px]" role="img" aria-label="校园骑手定位路径图">
            {/* Subtle campus grid & blocks */}
            <rect x="0" y="0" width="600" height="190" fill="#f8fafc" />
            <rect x="28" y="106" width="110" height="54" rx="10" fill="#ffffff" stroke="#e2e8f0" />
            <text x="83" y="137" textAnchor="middle" fill="#64748b" fontSize="11" fontWeight="600">
              东园食堂 / 驿站区
            </text>

            <rect x="200" y="20" width="108" height="44" rx="10" fill="#ffffff" stroke="#e2e8f0" />
            <text x="254" y="46" textAnchor="middle" fill="#64748b" fontSize="11">
              桂园 / 图书馆
            </text>

            <rect x="245" y="122" width="118" height="44" rx="10" fill="#ffffff" stroke="#e2e8f0" />
            <text x="304" y="148" textAnchor="middle" fill="#64748b" fontSize="11">
              梅园 / 林荫主干道
            </text>

            <rect x="448" y="24" width="124" height="58" rx="10" fill="#f0fdfa" stroke="#99f6e4" />
            <text x="510" y="48" textAnchor="middle" fill="#0f766e" fontSize="11" fontWeight="700">
              交接点（楼栋公开）
            </text>
            <text x="510" y="65" textAnchor="middle" fill="#115e59" fontSize="10">
              {order.dropoff_loc.slice(0, 12)}
            </text>

            {/* Planned dashed campus route */}
            <path
              d="M 84 126 C 145 110, 170 105, 192 102 C 250 94, 300 84, 348 80 C 405 74, 455 68, 504 64"
              fill="none"
              stroke="#cbd5e1"
              strokeWidth="4"
              strokeDasharray="6 6"
              strokeLinecap="round"
            />
            {/* Active traveled progress line */}
            <line
              x1="84"
              y1="126"
              x2={info.x * 6}
              y2={info.y * 1.9}
              stroke="#0f766e"
              strokeWidth="4"
              strokeLinecap="round"
            />

            {/* Pickup pin */}
            <circle cx="192" cy="102" r="6" fill="#ffffff" stroke="#0284c7" strokeWidth="3" />
            <text x="192" y="121" textAnchor="middle" fill="#0369a1" fontSize="10" fontWeight="600">
              取件：{order.pickup_loc.slice(0, 8)}
            </text>

            {/* Dropoff pin */}
            <circle cx="504" cy="64" r="7" fill="#067647" stroke="#ffffff" strokeWidth="2.5" />

            {/* Moving Rider Marker */}
            <g transform={`translate(${info.x * 6}, ${info.y * 1.9})`}>
              <circle r="16" fill="#0f766e" opacity="0.18" />
              <circle r="9" fill="#0f766e" stroke="#ffffff" strokeWidth="2.5" />
              <rect x="-46" y="-33" width="92" height="20" rx="10" fill="#171b22" />
              <text x="0" y="-19" textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="600">
                {order.helper?.nickname} · {info.remaining_m > 0 ? `${info.remaining_m}m` : "已送达"}
              </text>
            </g>
          </svg>
          <div className="flex items-center justify-between border-t border-[#e5e7eb] bg-white px-3.5 py-1.5 text-[11px] text-[#667085]">
            <span>隐私保护：仅展示校园公共路径与楼栋交接点，严禁定位宿舍门牌</span>
            <span className="font-semibold text-brand">进度 {info.pct}%</span>
          </div>
        </div>

        {/* 4-Step Delivery Progress Steps */}
        <div className="space-y-2.5">
          {(["accepted", "picked_up", "en_route", "arrived"] as DeliveryStage[]).map((st, idx) => {
            const done = stageIdx >= STAGE_ORDER.indexOf(st);
            const active = stage === st;
            return (
              <div
                key={st}
                className={cn(
                  "flex items-center justify-between rounded-lg border px-3.5 py-2 text-xs",
                  active
                    ? "border-[var(--brand)] bg-[var(--brand-soft)] text-brand font-semibold"
                    : done
                      ? "border-[#abefc6] bg-[#ecfdf3]/60 text-[#067647]"
                      : "border-[#e5e7eb] bg-white text-[#667085]",
                )}
              >
                <span>
                  {idx + 1}. {STAGE_INFO[st].label}
                </span>
                <span>{done ? (active ? "当前阶段" : "已完成") : "待到达"}</span>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function Task({
  order: o,
  busy,
  change,
}: {
  order: HelpOrder;
  busy: boolean;
  change: (action: () => Promise<HelpOrder>, notifyText?: string) => void;
}) {
  const [checks, setChecks] = useState([false, false, false]);
  return (
    <fieldset className={panel + " break-words"} disabled={busy}>
      <h2 className="font-semibold">
        {o.requester?.nickname} · {o.requester?.agent_name}
      </h2>
      <p className="text-lg font-semibold">{o.title}</p>
      {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => (
        <p key={k}>
          <span className="mr-3 text-[#667085]">{fields[k]}</span>
          {o[k]}
        </p>
      ))}
      <b className="text-brand">{o.reward_points} 虚拟积分</b>
      {o.helper && <p>接单骑手 · {o.helper.nickname}（{o.helper.agent_name}）</p>}
      {o.pickup_issue && <p className="text-sm text-amber-800">{o.pickup_issue}</p>}
      {o.status === "awaiting_owner_confirm" && !o.pickup_issue && (
        <div className="space-y-3 rounded-xl bg-brand-soft p-4">
          <h3 className="flex items-center gap-2 font-semibold text-brand">
            <ShieldCheck size={16} />
            主人授权
          </h3>
          {["冻结虚拟积分", "公开楼栋交接点", "同意楼下见面交接"].map((label, i) => (
            <label className="flex gap-2" key={label}>
              <input
                type="checkbox"
                checked={checks[i]}
                onChange={() => setChecks(checks.map((v, j) => (i === j ? !v : v)))}
              />
              {label}
            </label>
          ))}
          <Button disabled={!checks.every(Boolean)} onClick={() => change(() => api.confirmOrder(o))}>
            主人确认并派单给附近3只豚豚
          </Button>
        </div>
      )}
      {o.status === "frozen" && (
        <Button
          className="block w-full"
          onClick={() =>
            change(
              async () => {
                await api.releaseEscrow(o.id);
                return api.getOrder(o.id);
              },
              `已确认收货并放款 ${o.reward_points} 虚拟积分！`,
            )
          }
        >
          确认收货并放款
        </Button>
      )}
      {o.status === "released" && (["requester", "helper"] as const).map((role) => {
        if (o.reviews.some((r) => r.reviewer_id === o[role]?.id)) return null;
        const label = role === "requester" ? "发起方评价" : "接单方评价";
        return (
          <form key={role} className="space-y-3" onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            change(() => api.reviewOrder(o.id, {
              [role + "_rating"]: Number(data.get("rating")),
              [role + "_comment"]: String(data.get("comment") ?? ""),
            }));
          }}>
            <label>{label}
              <select className={field} name="rating" required defaultValue="">
                <option value="" disabled>请选择星级</option>
                {[1, 2, 3, 4, 5].map((n) => <option value={n} key={n}>{n} 星</option>)}
              </select>
            </label>
            <input className={field} name="comment" maxLength={300} aria-label={label + "内容"} placeholder="填写评语（可选）" />
            <Button>提交{label}</Button>
          </form>
        );
      })}
      {o.reviews.map((r) => (
        <p key={r.id}>
          {r.reviewer_id === o.requester?.id ? "发起方" : "接单方"} · {r.rating} 星 · {r.comment}
        </p>
      ))}
      {o.dispute_reason && (
        <p>
          {o.dispute_reason} {o.resolution_note}
        </p>
      )}
    </fieldset>
  );
}
