import { useState } from "react";
import type { FormEvent } from "react";
import { Eye, EyeOff, KeyRound, LockKeyhole, ShieldCheck, Sparkles, UserRound } from "lucide-react";
import { api } from "../api";
import type { BrandConfig, UserProfile } from "../api";
import { Button, ErrorBanner } from "../components/ui";

export default function LoginPage({
  brand,
  onSuccess,
  notice,
}: {
  brand: BrandConfig;
  onSuccess: (user: UserProfile) => void;
  notice?: string | null;
}) {
  const [username, setUsername] = useState(brand.demo_mode ? "admin" : "");
  const [password, setPassword] = useState(brand.demo_mode ? "admin123" : "");
  const [showPwd, setShowPwd] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      const user = await api.login(username.trim(), password);
      onSuccess(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败，请检查账号或密码");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#f5f6f8] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-[1.15fr_0.95fr] overflow-hidden rounded-2xl border border-[#e5e7eb] bg-white shadow-sm">
        {/* Left editorial brand panel */}
        <aside className="hidden lg:flex flex-col justify-between bg-[#171b22] text-white p-10">
          <div>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-xl bg-brand flex items-center justify-center font-bold text-sm tracking-tight text-white shadow-sm">
                  {brand.monogram}
                </div>
                <div>
                  <div className="text-sm font-semibold tracking-tight">{brand.org_name}</div>
                  <div className="text-[11px] uppercase tracking-[0.14em] text-white/55">{brand.product_subtitle}</div>
                </div>
              </div>
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white/80">
                <ShieldCheck className="h-4 w-4" />
              </span>
            </div>

            <p className="mt-10 text-xs font-medium uppercase tracking-[0.18em] text-white/50">
              {brand.product_subtitle}
            </p>
            <h2 className="mt-3 text-3xl font-semibold leading-snug tracking-tight text-white">
              {brand.tagline}
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-white/70">{brand.description}</p>
          </div>

          <div className="mt-10 space-y-3 border-t border-white/10 pt-6 text-xs text-white/75">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-white/60 shrink-0" />
              <span>账号分级授权（所有者 / 管理员 / 业务专员），密码 PBKDF2-SHA256 散列存储</span>
            </div>
            <div className="flex items-center gap-2.5">
              <LockKeyhole className="h-4 w-4 text-white/60 shrink-0" />
              <span>SQLite WAL 本机持久化与操作审计留痕，支持无外网局域网离线运行</span>
            </div>
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-4 w-4 text-white/60 shrink-0" />
              <span>OpenAPI 契约驱动与运行时大模型热切换，一键导出多格式正式报告</span>
            </div>
          </div>
        </aside>

        {/* Right login form */}
        <form onSubmit={handleSubmit} className="p-8 sm:p-10 flex flex-col justify-center">
          <div className="flex items-center gap-3 lg:hidden mb-6">
            <div className="h-9 w-9 rounded-lg bg-brand flex items-center justify-center font-bold text-xs text-white">
              {brand.monogram}
            </div>
            <div>
              <div className="text-sm font-semibold text-[#20242b]">{brand.org_name}</div>
              <div className="text-[11px] uppercase tracking-wider text-[#667085]">{brand.product_subtitle}</div>
            </div>
          </div>

          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-[#20242b]">{brand.product_title}</h1>
            <p className="mt-1.5 text-sm text-[#667085]">请使用企业分配账号登录工作台</p>
          </div>

          {notice && (
            <div className="mt-4 rounded-lg border border-[#fedf89] bg-[#fffaeb] px-3.5 py-2.5 text-xs text-[#b54708]">
              {notice}
            </div>
          )}

          <div className="mt-6 space-y-4">
            <ErrorBanner message={error} />

            <label className="block">
              <span className="text-xs font-medium text-[#344054]">登录账号</span>
              <div className="mt-1.5 relative">
                <UserRound className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#98a2b3]" />
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="请输入账号，如 admin"
                  autoComplete="username"
                  required
                  className="w-full rounded-lg border border-[#d0d5dd] bg-white pl-9 pr-3 py-2.5 text-sm text-[#20242b] placeholder:text-[#98a2b3]"
                />
              </div>
            </label>

            <label className="block">
              <span className="text-xs font-medium text-[#344054]">登录密码</span>
              <div className="mt-1.5 relative">
                <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#98a2b3]" />
                <input
                  type={showPwd ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="请输入密码"
                  autoComplete="current-password"
                  required
                  className="w-full rounded-lg border border-[#d0d5dd] bg-white pl-9 pr-10 py-2.5 text-sm text-[#20242b] placeholder:text-[#98a2b3]"
                />
                <button
                  type="button"
                  onClick={() => setShowPwd((v) => !v)}
                  aria-label={showPwd ? "隐藏密码" : "显示密码"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[#667085] hover:text-[#20242b] cursor-pointer"
                >
                  {showPwd ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </label>

            <Button type="submit" disabled={busy || !username.trim() || !password} className="w-full py-2.5">
              {busy ? "正在验证身份…" : "进入工作台"}
            </Button>

            {brand.demo_mode && (
              <div className="rounded-lg border border-[#e5e7eb] bg-[#f8fafc] p-3.5 text-xs text-[#475467]">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-medium text-[#20242b]">
                    <Sparkles className="h-3.5 w-3.5 text-brand" />
                    现场演示快捷账号
                  </span>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setUsername("admin");
                        setPassword("admin123");
                      }}
                      className="rounded border border-[#d0d5dd] bg-white px-2 py-0.5 text-[11px] font-medium hover:bg-[#f2f4f7] cursor-pointer"
                    >
                      管理员
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setUsername("analyst");
                        setPassword("demo1234");
                      }}
                      className="rounded border border-[#d0d5dd] bg-white px-2 py-0.5 text-[11px] font-medium hover:bg-[#f2f4f7] cursor-pointer"
                    >
                      业务专员
                    </button>
                  </div>
                </div>
                <p className="mt-1.5 text-[11px] text-[#667085]">
                  正式交付企业时，在「品牌与运行」关闭演示模式并通过环境变量设置管理员密码。
                </p>
              </div>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
