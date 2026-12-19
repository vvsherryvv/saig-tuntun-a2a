import PersonalCard from "../components/PersonalCard";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookHeart, Check, LockKeyhole, ShieldCheck, X } from "lucide-react";
import { refreshStudent, tuntunApi, type StudentProfile } from "../tuntun-api";
import DiaryStudioPage from "./DiaryStudioPage";

type Props = { activeStudentId: number; students: StudentProfile[] };
const card = "panel min-w-0 space-y-4 p-5";
const input =
  "min-w-0 rounded-xl border border-stone-200 px-3 py-2 focus:outline-teal-600";

export default function MyTuntunPage(props: Props) {
  const [privacy, setPrivacy] = useState(false);
  const student = props.students.find((s) => s.id === props.activeStudentId);
  return (
    <div className="space-y-5 bg-[#faf8f5] text-sm">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-xl font-semibold">
          {student?.nickname ?? "我"}的专属豚豚伙伴
        </h1>
        {!privacy && student && <PersonalCard key={student.id} id={student.id} />}
        <div className="flex rounded-full bg-white p-1 shadow-sm">
          {["豚豚日记与性格", "我的隐私守护"].map((label, i) => (
            <button
              key={label}
              aria-pressed={privacy === !!i}
              onClick={() => setPrivacy(!!i)}
              className={`flex items-center gap-1.5 rounded-full px-3 py-2 ${privacy === !!i ? "bg-brand text-white" : "text-stone-600"}`}
            >
              {i ? <ShieldCheck size={16} /> : <BookHeart size={16} />}
              {label}
            </button>
          ))}
        </div>
      </div>
      <div hidden={privacy} className="[&>div>header]:hidden">
        <DiaryStudioPage key={props.activeStudentId} {...props} />
      </div>
      {privacy && (
        <Privacy key={props.activeStudentId} id={props.activeStudentId} />
      )}
    </div>
  );
}

function Privacy({ id }: { id: number }) {
  const query = useQuery({
    queryKey: ["personal-privacy", id],
    queryFn: () => tuntunApi.getPrivacy(id),
    gcTime: 0,
  });
  if (!query.data)
    return query.isError ? (
      <button onClick={() => query.refetch()}>
        设置暂时没加载好，点此重试
      </button>
    ) : (
      <p>正在打开你的守护设置…</p>
    );
  return <Settings initial={query.data.student} version={query.data.version} />;
}

