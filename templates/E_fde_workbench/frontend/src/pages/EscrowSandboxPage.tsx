import { InvitationTimer } from "../components/InvitationTimer";
import { useEffect, useState } from "react";
import { Scale, ArrowRight, RefreshCw, BookOpenCheck } from "lucide-react";
import { Button, Badge, Modal, Spinner, ErrorBanner } from "../components/ui";
import {
  tuntunApi as api,
  type StudentProfile,
  type EscrowSummary,
} from "../tuntun-api";
type Props = { activeStudentId: number; students: StudentProfile[] };
const field =
  "block w-full min-w-0 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-[#20242b]";
const panel = "panel min-w-0 space-y-4 p-5";

const states: Record<string, string> = {
  cancelled: "已取消 · 未托管",
  awaiting_owner_confirm: "待主人确认",
  negotiating: "协商中",
  frozen: "下单冻结",
  released: "确认放款",
  expired_refunded: "超时自动退回",
  disputed: "争议转人工",
  resolved_refund: "全退",
  resolved_release: "放款",
  resolved_split: "协商拆分",
};
const active = ["frozen", "negotiating", "disputed"];
const outcomes = [
  ["refund", "仲裁全退"],
  ["release", "仲裁放款"],
  ["split", "仲裁五五拆"],
] as const;
const table =
  "w-full min-w-[680px] text-left text-sm [&_td]:p-3 [&_th]:p-3 [&_thead]:bg-slate-50 [&_thead]:text-xs [&_thead]:text-[#667085] [&_tr]:border-b [&_tr]:border-gray-100";
