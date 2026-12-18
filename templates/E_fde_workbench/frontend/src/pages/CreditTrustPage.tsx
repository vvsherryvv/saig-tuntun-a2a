import { useEffect, useState } from "react";
import { Calculator, ShieldAlert, ScanSearch } from "lucide-react";
import { Badge, Button, ErrorBanner, Spinner } from "../components/ui";
import {
  tuntunApi,
  type CreditBoardResponse,
  type StudentProfile,
} from "../tuntun-api";

type Entry = CreditBoardResponse["leaderboard"][number];
export default function CreditTrustPage({
  activeStudentId,
}: {
  activeStudentId: number;
  students: StudentProfile[];
}) {
  const [board, setBoard] = useState<CreditBoardResponse>();
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const [onlyFlags, filter] = useState(false);
  const [id, select] = useState(activeStudentId);
  useEffect(() => {
    select(activeStudentId);
  }, [activeStudentId]);
  useEffect(() => {
    let live = true;
    setError("");
    tuntunApi
      .creditBoard()
      .then((data) => {
        if (live) setBoard(data);
      })
      .catch((e) => {
        if (live) setError(e.message || "无法加载信用数据");
      });
    return () => {
      live = false;
    };
  }, [attempt]);
  if (error)
    return (
      <>
        <ErrorBanner message={error} />
        <Button onClick={() => retry(attempt + 1)}>重新加载</Button>
      </>
    );
  if (!board) return <Spinner />;
  const rows = board.leaderboard.filter((s) => !onlyFlags || s.flagged);
  const student = rows.find((s) => s.student_id === id) ?? rows[0];
  return (
    <div className="space-y-5 text-sm tabular-nums">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">互评与信用规则</h1>
        <Badge tone="brand">#14 · B级 60分</Badge>
      </header>
      <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 font-medium text-[#b42318]">
        <ShieldAlert size={19} className="shrink-0" />
        信用分仅限校园互助场景内使用，不对外提供、不接入征信
      </div>
      <section className="panel flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="space-y-3">
          <h2 className="text-base font-semibold">公开计分公式</h2>
          <p>{board.formula_text}</p>
          <div className="flex flex-wrap gap-2">
            {[
              "基础60",
              "履约率×20",
              "评分×15",
              "履约量+5",
              "争议扣分",
              "刷分惩罚",
            ].map((v, i) => (
              <Badge key={v} tone={i < 4 ? "brand" : "warn"}>
                {v}
              </Badge>
            ))}
          </div>
        </div>
        <div className="rounded-lg bg-gray-50 px-5 py-3 text-[#667085]">
          已分析历史订单
          <div className="mt-1 text-2xl font-semibold text-brand">
            {board.total_orders_analyzed} <small className="text-sm">单</small>
          </div>
        </div>
      </section>
      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <ScanSearch size={18} className="text-brand" />3 类刷分识别{" "}
          <Badge>{board.fraud_alerts.length} 条告警</Badge>
        </h2>
        <div className="grid gap-3 xl:grid-cols-3">
          {board.fraud_alerts.map((a, i) => (
            <article
              className="panel space-y-2 break-words p-4 text-xs leading-5 text-[#667085]"
              key={i}
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={a.severity === "high" ? "danger" : "warn"}>
                  {a.severity === "high"
                    ? "高风险"
                    : a.severity === "medium"
                      ? "中风险"
                      : a.severity}
                </Badge>
                {a.rule_code}
                <strong className="ml-auto text-red-700">
                  −{a.penalty_points} 分
                </strong>
              </div>
              <h3 className="text-sm font-semibold text-[#20242b]">
                {a.rule_name}
              </h3>
              <p>{a.evidence_text}</p>
              <p className="border-t border-gray-100 pt-2">
                涉及学生　{a.involved_codes.join("、")}
              </p>
              <p>样本订单　{a.order_codes.join("、")}</p>
            </article>
          ))}
        </div>
      </section>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_290px]">
        <section className="panel min-w-0">
          <div className="flex flex-wrap items-center gap-2 p-4">
            <h2 className="mr-auto text-base font-semibold">
              信用排行 · {rows.length} 人
            </h2>
            {["全部", "仅看异常标记"].map((v, i) => (
              <Button
                key={v}
                size="sm"
                variant={onlyFlags === !!i ? "primary" : "secondary"}
                aria-pressed={onlyFlags === !!i}
                onClick={() => filter(!!i)}
              >
                {v}
              </Button>
            ))}
          </div>
          <div className="max-h-[560px] overflow-auto rounded-b-xl">
            <table className="w-full whitespace-nowrap text-right text-xs [&_td]:p-3 [&_th]:p-3">
              <thead className="sticky top-0 bg-gray-50 text-[#667085]">
                <tr>
                  {[
                    "排名",
                    "同学 / 豚豚",
                    "楼栋",
                    "履约率",
                    "均分",
                    "完成单数",
                    "信用分",
                  ].map((v, i) => (
                    <th key={v} className={i === 1 ? "text-left" : ""}>
                      {v}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr
                    key={s.student_id}
                    onClick={() => select(s.student_id)}
                    className={
                      "cursor-pointer border-t border-gray-100 " +
                      (s === student ? "bg-brand-soft" : "hover:bg-gray-50")
                    }
                  >
                    <td>{board.leaderboard.indexOf(s) + 1}</td>
                    <td className="text-left">
                      <button
                        className="cursor-pointer text-left font-semibold"
                        aria-pressed={s === student}
                      >
                        {s.nickname}{" "}
                        {s.flagged && <Badge tone="danger">刷分告警</Badge>}
                        <span className="mt-1 block font-normal text-[#667085]">
                          {s.agent_name}
                        </span>
                      </button>
                    </td>
                    <td>{s.building}</td>
                    <td>{s.fulfill_rate}%</td>
                    <td>{s.avg_rating}</td>
                    <td>{s.completed_count}</td>
                    <td className="text-sm font-semibold text-brand">
                      {s.credit_score.toFixed(1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!rows.length && <p className="p-4">暂无异常标记</p>}
          </div>
        </section>
        {student && <Inspector student={student} />}
      </div>
    </div>
  );
}

function Inspector({ student: s }: { student: Entry }) {
  const b = s.formula_breakdown;
  const parts = [
    ["基础分", b.base],
    ["履约率", b.fulfill_pts],
    ["互评评分", b.rating_pts],
    ["履约量", b.volume_pts],
    ["争议扣分", -b.dispute_penalty],
    ["刷分惩罚", -b.fraud_penalty],
  ] as const;
  const raw = parts.reduce((sum, [, v]) => sum + v, 0);
  return (
    <aside className="panel space-y-4 p-5" aria-live="polite">
      <h2 className="flex items-center gap-2 font-semibold">
        <Calculator size={17} className="text-brand" />
        信用分拆解计算器
      </h2>
      <div className="rounded-lg bg-brand-soft p-3 text-brand">
        {s.nickname} · {s.code}
        <div className="text-3xl font-semibold">
          {s.credit_score.toFixed(1)}
        </div>
      </div>
      {parts.map(([name, value], i) => (
        <div key={name} className="flex justify-between">
          {name}
          <b className={i >= 4 ? "text-red-700" : "text-brand"}>
            {i === 0 ? "" : i >= 4 ? "−" : "+"}
            {Math.abs(value).toFixed(2)}
          </b>
        </div>
      ))}
      <div className="border-t border-gray-200 pt-3 text-xs leading-6 text-[#667085]">
        {b.base} + {b.fulfill_pts} + {b.rating_pts} + {b.volume_pts} −{" "}
        {b.dispute_penalty} − {b.fraud_penalty} = {raw.toFixed(2)}
        <p>限定在 20 至 100 分，保留一位小数</p>
        <b className="text-sm text-brand">
          最终信用分 = {s.credit_score.toFixed(1)}
        </b>
      </div>
    </aside>
  );
}
