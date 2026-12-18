import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { BrandConfig } from "../api";
import type { StudentProfile } from "../tuntun-api";
import A2AOrderPage from "./A2AOrderPage";
import PrivacyGuardPage from "./PrivacyGuardPage";
import EscrowSandboxPage from "./EscrowSandboxPage";
import CreditTrustPage from "./CreditTrustPage";
import MatchingPage from "./MatchingPage";
import OperationsPage from "./OperationsPage";

type Props = {
  open: boolean;
  onClose: () => void;
  activeStudentId: number;
  students: StudentProfile[];
  brand: BrandConfig;
};

const tabs = [
  ["A2A 协议与消息 (#11)", A2AOrderPage],
  ["15条套话零泄露 (#12)", PrivacyGuardPage],
  ["担保4态与对账 (#13)", EscrowSandboxPage],
  ["信用与3类反刷分 (#14)", CreditTrustPage],
  ["10题匹配压测 (#15)", MatchingPage],
  ["模型热切换与换皮", null],
] as const;

export default function MentorInspectorModal(props: Props) {
  const [startTab, setStartTab] = useState(0);
  useEffect(() => {
    if (props.open) return;
    setStartTab(0);
    const privacy = () => setStartTab(1);
    window.addEventListener("tuntun:inspect-privacy", privacy);
    return () => window.removeEventListener("tuntun:inspect-privacy", privacy);
  }, [props.open]);
  return props.open ? <Inspector {...props} startTab={startTab} /> : null;
}

function Inspector({
  onClose,
  activeStudentId,
  students,
  brand,
  startTab,
}: Props & { startTab: number }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [tab, setTab] = useState(startTab);
  const Page = tabs[tab][1];
  useEffect(() => {
    const el = dialog.current!;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    el.showModal();
    return () => {
      el.close();
      document.body.style.overflow = overflow;
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-labelledby="mentor-title"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 m-0 flex h-dvh max-h-none w-full max-w-none items-center justify-center bg-black/45 p-3 backdrop:bg-transparent sm:p-6"
    >
      <div className="flex h-[92vh] w-full max-w-[1360px] flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
        <header className="shrink-0 border-b border-stone-200 p-4">
          <div className="flex items-center justify-between gap-3">
            <h1 id="mentor-title" className="font-semibold sm:text-lg">
              导师验收与技术协议专席（#11–#16 全指标核验）
            </h1>
            <button
              aria-label="关闭导师检验"
              onClick={onClose}
              className="rounded-full bg-stone-100 p-2 hover:bg-stone-200"
            >
              <X size={19} />
            </button>
          </div>
          <nav
            aria-label="检验项目"
            className="mt-3 flex gap-2 overflow-x-auto"
          >
            {tabs.map(([label], i) => (
              <button
                key={label}
                aria-pressed={tab === i}
                onClick={() => setTab(i)}
                className={`shrink-0 rounded-full px-4 py-2 text-sm ${tab === i ? "bg-brand text-white" : "bg-stone-100 hover:bg-teal-50"}`}
              >
                {label}
              </button>
            ))}
          </nav>
        </header>
        <div
          key={tab}
          className="flex-1 overflow-y-auto overscroll-contain bg-[#f5f6f8] p-5"
        >
          {Page ? (
            <Page activeStudentId={activeStudentId} students={students} />
          ) : (
            <OperationsPage brand={brand} />
          )}
        </div>
      </div>
    </dialog>
  );
}
