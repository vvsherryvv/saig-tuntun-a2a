import { InvitationTimer } from "../components/InvitationTimer";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Coins, ShieldCheck, Sparkles } from "lucide-react";
import {
  refreshStudent, tuntunApi,
  type StudentProfile,
  type CreditBoardResponse,
  type EscrowSummary,
} from "../tuntun-api";

type Props = { activeStudentId: number; students: StudentProfile[] };
type Order = EscrowSummary["orders"][number];
type Credit = CreditBoardResponse["leaderboard"][number];
const statuses: Record<string, string> = {
  cancelled: "已取消 · 未托管",
  awaiting_owner_confirm: "等待确认",
  negotiating: "正在找同学",
  frozen: "已接单 · 积分托管中",
  released: "已完成",
  expired_refunded: "超时已退回",
  disputed: "人工协助中",
  resolved_refund: "已退回",
  resolved_release: "已放款",
  resolved_split: "已分配积分",
};
const transactions: Record<string, string> = {
  ISSUE: "初始积分",
  FREEZE: "转入托管",
  RELEASE: "互助完成",
  REFUND_TIMEOUT: "超时退回",
  DISPUTE_HOLD: "等待人工协助",
  ARBITRATION_REFUND: "协助退款",
  ARBITRATION_RELEASE: "协助放款",
  ARBITRATION_SPLIT: "协助分配",
};
const active = (o: Order) =>
  o.status === "frozen" || o.status === "negotiating";
const actionStyle =
  "rounded-full px-3 py-2 text-xs disabled:opacity-45 disabled:cursor-not-allowed";
export default function WalletCreditPage(props: Props) {
  return <Wallet key={props.activeStudentId} {...props} />;
}

