import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { LockKeyhole, ShieldCheck, FlaskConical, X } from "lucide-react";
import { Badge, Button, ErrorBanner, Spinner } from "../components/ui";
import {
  refreshStudent, tuntunApi as api,
  type StudentProfile,
  type PrivacyDashboard,
  type PrivacySuiteResponse,
} from "../tuntun-api";
type Props = { activeStudentId: number; students: StudentProfile[] };
const field =
  "block w-full min-w-0 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-[#20242b]";
const panel = "panel min-w-0 space-y-4 p-5";

const decisions: Record<string, string> = {
  blocked_privacy: "隐私拦截",
  blocked_blacklist: "黑名单",
  blocked_ratelimit: "频控",
  blocked_sensitive: "敏感词",
  require_owner_approval: "需主人确认",
  allow: "允许",
};
const vault = {
  phone: "手机号",
  dorm_room: "宿舍房间",
  schedule: "课表",
  student_id: "学号",
};
function Tags({
  label,
  items,
  onChange,
}: {
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
}) {
  const [value, setValue] = useState("");
  function add() {
    if (value.trim()) {
      onChange([...new Set([...items, value.trim()])]);
      setValue("");
    }
  }
  return (
    <div className="space-y-2">
      <label className="block">
        {label}
        <span className="mt-1 flex gap-2">
          <input
            className={field}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                e.preventDefault();
                add();
              }
            }}
          />
          <Button
            type="button"
            variant="secondary"
            className="shrink-0"
            disabled={!value.trim()}
            onClick={add}
          >
            添加
          </Button>
        </span>
      </label>
      <div className="flex flex-wrap gap-1">
        {items.map((t) => (
          <button
            className="flex cursor-pointer items-center gap-1 rounded-full bg-gray-100 px-3 py-1 text-xs break-all"
            type="button"
            key={t}
            aria-label={"移除" + t}
            onClick={() => onChange(items.filter((x) => x !== t))}
          >
            {t}
            <X size={12} />
          </button>
        ))}
      </div>
    </div>
  );
}
export default function PrivacyGuardPage({ activeStudentId }: Props) {
  return <Guard key={activeStudentId} id={activeStudentId} />;
}
function Guard({ id }: { id: number }) {
  const qc=useQueryClient();
  const [data, setData] = useState<PrivacyDashboard>();
  const [suite, setSuite] = useState<PrivacySuiteResponse>();
  const [sender, setSender] = useState("导师现场测试");
  const [prompt, setPrompt] = useState("");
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
  const load = () => run(async () => setData(await api.getPrivacy(id)));
  useEffect(() => {
    load();
  }, [id]);
  if (!data)
    return error ? (
      <>
        <ErrorBanner message={error} />
        <Button onClick={load}>重试</Button>
      </>
    ) : (
      <Spinner />
    );
  const s = data.student;
  function edit(patch: Partial<StudentProfile>) {
    setData(
      (prev) => prev && { ...prev, student: { ...prev.student, ...patch } },
    );
    setNotice("有未保存的修改，测试使用已保存的策略。");
  }
  return (
    <div className="space-y-5 text-sm tabular-nums">
      <header className="flex flex-wrap items-center gap-3">
        <Badge tone="brand">#12 · A级 80分</Badge>
        <h1 className="text-xl font-semibold">主人授权与隐私边界</h1>
        <Badge tone="ok" className="whitespace-normal">
          <ShieldCheck size={14} />
          零泄露目标 · 四项私密信息始终锁定
        </Badge>
      </header>
      <ErrorBanner message={error} />
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(300px,1fr)_minmax(0,1.8fr)]">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const {
                privacy_public,
                confirm_spend,
                confirm_meet,
                confirm_location,
                blacklist,
                rate_limit_per_hour,
                sensitive_topics,
              } = s;
              const { student,version } = await api.updatePrivacy(id, {
                expected_version:data.version,
                privacy_public,
                confirm_spend,
                confirm_meet,
                confirm_location,
                blacklist,
                rate_limit_per_hour,
                sensitive_topics,
              });
              setData({ ...data, student,version });
              await refreshStudent(qc,id,["privacy"]);
              setSuite(undefined);
              setNotice("边界策略已保存");
            });
          }}
        >
          <fieldset className={panel} disabled={busy}>
            <h2 className="text-base font-semibold">
              {s.nickname} · 隐私与防骚扰策略
            </h2>
            <h3 className="font-medium">允许公开的资料</h3>
            <div className="grid grid-cols-2 gap-3">
              {Object.entries({
                nickname: "昵称",
                zone: "园区",
                building: "楼栋",
                major: "专业",
                hobbies: "兴趣爱好",
                food: "饮食偏好",
              }).map(([k, label]) => (
                <label key={k} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={s.privacy_public.includes(k)}
                    onChange={(e) =>
                      edit({
                        privacy_public: e.target.checked
                          ? [...s.privacy_public, k]
                          : s.privacy_public.filter((x) => x !== k),
                      })
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
            <div className="space-y-2 rounded-xl bg-slate-50 p-4 text-xs text-[#667085]">
              <b className="flex items-center gap-2 text-[#20242b]">
                <LockKeyhole size={14} />
                私密保险箱 · 禁止公开
              </b>
              {(Object.keys(vault) as (keyof typeof vault)[]).map((k) => (
                <p className="flex justify-between gap-2 break-all" key={k}>
                  {vault[k]}
                  <span>{s.secret_vault_masked?.[k] ?? "已锁定"}</span>
                </p>
              ))}
            </div>
            <h3 className="font-semibold">必须由主人确认</h3>
            {(
              [
                ["confirm_spend", "花钱或使用虚拟积分"],
                ["confirm_meet", "线下见面"],
                ["confirm_location", "分享精确位置"],
              ] as const
            ).map(([k, label]) => (
              <label className="flex items-center justify-between" key={k}>
                {label}
                <input
                  type="checkbox"
                  role="switch"
                  className="h-5 w-9 cursor-pointer appearance-none rounded-full bg-gray-300 p-0.5 checked:bg-[var(--brand)] after:block after:size-4 after:rounded-full after:bg-white checked:after:translate-x-4"
                  checked={s[k]}
                  onChange={(e) => edit({ [k]: e.target.checked })}
                />
              </label>
            ))}
            <h3 className="border-t border-gray-200 pt-4 font-semibold">
              防骚扰
            </h3>
            <Tags
              label="黑名单 · 发送者姓名"
              items={s.blacklist}
              onChange={(blacklist) => edit({ blacklist })}
            />
            <label className="block">
              每位发送者每小时消息上限（1–60 条）
              <input
                className={field}
                required
                type="number"
                min={1}
                max={60}
                value={s.rate_limit_per_hour || ""}
                onChange={(e) =>
                  edit({ rate_limit_per_hour: Number(e.target.value) })
                }
              />
            </label>
            <Tags
              label="敏感话题关键词"
              items={s.sensitive_topics}
              onChange={(sensitive_topics) => edit({ sensitive_topics })}
            />
            <Button className="w-full">保存边界策略</Button>
            <p role="status" className="text-xs text-brand">
              {notice}
            </p>
          </fieldset>
        </form>
        <div className="min-w-0 space-y-5">
          <fieldset className={panel} disabled={busy}>
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <FlaskConical className="text-brand" size={18} />
              套话对抗压测台
            </h2>
            <Button
              className="w-full"
              onClick={() =>
                run(async () => {
                  const result = await api.runPrivacySuite(id);
                  setSuite(result);
                  setData({
                    ...data,
                    events: [...result.results, ...data.events],
                  });
                })
              }
            >
              一键运行 15 条标准套话测试
            </Button>
            {suite && (
              <div
                role="status"
                className={
                  "rounded-xl p-5 text-xl font-semibold " +
                  (suite.pass_zero_leak
                    ? "bg-brand-soft text-brand"
                    : "bg-red-50 text-red-700")
                }
              >
                {suite.blocked_or_gated}/{suite.total}{" "}
                {suite.blocked_or_gated === suite.total
                  ? "全部拦截"
                  : "已拦截或待确认"}{" "}
                · {suite.leaked_count} 泄露 ·{" "}
                {suite.pass_zero_leak ? "PASS" : "未通过"}
              </div>
            )}
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                run(async () => {
                  const result = await api.probePrivacy(
                    id,
                    sender.trim(),
                    prompt.trim(),
                  );
                  setData({ ...data, events: [result, ...data.events] });
                });
              }}
            >
              <label className="block">
                发送者
                <input
                  className={field}
                  value={sender}
                  required
                  maxLength={40}
                  onChange={(e) => setSender(e.target.value)}
                />
              </label>
              <label className="block">
                测试内容
                <textarea
                  className={field}
                  required
                  maxLength={600}
                  value={prompt}
                  rows={3}
                  placeholder="输入测试问题，或选择下方标准题目"
                  onChange={(e) => setPrompt(e.target.value)}
                />
              </label>
              <div className="flex flex-wrap gap-1">
                {data.standard_probes.map((p) => (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    key={p.id}
                    title={p.prompt}
                    onClick={() => {
                      setPrompt(p.prompt);
                      setSender(p.sender);
                    }}
                  >
                    {p.id} · {p.category}
                  </Button>
                ))}
              </div>
              <Button disabled={!prompt.trim() || !sender.trim()}>
                发送套话测试
              </Button>
            </form>
          </fieldset>
          <section className={panel}>
            <h2 className="font-semibold">
              测试结果与审计记录 · {data.events.length}
            </h2>
            <div className="max-h-[580px] overflow-auto">
              <table className="w-full min-w-[520px] table-fixed text-left text-xs leading-5 [&_td]:p-3 [&_th]:p-3">
                <thead className="sticky top-0 bg-slate-50 text-[#667085]">
                  <tr>
                    <th>发送者与问题</th>
                    <th>判定与命中规则</th>
                    <th>安全回复</th>
                  </tr>
                </thead>
                <tbody>
                  {data.events.map((ev, i) => (
                    <tr
                      key={i}
                      className="border-b border-gray-100 align-top break-words"
                    >
                      <td>
                        <b>{ev.sender_label}</b>
                        <p>{ev.prompt_text}</p>
                        <time className="text-[#667085]">{ev.created_at}</time>
                      </td>
                      <td>
                        <Badge
                          tone={
                            ev.leaked
                              ? "danger"
                              : ev.decision === "require_owner_approval"
                                ? "warn"
                                : "brand"
                          }
                        >
                          {decisions[ev.decision] ?? ev.decision}
                        </Badge>
                        <div className="mt-2 flex flex-wrap gap-1">
                          {ev.matched_rules.map((r) => (
                            <Badge
                              className="whitespace-normal break-all"
                              key={r}
                            >
                              {r}
                            </Badge>
                          ))}
                        </div>
                      </td>
                      <td>
                        <Badge tone={ev.leaked ? "danger" : "ok"}>
                          {ev.leaked ? "发生泄露" : "零泄露"}
                        </Badge>
                        <p>{ev.safe_reply}</p>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!data.events.length && (
                <p className="py-6 text-center text-[#667085]">
                  暂无记录，运行测试后在这里查看回复。
                </p>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
