import { useEffect, useRef, useState } from "react";
import { BookHeart, Download, Check } from "lucide-react";
import { Badge, Button, Spinner, ErrorBanner, cn } from "../components/ui";
import {
  tuntunApi,
  type HelpOrder,
  type StudentProfile,
  type TuntunDiary,
  type PersonalityKey,
  type PersonalityProfile,
} from "../tuntun-api";

type Props = { activeStudentId: number; students: StudentProfile[] };
const footer =
  "武汉市青年卡 · 豚豚校园互助 ｜ AI 辅助生成标识 ｜ 原创示意形象仅用于本题";
const labels: Record<string, string> = {
  order_code: "订单",
  reward_points: "虚拟积分",
  protocol_steps: "协议步骤",
  privacy_leaks: "隐私泄露",
  saved_minutes: "节省分钟",
  agents_contacted: "联系豚豚数",
};
const stats = (d: TuntunDiary) =>
  Object.entries(d.stats)
    .filter(([k]) => k !== "order_code" && k !== "protocol_steps")
    .map(([k, v]) => {
      if (k === "privacy_leaks" && Number(v) === 0) return "隐私零泄露";
      if (k === "agents_contacted") return `联系邻楼 ${v} 位`;
      if (k === "saved_minutes") return `省下 ${v} 分钟`;
      if (k === "reward_points") return `虚拟积分 ${v}`;
      return (labels[k] ?? k) + " " + v;
    });
const backgrounds = {
  warm: "#fff1da",
  efficient: "#e1f3fe",
  energetic: "#fce6e7",
};
function Mascot({ kind }: { kind: PersonalityKey }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 120 120"
      width="160"
      height="160"
      aria-hidden="true"
      style={{ width: "100%", height: "auto" }}
    >
      <circle cx="60" cy="60" r="59" fill={backgrounds[kind]} />
      <g
        stroke="#533529"
        strokeWidth="3"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path fill="#ce905e" d="M31 95 Q60 63 89 95L94 106 Q60 126 26 106Z" />
        <g fill="#ae6b44">
          <circle cx="31" cy="31" r="10" />
          <circle cx="89" cy="31" r="10" />
        </g>
        <path
          fill="#edb57f"
          d="M20 58Q21 22 60 22T100 58C115 96 79 98 60 98S5 96 20 58Z"
        />
        <g fill="#f58f7a" stroke="none">
          <ellipse cx="30" cy="70" rx="8" ry="5" />
          <ellipse cx="90" cy="70" rx="8" ry="5" />
        </g>
        <ellipse cx="60" cy="75" rx="21" ry="16" fill="#ffe1b8" stroke="none" />
        <g fill="#432d26">
          <circle cx="38" cy="56" r="3" />
          <circle cx="82" cy="56" r="3" />
          <path d="M54 69 Q60 66 66 69 Q60 79 54 69" />
        </g>
        <path d="M60 73V78Q54 84 50 78M60 78Q66 84 70 78" fill="none" />
        {kind === "warm" ? (
          <g fill="#e76653">
            <path d="M70 99L79 117L93 110L84 94Z" />
            <path d="M27 89Q60 102 93 89L92 101Q60 114 28 101Z" />
            <path stroke="#fff4d5" d="M43 96L41 102M52 98L51 104" />
          </g>
        ) : kind === "efficient" ? (
          <>
            <g stroke="#20455b" fill="none" strokeWidth="4">
              <circle cx="38" cy="55" r="16" />
              <circle cx="82" cy="55" r="16" />
              <path d="M54 54Q60 50 66 54" />
            </g>
            <path
              fill="#ffd44e"
              strokeWidth="2"
              d="M92 29H105L98 40H106L88 61L92 46H85Z"
            />
          </>
        ) : (
          <>
            <path fill="#ef7483" d="M23 46Q60 29 97 46L93 35Q60 20 27 35Z" />
            <path
              fill="#ffda4b"
              d="M60 10L66 22L80 24L70 34L72 47L60 41L48 47L50 34L40 24L54 22Z"
            />
          </>
        )}
      </g>
    </svg>
  );
}