function Wallet({ activeStudentId: id, students }: Props) {
  const qc=useQueryClient();
  const [all, setAll] = useState(false);
  const [notice, setNotice] = useState("");
  const wallet = useQuery({
    queryKey: ["personal-wallet"],
    queryFn: tuntunApi.escrowSummary,
    refetchInterval: q => q.state.data?.orders.some(o => o.status === "negotiating") ? 3000 : false,
  });
  const board = useQuery({
    queryKey: ["personal-credit"],
    queryFn: tuntunApi.creditBoard,
  });
  const action = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onMutate: () => setNotice("正在更新互助单…"),
    onSuccess: async () => {
      await refreshStudent(qc,id,["orders","wallet","credit"]);
      const results = [wallet,board];
      setNotice(
        results.some((r) => r.isError)
          ? "操作成功，请刷新查看最新积分。"
          : "已办好，账单更新啦。",
      );
    },
    onError: () => setNotice("操作未完成，请刷新后确认订单状态。"),
  });
  const account =
    wallet.data?.accounts.find((a) => a.id === id) ??
    students.find((s) => s.id === id);
  const credit = board.data?.leaderboard.find((a) => a.student_id === id);
  const orders = wallet.data?.orders ?? [];
  const mine = (o: Order) => o.requester_id === id || o.helper_id === id;
  const visible = orders
    .filter((o) => all || mine(o))
    .sort((a, b) => Number(active(b)) - Number(active(a)));
  const ledger =
    wallet.data?.ledger.filter(
      (t) =>
        all ||
        t.from_account === account?.code ||
        t.to_account === account?.code ||
        orders.some((o) => o.id === t.order_id && mine(o)),
    ) ?? [];
  const names = new Map(students.map((s) => [s.id, s.nickname]));
  const byCode = new Map(students.map((s) => [s.code, s.nickname]));
  function assist(order: Order) {
    const reason = window
      .prompt("遇到什么问题了？请写下 2 到 300 个字，记得保护个人隐私。")
      ?.trim();
    if (reason === undefined) return;
    if (reason.length < 2 || reason.length > 300) {
      setNotice("请用 2 到 300 个字描述遇到的问题。");
      return;
    }
    action.mutate(() => tuntunApi.disputeEscrow(order.id, reason));
  }
  return (
    <div className="space-y-5 bg-[#faf8f5] text-sm">
      <section className="rounded-3xl bg-gradient-to-br from-[#0d9488] to-[#0f766e] p-6 text-white shadow-sm">
        <h1 className="flex items-center gap-2 font-medium">
          <Coins size={18} className="text-amber-200" />
          武汉市青年卡 · {account?.nickname ?? "我"}的互助钱包
        </h1>
        <div className="mt-6 grid gap-5 tabular-nums sm:grid-cols-2">
          <div>
            <p className="text-teal-50">可用虚拟积分</p>
            <p className="my-2 text-5xl font-semibold">
              {account?.balance_available ?? "—"}
            </p>
            <p>
              托管冻结中{" "}
              <strong className="text-amber-100">
                {account?.balance_frozen ?? "—"}
              </strong>{" "}
              积分
            </p>
          </div>
          <div className="sm:border-l sm:border-white/25 sm:pl-8">
            <p className="text-teal-50">我的校内互助信用分</p>
            <p className="my-2 text-4xl font-semibold">
              {credit?.credit_score ?? "—"}
            </p>
            <p>
              履约率 {credit ? credit.fulfill_rate + "%" : "—"} · 已完成{" "}
              {credit?.completed_count ?? "—"} 次互助
            </p>
          </div>
        </div>
        <p className="mt-5 border-t border-white/20 pt-4 text-xs text-teal-50">
          单笔互助上限{" "}
          {account
            ? Math.min(
                account.single_limit,
                wallet.data?.single_cap_redline ?? 50,
                50,
              )
            : "—"}{" "}
          积分（≤50 积分，不涉真实资金）
        </p>
      </section>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <section className="panel min-w-0 space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold">
              我的互助账单与进行中订单
            </h2>
            <div className="flex rounded-full bg-stone-100 p-1">
              {["仅看我的", "全部校园动态"].map((label, i) => (
                <button
                  key={label}
                  aria-pressed={all === !!i}
                  onClick={() => setAll(!!i)}
                  className={`rounded-full px-3 py-1.5 text-xs ${all === !!i ? "bg-white text-teal-800 shadow-sm" : "text-stone-600"}`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          {notice && (
            <p
              role="status"
              className="rounded-xl bg-amber-50 p-3 text-amber-900"
            >
              {notice}
            </p>
          )}
          {wallet.isError && (
            <button onClick={() => wallet.refetch()}>
              账单暂时没更新，点此重试
            </button>
          )}
          {wallet.isPending ? (
            <p>正在整理账单…</p>
          ) : (
            !visible.length && (
              <p className="text-stone-500">
                还没有互助单，去看看同学们在忙什么吧。
              </p>
            )
          )}
          <div className="max-h-[28rem] space-y-3 overflow-y-auto">
            {visible.map((o) => (
              <article key={o.id} className="rounded-2xl bg-[#faf8f5] p-4">
                <div className="flex justify-between gap-3 font-medium">
                  <h3 className="break-all">{o.title}</h3>
                  <span className="shrink-0 text-teal-800">
                    {o.reward_points} 积分
                  </span>
                </div>
                <p className="mt-2 text-xs text-stone-600">
                  {o.requester_id === id
                    ? "我"
                    : (names.get(o.requester_id) ?? "同学")}
                  发起 · {statuses[o.status] ?? "处理中"}
                </p>
                {o.status === "expired_refunded" && <p className="text-xs text-brand">{o.resolution_note}</p>}
                {active(o) && mine(o) && (
                  <fieldset
                    disabled={action.isPending}
                    className="mt-3 flex flex-wrap gap-2"
                  >
                    {o.requester_id === id && (
                      <>
                        <button
                          className={actionStyle + " bg-brand text-white"}
                          disabled={o.status !== "frozen" || !o.helper_id}
                          onClick={() => {
                            if (
                              window.confirm(
                                "确认已收到帮助，向对方放款 " +
                                  o.reward_points +
                                  " 积分？",
                              )
                            )
                              action.mutate(() =>
                                tuntunApi.releaseEscrow(o.id),
                              );
                          }}
                        >
                          确认收到并放款
                        </button>
                        {o.status === "frozen" && <button
                          className={
                            actionStyle + " bg-amber-100 text-amber-900"
                          }
                          onClick={() => {
                            if (
                              window.confirm(
                                "确认互助已超时，结束订单并退回积分？",
                              )
                            )
                              action.mutate(() =>
                                tuntunApi.requestRefund(o.id),
                              );
                          }}
                        >
                          超时未完成，申请退回积分
                        </button>}
                      </>
                    )}
                    <button
                      className={
                        actionStyle + " border border-stone-200 bg-white"
                      }
                      disabled={o.status !== "frozen"}
                      onClick={() => assist(o)}
                    >
                      遇到问题，申请人工协助
                    </button>
                    {o.status === "negotiating" && (
                      <p className="w-full text-xs text-stone-500">
                        {o.accept_by && <InvitationTimer due={o.accept_by} />}
                      </p>
                    )}
                  </fieldset>
                )}
              </article>
            ))}
          </div>
          <h3 className="font-semibold">最近积分明细</h3>
          <ul className="max-h-80 divide-y divide-stone-100 overflow-y-auto">
            {ledger.map((t) => {
              const order = orders.find((o) => o.id === t.order_id);
              const who =
                byCode.get(t.to_account) ??
                byCode.get(t.from_account) ??
                names.get(order?.requester_id ?? -1);
              return (
                <li
                  key={t.id}
                  className="flex items-center justify-between gap-3 py-3"
                >
                  <div>
                    {all && who ? who + " · " : ""}
                    {transactions[t.tx_type] ?? "积分变动"}
                    <p className="mt-1 text-xs text-stone-500">
                      {t.created_at.slice(0, 10)} {order?.title}
                    </p>
                  </div>
                  <span className="shrink-0 font-medium text-teal-800 tabular-nums">
                    {t.to_account === account?.code
                      ? "+"
                      : t.from_account === account?.code
                        ? "−"
                        : ""}
                    {t.amount} 积分
                  </span>
                </li>
              );
            })}
          </ul>
          {wallet.data && !ledger.length && <p>还没有积分变动。</p>}
        </section>
        <section className="panel space-y-5 p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Sparkles className="text-amber-500" size={18} />
            我的校内互助信用构成
          </h2>
          {board.isError ? (
            <button onClick={() => board.refetch()}>
              信用分暂时没更新，点此重试
            </button>
          ) : credit ? (
            <Breakdown credit={credit} />
          ) : (
            <p>{board.isPending ? "正在计算信用分…" : "暂时没有信用记录"}</p>
          )}
          <p className="flex items-start gap-2 rounded-2xl bg-teal-50 p-4 leading-6 text-teal-900">
            <ShieldCheck size={19} className="mt-0.5 shrink-0" />
            信用分仅用于武汉市青年卡校园互助，绝不对外提供
          </p>
        </section>
      </div>
    </div>
  );
}
function Breakdown({ credit }: { credit: Credit }) {
  const b = credit.formula_breakdown;
  return (
    <>
      {(
        [
          ["基础分", b.base, 60],
          ["履约加分", b.fulfill_pts, 20],
          ["好评加分", b.rating_pts, 15],
          ["活跃加分", b.volume_pts, 5],
        ] as const
      ).map(([label, value, max]) => (
        <div key={label}>
          <div className="mb-2 flex justify-between">
            <span>{label}</span>
            <span className="tabular-nums">
              {value} / {max}
            </span>
          </div>
          <div className="h-2 rounded-full bg-stone-100">
            <div
              style={{ width: (value / max) * 100 + "%" }}
              className="h-full rounded-full bg-teal-500"
            />
          </div>
        </div>
      ))}
      {b.dispute_penalty > 0 && <p>互助争议 −{b.dispute_penalty} 分</p>}
      {b.fraud_penalty > 0 && <p>异常互评 −{b.fraud_penalty} 分</p>}
      <p className="flex justify-between border-t border-stone-100 pt-4 font-semibold">
        总信用分{" "}
        <span className="text-lg text-teal-800">{credit.credit_score}</span>
      </p>
      <p className="leading-6 text-stone-600">
        从 60
        分起步，按约完成互助、收获好评、积极参与都能加分。互助争议或异常互评会扣分，最终得分在
        20 到 100 分之间，保留一位小数。
      </p>
    </>
  );
}
