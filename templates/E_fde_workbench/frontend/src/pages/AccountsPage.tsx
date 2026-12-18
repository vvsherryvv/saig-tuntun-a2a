import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, UserPlus } from "lucide-react";
import { api, formatShortTime, ROLE_LABELS } from "../api";
import type { UserProfile, UserRole } from "../api";
import { Badge, Button, ErrorBanner, Modal, Spinner } from "../components/ui";

export default function AccountsPage({ currentUser }: { currentUser: UserProfile }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [department, setDepartment] = useState("客户交付部");
  const [role, setRole] = useState<UserRole>("member");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const accounts = useQuery({ queryKey: ["accounts"], queryFn: api.listAccounts });
  const audit = useQuery({ queryKey: ["audit"], queryFn: api.listAudit });

  const createMut = useMutation({
    mutationFn: api.createAccount,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["accounts"] });
      qc.invalidateQueries({ queryKey: ["audit"] });
      setOpen(false);
      setUsername("");
      setDisplayName("");
      setPassword("");
      setError(null);
    },
    onError: (e) => setError(e instanceof Error ? e.message : "创建失败"),
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) => api.updateAccount(id, { is_active }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["accounts"] });
      qc.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    createMut.mutate({ username: username.trim(), display_name: displayName.trim(), department, role, password });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#667085]">ACCOUNTS & GOVERNANCE</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#20242b]">账号与分级权限</h1>
          <p className="mt-1 text-sm text-[#667085]">企业角色分权管理（所有者 / 管理员 / 业务专员）与操作审计留痕。</p>
        </div>
        <Button onClick={() => setOpen(true)}>
          <UserPlus className="h-4 w-4" />
          新建成员账号
        </Button>
      </div>

      <section className="panel overflow-hidden">
        {accounts.isLoading ? (
          <Spinner />
        ) : accounts.error ? (
          <div className="p-5">
            <ErrorBanner message={accounts.error instanceof Error ? accounts.error.message : "无权查看账号列表"} />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-[#f8fafc] border-b border-[#e5e7eb] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="px-5 py-3">成员姓名 / 账号</th>
                  <th className="px-5 py-3">所属部门</th>
                  <th className="px-5 py-3">角色权限</th>
                  <th className="px-5 py-3">状态</th>
                  <th className="px-5 py-3">最近登录</th>
                  <th className="px-5 py-3 text-right">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#eef0f4]">
                {(accounts.data ?? []).map((u) => (
                  <tr key={u.id} className="hover:bg-[#f8fafc]">
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-[#20242b]">{u.display_name}</div>
                      <div className="font-mono text-xs text-[#667085]">{u.username}</div>
                    </td>
                    <td className="px-5 py-3.5 text-[#475467]">{u.department}</td>
                    <td className="px-5 py-3.5">
                      <Badge tone={u.role === "owner" ? "brand" : u.role === "admin" ? "warn" : "neutral"}>
                        <ShieldCheck className="h-3 w-3" />
                        {ROLE_LABELS[u.role]}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge tone={u.is_active ? "ok" : "danger"}>{u.is_active ? "正常启用" : "已停用"}</Badge>
                    </td>
                    <td className="px-5 py-3.5 tabular-nums text-xs text-[#667085]">{formatShortTime(u.last_login_at)}</td>
                    <td className="px-5 py-3.5 text-right">
                      {u.id !== currentUser.id ? (
                        <Button
                          size="sm"
                          variant={u.is_active ? "secondary" : "primary"}
                          onClick={() => toggleMut.mutate({ id: u.id, is_active: !u.is_active })}
                        >
                          {u.is_active ? "停用" : "恢复启用"}
                        </Button>
                      ) : (
                        <span className="text-xs text-[#98a2b3]">当前账号</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel p-5">
        <h2 className="text-sm font-semibold text-[#20242b]">安全与操作审计日志（最近 50 条）</h2>
        <div className="mt-3 divide-y divide-[#f2f4f7] max-h-72 overflow-y-auto">
          {(audit.data ?? []).map((log) => (
            <div key={log.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <span className="font-medium text-[#20242b]">{log.actor}</span>
                <Badge tone="neutral">{log.action}</Badge>
                <span className="truncate text-[#475467]">{log.detail || log.target}</span>
              </div>
              <span className="tabular-nums text-[#98a2b3]">{formatShortTime(log.created_at)}</span>
            </div>
          ))}
        </div>
      </section>

      <Modal
        open={open}
        onOpenChange={setOpen}
        title="新建企业成员账号"
        description="密码将通过 PBKDF2-SHA256 散列保存，不会明文落盘。"
      >
        <form onSubmit={handleCreate} className="space-y-3.5 text-sm">
          <ErrorBanner message={error} />
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">登录账号 *</span>
              <input
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="例如：wang_ops"
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">显示姓名 *</span>
              <input
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="例如：王经理"
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">所属部门</span>
              <input
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">角色级别</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-2.5 py-2 text-sm bg-white"
              >
                <option value="member">业务专员</option>
                <option value="admin">管理员</option>
              </select>
            </label>
          </div>
          <label className="block">
            <span className="text-xs font-medium text-[#344054]">初始密码（至少 6 位）*</span>
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
              取消
            </Button>
            <Button type="submit" disabled={createMut.isPending}>
              {createMut.isPending ? "创建中…" : "确认创建"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