export default function EscrowSandboxPage(props: Props) {
  return <Sandbox key={props.activeStudentId} {...props} />;
}
function Sandbox({ activeStudentId: id, students }: Props) {
  const [data, setData] = useState<EscrowSummary>();
  const [branch, setBranch] = useState("");
  const [code, setCode] = useState("");
  const [dispute, setDispute] = useState<EscrowSummary["orders"][number]>();
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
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
  async function reload() {
    setData(await api.escrowSummary());
  }
  useEffect(() => {
    run(reload);
  }, []);
  useEffect(() => {
    if (busy || !data?.orders.some(o => o.status === "negotiating")) return;
    const timer = window.setTimeout(() => run(reload), 4000);
    return () => window.clearTimeout(timer);
  }, [busy, data]);
  function act(action: () => Promise<unknown>, message: string) {
    setNotice("");
    run(async () => {
      await action();
      setDispute(undefined);
      setNotice(message);
      await reload();
    });
  }
  if (!data)
    return error ? (
      <>
        <ErrorBanner message={error} />
        <Button onClick={() => run(reload)}>重试</Button>
      </>
    ) : (
      <Spinner />
    );
  const account =
    data.accounts.find((a) => a.id === id) ?? students.find((s) => s.id === id);
  const r = data.reconciliation;
  const rows = data.orders.filter((o) =>
    branch ? o.status === branch : active.includes(o.status),
  );
  const ledger = data.ledger.filter((t) => !code || t.order_code === code);
  const step = (name: string, compact = false) => (
    <button
      key={name}
      aria-pressed={branch === name}
      onClick={() => setBranch(branch === name ? "" : name)}
      className="cursor-pointer rounded-lg border border-gray-200 p-2 text-xs hover:bg-gray-50 aria-pressed:border-[var(--brand)] aria-pressed:bg-[var(--brand-soft)] aria-pressed:text-[var(--brand)]"
    >
      <span className="font-medium">
        {states[name]} · {data.status_counts[name] ?? 0}
      </span>
      {!compact && (
        <span className="mt-1 block font-mono text-[11px] text-[#667085]">
          {name.toUpperCase()}
        </span>
      )}
    </button>
  );
  return (
    <div className="space-y-5 text-sm tabular-nums">
      <header className="flex flex-wrap items-center gap-3">
        <Badge tone="brand">#13 · A级 80分</Badge>
        <h1 className="text-xl font-semibold">互助单担保结算沙盒</h1>
        <Badge tone="warn" className="whitespace-normal">
          沙盒虚拟积分 · 严禁真实支付 · 单笔硬上限 ≤50 积分
        </Badge>
        <Button
          className="ml-auto"
          variant="secondary"
          disabled={busy}
          onClick={() => run(reload)}
        >
          <RefreshCw size={15} />
          刷新账目
        </Button>
      </header>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {Object.entries({
          总发行积分: r.total_issued,
          账户可用合计: r.total_available,
          托管冻结合计: r.total_frozen,
        }).map(([label, value]) => (
          <article className={panel} key={label}>
            <p className="text-[#667085]">{label}</p>
            <p className="text-2xl font-semibold">
              {value.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}
            </p>
          </article>
        ))}
        <article className={panel}>
          <h2 className="flex items-center gap-2 text-[#667085]">
            <Scale size={16} />
            实时对账校验
          </h2>
          <Badge
            className="whitespace-normal"
            tone={r.discrepancy === 0 ? "ok" : "danger"}
          >
            {r.discrepancy === 0 ? "账目完全平衡" : "账目不平衡"} (差额{" "}
            {r.discrepancy.toFixed(2)})
          </Badge>
        </article>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(270px,1fr)]">
        <section className={panel}>
          <h2 className="font-semibold">
            结算路径{" "}
            <span className="ml-2 text-xs font-normal text-[#667085]">
              选择节点筛选下方互助单
            </span>
          </h2>
          <div className="overflow-x-auto">
            <div className="flex min-w-[515px] items-center gap-2">
              {step("frozen")}
              <ArrowRight size={16} className="text-brand" />
              <div className="grid flex-1 gap-2 border-l border-gray-300 pl-3">
                {step("released")}
                {step("expired_refunded")}
                <div className="flex items-center gap-2">
                  {step("disputed")}
                  <ArrowRight size={16} className="text-brand" />
                  <div className="grid flex-1 grid-cols-3 gap-1">
                    {outcomes.map(([v]) => step("resolved_" + v, true))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
        {account && (
          <form
            key={[id, account.single_limit, account.daily_limit].join("-")}
            className={panel}
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const single = Number(f.get("single"));
              if (single > 50) {
                setError("单笔上限不得超过 50 积分");
                return;
              }
              act(
                () =>
                  api.updateEscrowLimits(id, single, Number(f.get("daily"))),
                "积分限额已保存",
              );
            }}
          >
            <h2 className="font-semibold">{account.nickname} · 虚拟积分限额</h2>
            <div className="grid grid-cols-2 gap-3">
              <label>
                单笔上限
                <input
                  className={field}
                  name="single"
                  required
                  type="number"
                  step=".01"
                  min="1"
                  max="50"
                  defaultValue={account.single_limit}
                />
              </label>
              <label>
                每日上限
                <input
                  className={field}
                  required
                  type="number"
                  name="daily"
                  min="10"
                  max="500"
                  step=".01"
                  defaultValue={account.daily_limit}
                />
              </label>
            </div>
            <p className="text-xs text-[#667085]">
              单笔 1–50 积分，每日 10–500 积分
            </p>
            <Button className="w-full" disabled={busy}>
              保存限额
            </Button>
          </form>
        )}
      </div>
      <ErrorBanner message={error} />
      {data.tickets.length > 0 && (
        <section className={panel}>
          <h2 className="font-semibold">人工复核 · {data.tickets.length} 条待接收</h2>
          {data.tickets.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>#{t.id} · {t.nickname} · {t.code ?? "一般咨询"} · {new Date(t.created_at).toLocaleString()}</span>
              <Button disabled={busy} onClick={() => act(() => api.acknowledgeTicket(t.id), "工单已接收。涉及积分的争议请在担保互助单中仲裁。")}>接收工单</Button>
            </div>
          ))}
        </section>
      )}
      {notice && (
        <p role="status" className="text-brand">
          {notice}
        </p>
      )}
      <section className={panel}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">担保互助单 · {rows.length}</h2>
          <select
            className={field + " max-w-44"}
            aria-label="筛选互助单状态"
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
          >
            <option value="">全部进行中</option>
            {Object.entries(states).map(([key, label]) => (
              <option value={key} key={key}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="overflow-auto">
          <table className={table}>
            <thead>
              <tr>
                <th>互助单</th>
                <th>状态</th>
                <th>积分</th>
                <th>结算操作</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => (
                <tr key={o.id}>
                  <td>
                    <p>{o.title}</p>
                    <span className="text-xs text-[#667085]">{o.code}</span>
                  </td>
                  <td>
                    <Badge tone={o.status === "disputed" ? "warn" : "brand"}>
                      {states[o.status] ?? o.status}
                    </Badge>
                    {o.accept_by && <InvitationTimer due={o.accept_by} />}
                  </td>
                  <td>{o.reward_points.toFixed(2)}</td>
                  <td>
                    <fieldset disabled={busy} className="flex flex-wrap gap-2">
                      {o.status === "frozen" && (
                        <Button
                          size="sm"
                          onClick={() =>
                            act(
                              () => api.releaseEscrow(o.id),
                              o.code + " 已确认收货并放款",
                            )
                          }
                        >
                          确认收货放款
                        </Button>
                      )}
                      {(o.status === "frozen" ||
                        o.status === "negotiating") && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            act(
                              () => api.timeoutRefund(o.id),
                              o.code + " 已超时退回",
                            )
                          }
                        >
                          {o.status === "frozen"
                            ? "模拟超时退回"
                            : "模拟超时自动退回"}
                        </Button>
                      )}
                      {o.status === "frozen" && (
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => {
                            setReason("");
                            setError("");
                            setDispute(o);
                          }}
                        >
                          发起争议转人工
                        </Button>
                      )}
                      {o.status === "disputed" && (
                        <>
                          <p className="w-full text-xs text-[#667085]">
                            {o.dispute_reason}
                          </p>
                          {outcomes.map(([outcome, label]) => (
                            <Button
                              key={outcome}
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                act(
                                  () => api.resolveEscrow(o.id, outcome, label),
                                  o.code + " 已完成" + label,
                                )
                              }
                            >
                              {label}
                            </Button>
                          ))}
                        </>
                      )}
                      {!active.includes(o.status) &&
                        (o.resolution_note || "当前无需结算")}
                    </fieldset>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && (
            <p className="py-6 text-center text-[#667085]">
              暂无符合条件的互助单，可在 A2A 互助单页面发起并确认派单。
            </p>
          )}
        </div>
      </section>
      <Modal
        open={!!dispute}
        onOpenChange={(open) => {
          if (!open && !busy) setDispute(undefined);
        }}
        title="发起争议转人工"
        description={dispute?.code}
      >
        <ErrorBanner message={error} />
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (dispute)
              act(
                () => api.disputeEscrow(dispute.id, reason.trim()),
                dispute.code + " 已转人工仲裁",
              );
          }}
        >
          <label>
            争议原因
            <textarea
              className={field}
              required
              minLength={2}
              maxLength={300}
              rows={4}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <Button disabled={busy || reason.trim().length < 2}>提交争议</Button>
        </form>
      </Modal>
      <section className={panel}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-semibold">
            <BookOpenCheck size={17} className="text-brand" />
            复式记账流水 · {ledger.length}
          </h2>
          <select
            className={field + " max-w-52"}
            aria-label="按订单号筛选流水"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          >
            <option value="">全部订单号</option>
            {Array.from(
              new Set(data.ledger.map((t) => t.order_code).filter(Boolean)),
            ).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </div>
        <div className="max-h-[500px] overflow-auto">
          <table className={table}>
            <thead className="sticky top-0">
              <tr>
                <th>订单号与时间</th>
                <th>交易类型</th>
                <th>转出 → 转入</th>
                <th className="text-right">积分</th>
                <th>备注</th>
              </tr>
            </thead>
            <tbody>
              {ledger.map((t) => (
                <tr key={t.id}>
                  <td>
                    {t.order_code || "—"}
                    <p className="text-xs text-[#667085]">{t.created_at}</p>
                  </td>
                  <td>
                    <Badge
                      tone={
                        t.tx_type.includes("DISPUTE")
                          ? "warn"
                          : t.tx_type.includes("RELEASE")
                            ? "ok"
                            : t.tx_type === "ISSUE"
                              ? "neutral"
                              : "brand"
                      }
                    >
                      {t.tx_type}
                    </Badge>
                  </td>
                  <td>
                    {t.from_account} → {t.to_account}
                  </td>
                  <td className="text-right font-medium">
                    {t.amount.toFixed(2)}
                  </td>
                  <td>{t.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!ledger.length && <p className="p-4 text-center">暂无交易流水</p>}
        </div>
      </section>
    </div>
  );
}