function Settings({ initial,version }: { initial: StudentProfile; version:string }) {
  const qc = useQueryClient();
  const [s, setStudent] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [draftVersion,setDraftVersion]=useState(version);
  const [dirty,setDirty]=useState(false);
  useEffect(()=>{
    if (!dirty) {setStudent(initial);setDraftVersion(version);}
    else if (draftVersion!==version) setNotice("设置已变化，请重新加载后核对。");
  },[dirty,draftVersion,initial,version]);
  function edit(patch: Partial<StudentProfile>) {
    setDirty(true);
    setStudent({ ...s, ...patch });
    setNotice("");
  }
  async function save() {
    setBusy(true);
    setNotice("");
    const {
      privacy_public,
      confirm_spend,
      confirm_meet,
      confirm_location,
      blacklist,
      rate_limit_per_hour,
      sensitive_topics,
    } = s;
    try {
      const result = await tuntunApi.updatePrivacy(s.id, {
        expected_version:draftVersion,
        privacy_public,
        confirm_spend,
        confirm_meet,
        confirm_location,
        blacklist,
        rate_limit_per_hour,
        sensitive_topics,
      });
      setStudent(result.student);
      await refreshStudent(qc,s.id,["privacy"]);
      setDirty(false);
      setNotice("已保存，豚豚会按你的选择守护你。");
    } catch(e) {
      setNotice(e instanceof Error ? e.message : "这次没保存成功，请再试一次。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <fieldset
        disabled={busy}
        className="grid min-w-0 items-start gap-4 lg:grid-cols-2"
      >
        <div className="space-y-4">
          <section className={card}>
            <h2 className="text-base font-semibold">豚豚可以告诉邻楼同学的</h2>
            <div className="flex flex-wrap gap-2">
              {Object.entries({
                nickname: "昵称",
                zone: "校区",
                building: "楼栋",
                major: "专业",
                hobbies: "兴趣爱好",
                food: "饮食偏好",
              }).map(([key, label]) => {
                const checked = s.privacy_public.includes(key);
                return (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={checked}
                    onClick={() =>
                      edit({
                        privacy_public: checked
                          ? s.privacy_public.filter((k) => k !== key)
                          : [...s.privacy_public, key],
                      })
                    }
                    className={`flex items-center gap-1 rounded-full px-4 py-2 ${checked ? "bg-teal-50 text-teal-800 ring-1 ring-teal-300" : "bg-stone-100 text-stone-600"}`}
                  >
                    {checked && <Check size={14} />}
                    {label}
                  </button>
                );
              })}
            </div>
            <div className="rounded-2xl bg-amber-50 p-4 text-amber-950">
              <h3 className="flex items-center gap-2 font-medium">
                <LockKeyhole size={16} />
                豚豚替我锁进保险箱的（绝不透露）
              </h3>
              <dl className="mt-3 grid gap-3 sm:grid-cols-2">
                {(
                  [
                    ["phone", "手机号"],
                    ["dorm_room", "宿舍房间"],
                    ["schedule", "课表"],
                    ["student_id", "学号"],
                  ] as const
                ).map(([key, label]) => (
                  <div key={key}>
                    <dt className="text-xs text-amber-800">{label}</dt>
                    <dd className="mt-1 break-all">
                      {s.secret_vault_masked?.[key] || "••••"}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </section>
          <section className={card}>
            <h2 className="text-base font-semibold">
              敏感消息授权提醒（发单始终需确认）
            </h2>
            {(
              [
                ["confirm_spend", "动用虚拟积分"],
                ["confirm_meet", "约楼下见面"],
                ["confirm_location", "告知位置"],
              ] as const
            ).map(([key, label]) => (
              <button
                type="button"
                role="switch"
                aria-checked={s[key]}
                key={key}
                onClick={() => edit({ [key]: !s[key] })}
                className="flex w-full items-center justify-between"
              >
                {label}
                <span
                  className={`w-11 rounded-full p-0.5 ${s[key] ? "bg-brand" : "bg-stone-300"}`}
                >
                  <span
                    className={`block size-5 rounded-full bg-white shadow-sm transition-transform ${s[key] ? "translate-x-5" : ""}`}
                  />
                </span>
              </button>
            ))}
          </section>
        </div>
        <section className={card}>
          <h2 className="text-base font-semibold">防打扰设置</h2>
          <Tags
            label="黑名单"
            placeholder="输入不想收到消息的同学昵称"
            items={s.blacklist}
            change={(blacklist) => edit({ blacklist })}
          />
          <label className="flex flex-wrap items-center gap-2">
            每小时最多接收
            <input
              type="number"
              required
              min={1}
              max={60}
              value={s.rate_limit_per_hour || ""}
              onChange={(e) =>
                edit({ rate_limit_per_hour: Number(e.target.value) })
              }
              className={input + " w-20"}
            />
            条消息
          </label>
          <Tags
            label="屏蔽敏感关键词"
            placeholder="输入想避开的话题"
            items={s.sensitive_topics}
            change={(sensitive_topics) => edit({ sensitive_topics })}
          />
          <button className="bg-brand w-full rounded-xl py-3 font-medium text-white disabled:opacity-60">
            {busy ? "正在保存…" : "保存我的守护设置"}
          </button>
          {notice && <p role="status">{notice} {dirty && <button type="button" className="underline" onClick={async()=>{await refreshStudent(qc,s.id,["privacy"]); setDirty(false);setNotice("");}}>放弃草稿并重新加载</button>}</p>}
          <button
            type="button"
            className="text-left text-xs leading-5 text-teal-800 hover:underline"
            onClick={() => {
              // Reuse the shell's existing inspector entry point.
              const trigger = document.querySelector<HTMLButtonElement>(
                'header button[title="打开导师技术验收与协议面板"]',
              );
              if (!trigger) return setNotice("请从右上角打开「导师检验」。");
              window.dispatchEvent(new Event("tuntun:inspect-privacy"));
              trigger.click();
            }}
          >
            想测试套话拦截效果？点右上角「导师检验」即可一键运行 15 条套话测试。
          </button>
        </section>
      </fieldset>
    </form>
  );
}

function Tags({
  label,
  placeholder,
  items,
  change,
}: {
  label: string;
  placeholder: string;
  items: string[];
  change: (items: string[]) => void;
}) {
  const [value, setValue] = useState("");
  function add() {
    if (!value.trim()) return;
    change([...new Set([...items, value.trim()])]);
    setValue("");
  }
  return (
    <div className="space-y-2">
      <label className="block" htmlFor={label}>
        {label}
      </label>
      <div className="flex gap-2">
        <input
          id={label}
          className={input + " flex-1"}
          value={value}
          placeholder={placeholder}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              add();
            }
          }}
        />
        <button
          type="button"
          className="rounded-xl bg-teal-50 px-3 text-teal-800 disabled:opacity-50"
          disabled={!value.trim()}
          onClick={add}
        >
          添加
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => (
          <button
            key={item}
            type="button"
            aria-label={"移除" + item}
            onClick={() => change(items.filter((t) => t !== item))}
            className="flex items-center gap-1 rounded-full bg-stone-100 px-3 py-1.5 text-xs break-all"
          >
            {item}
            <X size={13} />
          </button>
        ))}
      </div>
    </div>
  );
}