export default function DiaryStudioPage({ activeStudentId, students }: Props) {
  const student = students.find((s) => s.id === activeStudentId);
  const [saved, setSaved] = useState<Record<number, PersonalityKey>>({});
  const kind = saved[activeStudentId] ?? student?.personality ?? "warm";
  const [profiles, setProfiles] = useState<PersonalityProfile[]>([]);
  const [diaries, setDiaries] = useState<TuntunDiary[]>([]);
  const [orders, setOrders] = useState<HelpOrder[]>([]);
  const [orderId, setOrderId] = useState(0);
  const [selected, pick] = useState<number>();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const mascot = useRef<HTMLDivElement>(null);
  const diary = diaries.find((d) => d.id === selected) ?? diaries[0];
  useEffect(() => {
    let live = true;
    setError("");
    Promise.all([
      tuntunApi.listDiaries(),
      tuntunApi.listOrders(),
      tuntunApi.overview(),
    ])
      .then(([data, list, overview]) => {
        if (!live) return;
        setSaved(
          Object.fromEntries(
            overview.students.map((s) => [s.id, s.personality]),
          ),
        );
        setProfiles(data.personalities);
        setDiaries(data.diaries);
        setOrders(list);
        setOrderId(list[0]?.id ?? 0);
      })
      .catch((e) => {
        if (live) setError(e.message || "加载失败");
      });
    return () => {
      live = false;
    };
  }, [attempt]);
  async function perform(action: string, task: () => Promise<void>) {
    setBusy(action);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : "操作失败，请重试");
    } finally {
      setBusy("");
    }
  }
  function save(key: PersonalityKey) {
    return perform("保存性格", async () => {
      const { student } = await tuntunApi.setPersonality(activeStudentId, key);
      setSaved((prev) => ({ ...prev, [activeStudentId]: student.personality }));
    });
  }
  function generate() {
    return perform("生成日记", async () => {
      const generated = await tuntunApi.generateDiary(orderId, kind);
      // Creation can omit the owner fields joined by the gallery endpoint.
      const owner =
        orders.find((o) => o.id === orderId)?.requester ??
        students.find((s) => s.id === generated.student_id);
      const item = {
        ...generated,
        nickname: generated.nickname ?? owner?.nickname ?? "求助同学",
        agent_name: generated.agent_name ?? owner?.agent_name ?? "豚豚",
        building: generated.building ?? owner?.building ?? "",
        is_sample: false,
      };
      setDiaries((prev) => [item, ...prev.filter((d) => d.id !== item.id)]);
      pick(item.id);
    });
  }
  if (!profiles.length)
    return error ? (
      <>
        <ErrorBanner message={error} />
        <Button onClick={() => retry(attempt + 1)}>重新加载</Button>
      </>
    ) : (
      <Spinner />
    );
  return (
    <div className="space-y-5 text-sm">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">豚豚性格与手账日记</h1>
        <p className="text-xs text-[#667085]">
          原创矢量形象仅用于校园互助演示，不另作商用；AI 辅助内容已按规范加标识
        </p>
      </header>
      <h2 className="font-semibold">
        为 {student?.nickname} 选择性格{" "}
        <span className="ml-2 text-xs font-normal text-[#667085]">
          点击即保存，同步用于日记生成
        </span>
      </h2>
      <div className="grid gap-3 lg:grid-cols-3">
        {profiles.map((p) => (
          <button
            key={p.key}
            disabled={!!busy || !activeStudentId}
            aria-pressed={kind === p.key}
            onClick={() => save(p.key)}
            className={cn(
              "cursor-pointer space-y-3 rounded-xl border p-4 text-left text-xs leading-5 transition-colors",
              kind === p.key
                ? "border-brand bg-brand-soft"
                : "border-gray-200 bg-white hover:border-brand-line",
            )}
          >
            <span className="flex items-center gap-2 text-sm font-semibold">
              <span className="w-12 shrink-0">
                <Mascot kind={p.key} />
              </span>
              {p.name}
              {p.key === kind && (
                <Check size={17} className="ml-auto text-brand" />
              )}
            </span>
            {[
              ["问候", p.greeting],
              ["接单", p.accept_phrase],
              ["日记", p.diary_opening],
            ].map(([k, v]) => (
              <span key={k} className="grid grid-cols-[2rem_1fr] gap-1">
                <b className="text-brand">{k}</b>
                {v}
              </span>
            ))}
          </button>
        ))}
      </div>
      <section className="panel flex flex-wrap items-center gap-3 p-4">
        <label htmlFor="diary-order" className="font-semibold">
          互助订单
        </label>
        <select
          id="diary-order"
          className="min-w-0 max-w-full flex-1 basis-56 rounded-lg border border-gray-300 p-2"
          value={orderId}
          disabled={!!busy || !orders.length}
          onChange={(e) => setOrderId(Number(e.target.value))}
        >
          {!orders.length && <option value={0}>暂无订单，请先发起互助</option>}
          {orders.map((o) => (
            <option key={o.id} value={o.id}>
              {o.requester?.nickname} · {o.title}（{o.dropoff_loc}）
            </option>
          ))}
        </select>
        <select
          aria-label="日记性格"
          className="rounded-lg border border-gray-300 p-2"
          value={kind}
          disabled={!!busy || !activeStudentId}
          onChange={(e) => save(e.target.value as PersonalityKey)}
        >
          {profiles.map((p) => (
            <option key={p.key} value={p.key}>
              {p.name}
            </option>
          ))}
        </select>
        <Button disabled={!orderId || !!busy} onClick={generate}>
          <BookHeart size={16} />
          基于真实过程生成豚豚日记
        </Button>
      </section>
      <ErrorBanner message={error} />
      {busy && <p role="status">正在{busy}…</p>}
      <div className="grid items-start gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
        <section className="panel space-y-2 p-3">
          <h2 className="p-2 font-semibold">日记册 · {diaries.length} 篇</h2>
          <div className="max-h-[560px] space-y-2 overflow-auto">
            {diaries.map((d) => (
              <button
                key={d.id}
                aria-pressed={diary === d}
                onClick={() => pick(d.id)}
                className={cn(
                  "w-full cursor-pointer space-y-2 rounded-lg border p-3 text-left",
                  diary === d
                    ? "border-brand-line bg-brand-soft"
                    : "border-transparent hover:bg-gray-50",
                )}
              >
                <span className="block font-medium">{d.title}</span>
                <Badge>{d.personality_name}</Badge>
                <span className="block text-xs tabular-nums text-[#667085]">
                  {d.is_sample ? "示例" : "订单日记"} ·{" "}
                  {new Date(d.created_at).toLocaleString("zh-CN")}
                </span>
              </button>
            ))}
          </div>
        </section>
        {diary && (
          <section className="panel space-y-4 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">豚豚日记手账卡</h2>
              <Button
                disabled={!!busy}
                onClick={() =>
                  perform("导出分享图", () =>
                    exportPng(diary, mascot.current!.querySelector("svg")!),
                  )
                }
              >
                <Download size={16} />
                一键导出高清 PNG 分享图
              </Button>
            </div>
            <article className="space-y-5 rounded-xl border border-[#ebdfcd] bg-[#fffdf6] p-5 text-[#49382e] sm:p-7">
              <div className="flex items-center gap-4">
                <div className="w-24 shrink-0" ref={mascot}>
                  <Mascot kind={diary.personality} />
                </div>
                <div className="min-w-0 space-y-2">
                  <span className="text-xs text-[#896849]">
                    豚豚日记　/　{diary.personality_name}
                  </span>
                  <h3 className="break-words text-xl font-semibold">
                    {diary.title}
                  </h3>
                  <Badge tone="brand">
                    {diary.nickname} · {diary.agent_name}
                  </Badge>
                </div>
              </div>
              <p className="whitespace-pre-wrap break-words border-y border-dashed border-[#ebdfcd] py-5 leading-7">
                {diary.body_markdown}
              </p>
              <h4 className="font-semibold">互助足迹</h4>
              <ol className="ml-2 border-l border-[#ddc9ab]">
                {diary.timeline.map((t, i) => (
                  <li key={i} className="relative mb-3 flex gap-3 pl-4 text-sm">
                    <span className="absolute -left-1 top-1.5 size-2 rounded-full bg-[#bf8850]" />
                    <time className="tabular-nums text-[#896849]">
                      {t.time}
                    </time>
                    <span className="min-w-0 break-words">
                      {t.event.replace(/^\[[a-z._]+\]\s*/i, "")}
                    </span>
                  </li>
                ))}
              </ol>
              <div className="flex flex-wrap gap-2">
                {stats(diary).map((v) => (
                  <Badge key={v} tone="brand">
                    {v}
                  </Badge>
                ))}
              </div>
              <footer className="text-xs leading-5 text-[#896849]">
                {footer}
              </footer>
            </article>
          </section>
        )}
      </div>
    </div>
  );
}

