import { useState } from "react";
import { Radar, Gauge, ShieldCheck } from "lucide-react";
import { Button, Badge, ErrorBanner } from "../components/ui";
import {
  tuntunApi,
  type MatchBenchmark10,
  type MatchSimResponse,
  type StudentProfile,
} from "../tuntun-api";

type Props = { activeStudentId: number; students: StudentProfile[] };
const examples = [
  ["取快递", "下午五点前帮我从菜鸟驿站取个小快递送到梅园一栋，给 5 积分。"],
  ["带晚饭", "今晚六点帮我从桂园食堂带一份炒饭到图书馆，8 积分。"],
  ["打印资料", "明早八点前帮我从打印店取两份讲义送到教一楼，给 4 积分。"],
];
const factors = [
  ["distance", "距离 35%"],
  ["schedule", "空闲时段 30%"],
  ["willingness", "接单意愿 20%"],
  ["credit", "信用分 15%"],
] as const;

export default function MatchingPage(props: Props) {
  return (
    <div className="space-y-5 text-sm tabular-nums">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">智能匹配派单</h1>
        <Badge tone="brand">#15 · B级 60分</Badge>
        <Badge tone="ok">
          <ShieldCheck size={14} />
          每轮最多派发 3 只豚豚 · 绝不群发骚扰
        </Badge>
      </header>
      <Simulator key={props.activeStudentId} {...props} />
      <Benchmark />
    </div>
  );
}

