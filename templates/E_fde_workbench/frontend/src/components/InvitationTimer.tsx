import { useEffect, useState } from "react";

// Informational only. The server owns settlement, including after the tab closes.
export function InvitationTimer({ due }: { due: string }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = Math.max(0, Math.ceil((Date.parse(due) - now) / 1000));
  const clock = [Math.floor(seconds / 60), seconds % 60].map(n => String(n).padStart(2,"0")).join(":");
  return <span className="block text-xs font-medium tabular-nums text-amber-800">
    {seconds ? `接单剩余 ${clock} · 首次邀约满 30 秒无人接单，积分自动全额退回` : "接单时间已到，正在核对结算状态…"}
  </span>;
}