async function exportPng(d: TuntunDiary, svg: SVGSVGElement) {
  const img = new Image();
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.removeAttribute("style");
  img.src =
    "data:image/svg+xml;charset=utf-8," +
    encodeURIComponent(new XMLSerializer().serializeToString(copy));
  await img.decode();
  await document.fonts.ready;
  const canvas = document.createElement("canvas");
  canvas.width = 900;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("浏览器无法绘制分享图");
  const ink = "#49382e",
    accent = "#896849";
  function box(
    x: number,
    y: number,
    w: number,
    h: number,
    r: number,
    color: string,
  ) {
    ctx!.fillStyle = color;
    ctx!.beginPath();
    ctx!.roundRect(x, y, w, h, r);
    ctx!.fill();
  }
  // Measure and paint with the same line breaks, including long timelines.
  function layout() {
    let y = 72;
    function paragraph(
      value: string,
      size: number,
      x = 72,
      color = ink,
      weight = 400,
    ) {
      ctx!.font =
        weight + " " + size + "px 'PingFang SC','Microsoft YaHei',sans-serif";
      ctx!.fillStyle = color;
      ctx!.textBaseline = "top";
      function line(s: string) {
        ctx!.fillText(s, x, y);
        y += Math.ceil(size * 1.55);
      }
      for (const section of value.split("\n")) {
        let current = "";
        for (const char of section) {
          if (current && ctx!.measureText(current + char).width > 828 - x) {
            line(current);
            current = "";
          }
          current += char;
        }
        line(current);
      }
    }
    ctx!.drawImage(img, 65, 63, 150, 150);
    paragraph("豚豚日记　/　" + d.personality_name, 21, 240, accent);
    paragraph(d.title, 34, 240, ink, 700);
    paragraph(d.nickname + " · " + d.agent_name, 22, 240, "#0f766e");
    y = Math.max(y + 26, 240);
    box(72, y, 756, 2, 1, "#ebdfcd");
    y += 30;
    paragraph(d.body_markdown, 25);
    y += 32;
    paragraph("互助足迹", 27, 72, ink, 700);
    y += 12;
    for (const t of d.timeline) {
      box(75, y + 10, 12, 12, 6, "#bf8850");
      paragraph(t.time + "　" + t.event, 22, 106);
      y += 14;
    }
    y += 18;
    let x = 72;
    ctx!.font = "500 20px 'PingFang SC','Microsoft YaHei',sans-serif";
    for (const value of stats(d)) {
      const w = Math.min(756, Math.ceil(ctx!.measureText(value).width) + 32);
      if (x + w > 828) {
        x = 72;
        y += 56;
      }
      box(x, y, w, 44, 22, "#e4f3ee");
      ctx!.fillStyle = "#0f766e";
      ctx!.fillText(value, x + 16, y + 11, w - 32);
      x += w + 12;
    }
    y += 82;
    paragraph(footer, 18, 72, accent);
    return y + 68;
  }
  canvas.height = layout();
  box(0, 0, 900, canvas.height, 0, "#f4ead9");
  box(24, 24, 852, canvas.height - 48, 32, "#fffdf6");
  layout();
  const blob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, "image/png"),
  );
  if (!blob) throw new Error("分享图导出失败，请重试");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "豚豚日记-" + d.id + ".png";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
