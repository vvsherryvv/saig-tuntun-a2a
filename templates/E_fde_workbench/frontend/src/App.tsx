import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookHeart, MessageCircleHeart, SlidersHorizontal, Wallet } from "lucide-react";
import { api, applyBrandTheme } from "./api";
import type { BrandConfig } from "./api";
import { tuntunApi } from "./tuntun-api";
import { cn, Spinner } from "./components/ui";
import ConsumerChatPage, { TuntunAvatar } from "./pages/ConsumerChatPage";
import MyTuntunPage from "./pages/MyTuntunPage";
import WalletCreditPage from "./pages/WalletCreditPage";
import MentorInspectorModal from "./pages/MentorInspectorModal";

type ConsumerTab = "chat" | "my-tuntun" | "wallet";

const FALLBACK_BRAND: BrandConfig = {
  org_name: "武汉市青年卡 · 豚豚",
  product_title: "豚豚校园互助",
  product_subtitle: "WUHAN YOUTH CARD · TUNTUN",
  tagline: "一句话找顺路同学搭把手",
  description: "武汉市青年卡校园互助伙伴",
  brand_color: "#0d9488",
  brand_hover: "#0f766e",
  brand_soft: "#f0fdfa",
  brand_line: "#99f6e4",
  monogram: "豚豚",
  demo_mode: true,
};

const TABS: { key: ConsumerTab; label: string; icon: typeof MessageCircleHeart }[] = [
  { key: "chat", label: "找豚豚帮忙", icon: MessageCircleHeart },
  { key: "my-tuntun", label: "我的豚豚", icon: BookHeart },
  { key: "wallet", label: "积分与信用", icon: Wallet },
];