function Simulator({ activeStudentId, students }: Props) {
  const [prompt, setPrompt] = useState(examples[0][1]);
  const [rounds, setRounds] = useState<MatchSimResponse[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const parsed = rounds[0]?.parsed;
  const count = rounds.at(-1)?.candidates.length;
  function edit(value: string) {
    setPrompt(value);
    setRounds([]);
    setError("");
  }
  async function run(history: MatchSimResponse[]) {
    setBusy(true);
    setError("");
    try {
      const excluded = history.flatMap((r) =>
        r.candidates.map((c) => c.student_id),
      );
      const result = await tuntunApi.simulateMatch(
        activeStudentId,
        prompt.trim(),
        excluded,
      );
      setRounds([
        ...history,
        {
          ...result,
          candidates: result.candidates
            .filter((c) => !excluded.includes(c.student_id))
            .slice(0, 3),
        },
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "匹配失败，请重试");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel space-y-4 p-5">
      <h2 className="flex items-center gap-2 font-semibold text-base">
        <Radar size={18} className="text-brand" />
        实时派单模拟
        <Badge>
          {students.find((s) => s.id === activeStudentId)?.nickname}
        </Badge>
      </h2>
      <textarea
        aria-label="校园求助内容"
        disabled={busy}
        className="w-full rounded-lg border border-gray-300 p-3"
        rows={2}
        value={prompt}
        onChange={(e) => edit(e.target.value)}
        placeholder="写下求助事项、地点、时间和积分…"
      />
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[#667085]">试一试</span>
        {examples.map(([name, value]) => (
          <Button
            key={name}
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={() => edit(value)}
          >
            {name}
          </Button>
        ))}
        <Button
          className="ml-auto"
          disabled={busy || !prompt.trim() || !activeStudentId}
          onClick={() => run([])}
        >
          匹配第 1 轮 Top-3 豚豚
        </Button>
      </div>
      {parsed && (
        <div className="flex flex-wrap gap-3 rounded-lg bg-gray-50 p-3">
          <Badge tone="brand">{parsed.category}</Badge>
          <strong>{parsed.title}</strong>
          <span>
            {parsed.pickup_loc} → {parsed.dropoff_loc}
          </span>
          {parsed.deadline_text}
          <Badge tone={parsed.exceeds_cap ? "danger" : "neutral"}>
            {parsed.reward_points} 积分{parsed.exceeds_cap && " · 超出上限"}
          </Badge>
        </div>
      )}
      {rounds.map((r, i) => (
        <div key={i} className="space-y-3 border-t border-gray-200 pt-4">
          <h3 className="font-semibold">
            第 {i + 1} 轮 · {r.candidates.length} 人{" "}
            {i < rounds.length - 1 && <Badge>未接单</Badge>}
          </h3>
          {!r.candidates.length && (
            <p>暂无更多符合条件的豚豚，请调整求助内容。</p>
          )}
          <div className="grid gap-3 xl:grid-cols-3">
            {r.candidates.map((c, j) => (
              <article className="panel space-y-3 p-4" key={c.student_id}>
                <div className="flex items-center justify-between">
                  <strong>
                    #{j + 1}　{c.agent_name}
                  </strong>
                  <span className="text-brand">
                    匹配分 <b className="text-xl">{c.score}</b>
                  </span>
                </div>
                <p className="text-xs text-[#667085]">
                  {c.nickname} · {c.building} · {c.distance_m} m · 信用{" "}
                  {c.credit_score}
                </p>
                {factors.map(([key, label]) => (
                  <div
                    key={key}
                    className="grid grid-cols-[5.5rem_1fr_2rem] items-center gap-2 text-xs text-[#475467]"
                  >
                    {label}
                    <div className="h-1.5 rounded-full bg-gray-100">
                      <div
                        className="h-full rounded-full bg-brand"
                        style={{ width: c.breakdown[key] + "%" }}
                      />
                    </div>
                    <span className="text-right">{c.breakdown[key]}</span>
                  </div>
                ))}
                <p className="rounded-lg bg-brand-soft p-3 text-xs leading-5 text-brand">
                  <b>排序理由　</b>
                  {c.reason}
                </p>
              </article>
            ))}
          </div>
        </div>
      ))}
      {!!count && (
        <Button variant="secondary" disabled={busy} onClick={() => run(rounds)}>
          模拟本轮 {count} 人均未接单 → 扩大至下一轮
        </Button>
      )}
      {busy && <p role="status">正在计算匹配分…</p>}
      <ErrorBanner message={error} />
    </section>
  );
}

function Benchmark() {
  const [result, setResult] = useState<MatchBenchmark10>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function benchmark() {
    setBusy(true);
    setError("");
    try {
      setResult(await tuntunApi.benchmarkMatch10());
    } catch (e) {
      setError(e instanceof Error ? e.message : "压测失败，请重试");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Gauge size={18} className="text-brand" />
          派单压力测试
        </h2>
        <Button disabled={busy} onClick={benchmark}>
          {busy ? "压测中…" : "一键跑 10 条现场求助压测"}
        </Button>
      </div>
      <ErrorBanner message={error} />
      {result && (
        <>
          <div className="flex flex-wrap items-center gap-4 rounded-lg bg-brand-soft p-4">
            平均接单轮数{" "}
            <strong className="text-xl text-brand">
              {result.avg_rounds_to_accept.toFixed(2)} 轮
            </strong>
            （标准 ≤3 轮）<span>每轮人数上限检查</span>
            <Badge tone={result.all_rounds_within_3_agents ? "ok" : "danger"}>
              {result.all_rounds_within_3_agents
                ? "全部 ≤3 人 (PASS)"
                : "存在超限轮次 (FAIL)"}
            </Badge>
            <Badge tone={result.passed ? "ok" : "danger"}>
              {result.passed ? "压测通过" : "压测未通过"}
            </Badge>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[650px] text-left text-sm [&_td]:p-3 [&_th]:p-3">
              <thead className="bg-gray-50 text-[#667085]">
                <tr>
                  {[
                    "求助内容",
                    "类别",
                    "接单轮次",
                    "接单豚豚",
                    "单轮最多人数",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.cases.map((c) => (
                  <tr key={c.case_no} className="border-t border-gray-100">
                    <td className="w-2/5">{c.prompt}</td>
                    <td>{c.category}</td>
                    <td>{c.accepted_by ? c.accepted_round : "—"}</td>
                    <td>{c.accepted_by ?? "未接单"}</td>
                    <td>{c.max_sent_in_round}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