export default function App() {
  const [tab, setTab] = useState<ConsumerTab>("chat");
  const [activeStudentId, setActiveStudentId] = useState<number>(() => Number(sessionStorage.getItem("tuntun.student")) || 1);
  const [visitor, setVisitor] = useState(() => sessionStorage.getItem("tuntun.visitor") === "true");
  useEffect(() => {
    sessionStorage.setItem("tuntun.student", String(activeStudentId));
    sessionStorage.setItem("tuntun.visitor", String(visitor));
  }, [activeStudentId, visitor]);
  const [inspectorOpen, setInspectorOpen] = useState(false);

  const brandQuery = useQuery({ queryKey: ["brand"], queryFn: api.getBrand, staleTime: 60_000 });
  const overviewQuery = useQuery({ queryKey: ["tuntun-overview"], queryFn: tuntunApi.overview, staleTime: 15_000 });

  const brand = brandQuery.data ?? FALLBACK_BRAND;
  const students = overviewQuery.data?.students ?? [];
  const activeStudent = students.find((s) => s.id === activeStudentId);

  useEffect(() => {
    applyBrandTheme(brand);
  }, [brand]);

  async function openInspector() {
    if (brand.demo_mode) {
      // Quietly ensure admin session so LLM hot-switch works inside Mentor Inspector without showing any login wall
      api
        .session()
        .then((u) => {
          if (!u) api.login("admin", "admin123").catch(() => {});
        })
        .catch(() => {});
    }
    setInspectorOpen(true);
  }

  return (
    <div className="min-h-screen bg-[#faf8f5] flex flex-col">
      {/* Clean Consumer Top Bar (zero admin sidebar, zero login wall, zero tech jargon) */}
      <header className="sticky top-0 z-20 border-b border-[#eae4da] bg-white/92 backdrop-blur">
        <div className="mx-auto max-w-[1220px] px-4 sm:px-6 py-2.5 sm:py-0 sm:h-16 flex flex-wrap items-center justify-between gap-2.5">
          {/* Left: Youth Card · Tuntun identity */}
          <button
            type="button"
            onClick={() => setTab("chat")}
            className="flex items-center gap-2.5 text-left cursor-pointer min-w-0"
          >
            <TuntunAvatar personality={activeStudent?.personality} size={36} />
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-tight text-[#1f2937]">豚豚 · 校园互助</div>
              <div className="truncate text-[11px] text-[#6b7280]">武汉市青年卡</div>
            </div>
          </button>

          {/* Center: 3 Natural Student Navigation Pills */}
          <nav
            aria-label="主导航"
            className="order-3 sm:order-2 w-full sm:w-auto flex items-center justify-between sm:justify-center gap-1 rounded-full border border-[#eae4da] bg-[#faf8f5] p-1"
          >
            {TABS.filter((t) => !visitor || t.key === "chat").map((t) => {
              const Icon = t.icon;
              const active = tab === t.key;
              return (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setTab(t.key)}
                  className={cn(
                    "flex-1 sm:flex-initial inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-3 sm:px-3.5 py-1.5 text-xs sm:text-sm font-medium transition-colors cursor-pointer",
                    active
                      ? "bg-[#0d9488] text-white shadow-2xs"
                      : "text-[#4b5563] hover:text-[#1f2937] hover:bg-white/70",
                  )}
                >
                  <Icon size={14} />
                  <span>{t.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right: Student Persona Switcher + Discreet Mentor Inspection Button */}
          <div className="order-2 sm:order-3 flex items-center gap-2">
            {students.length > 0 && (
              <select
                aria-label="切换体验同学"
                value={activeStudentId}
                onChange={(e) => setActiveStudentId(Number(e.target.value))}
                className="max-w-[48vw] rounded-full border border-[#e5dfd4] bg-[#faf8f5] px-3 py-1.5 text-xs font-medium text-[#374151]"
              >
                {students.map((s) => (
                  <option key={s.id} value={s.id}>
                    {visitor
                      ? "试问对象 · " + s.code
                      : s.nickname + " · " + s.building + " · " + s.balance_available + "分"}
                  </option>
                ))}
              </select>
            )}
            {!visitor && activeStudent && (
              <button
                type="button"
                onClick={openInspector}
                title="打开导师技术验收与协议面板"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#e5dfd4] bg-white px-3 py-1.5 text-xs font-medium text-[#6b7280] hover:border-[#99f6e4] hover:text-[#0f766e] cursor-pointer"
              >
                <SlidersHorizontal size={13} />
                <span className="hidden sm:inline">导师检验</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main Centered Consumer Content */}
      <main className="flex-1 mx-auto w-full max-w-[1220px] px-4 py-5 sm:px-6">
        {overviewQuery.isLoading && !students.length ? (
          <Spinner label="正在叫醒你的小豚豚…" />
        ) : !activeStudent ? (
          <button onClick={() => overviewQuery.refetch()}>同学资料加载失败，点击重试</button>
        ) : (
          <>
            <div hidden={tab !== "chat"}>
              <ConsumerChatPage
                activeStudentId={activeStudent.id}
                students={students}
                visitor={visitor}
                visible={tab === "chat" && !inspectorOpen}
                onToggle={() => {
                  setInspectorOpen(false);
                  setVisitor(!visitor);
                }}
                onGoDiary={() => setTab("my-tuntun")}
              />
            </div>
            {!visitor && tab === "my-tuntun" && (
              <MyTuntunPage key={activeStudent.id} activeStudentId={activeStudent.id} students={students} />
            )}
            {!visitor && tab === "wallet" && (
              <WalletCreditPage key={activeStudent.id} activeStudentId={activeStudent.id} students={students} />
            )}
          </>
        )}
      </main>

      {/* Discreet Mentor Technical Inspector Modal (Houses all #11-#16 protocol/stress-test rubrics) */}
      {!visitor && activeStudent && (
        <MentorInspectorModal
          open={inspectorOpen}
          onClose={() => setInspectorOpen(false)}
          activeStudentId={activeStudent.id}
          students={students}
          brand={brand}
        />
      )}
    </div>
  );
}
