import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu, Palette } from "lucide-react";
import { api, applyBrandTheme } from "../api";
import type { BrandConfig } from "../api";
import { Badge, Button, ErrorBanner } from "../components/ui";

const THEME_PRESETS = [
  { name: "科技蓝（默认）", color: "#1d4ed8", hover: "#1e40af", soft: "#eff6ff", line: "#bfdbfe" },
  { name: "瑞江红（投研）", color: "#c91f2b", hover: "#a81925", soft: "#fff1f2", line: "#f1bac1" },
  { name: "深林绿（制造/医疗）", color: "#047857", hover: "#065f46", soft: "#ecfdf5", line: "#a7f3d0" },
  { name: "琥珀棕（零售/消费）", color: "#b45309", hover: "#92400e", soft: "#fffbeb", line: "#fde68a" },
  { name: "石墨黑（法务/政务）", color: "#1e293b", hover: "#0f172a", soft: "#f1f5f9", line: "#cbd5e1" },
];

export default function OperationsPage({ brand }: { brand: BrandConfig }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<BrandConfig>(brand);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const llm = useQuery({ queryKey: ["llm-status"], queryFn: api.llmStatus });
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");

  useEffect(() => {
    setForm(brand);
  }, [brand]);

  useEffect(() => {
    if (llm.data) {
      setBaseUrl(llm.data.base_url);
      setModel(llm.data.model);
    }
  }, [llm.data]);

  const brandMut = useMutation({
    mutationFn: api.updateBrand,
    onSuccess: (updated) => {
      applyBrandTheme(updated);
      qc.setQueryData(["brand"], updated);
      setSavedNotice("企业品牌与配色已生效并持久化至数据库");
      setError(null);
    },
    onError: (e) => setError(e instanceof Error ? e.message : "保存品牌失败"),
  });

  const llmMut = useMutation({
    mutationFn: api.updateLlm,
    onSuccess: () => {
      setApiKey("");
      qc.invalidateQueries({ queryKey: ["llm-status"] });
      setSavedNotice("模型运行配置已更新");
      setError(null);
    },
    onError: (e) => setError(e instanceof Error ? e.message : "更新模型配置失败"),
  });

  function saveBrand(e: FormEvent) {
    e.preventDefault();
    brandMut.mutate(form);
  }

  function saveLlm(e: FormEvent) {
    e.preventDefault();
    llmMut.mutate({
      base_url: baseUrl.trim(),
      model: model.trim(),
      api_key: apiKey.trim() || undefined,
    });
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#667085]">BRANDING & RUNTIME</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#20242b]">品牌换皮与模型运行</h1>
        <p className="mt-1 text-sm text-[#667085]">
          10 秒切换甲方企业品牌与配色方案，并支持现场主办方或企业私有大模型接口热切换。
        </p>
      </div>

      <ErrorBanner message={error} />
      {savedNotice && (
        <div className="flex items-center gap-2 rounded-lg border border-[#abefc6] bg-[#ecfdf3] px-3.5 py-2.5 text-sm text-[#067647]">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{savedNotice}</span>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        {/* Enterprise Branding Config */}
        <form onSubmit={saveBrand} className="panel p-6 space-y-4">
          <div className="flex items-center gap-2 border-b border-[#eef0f4] pb-3">
            <Palette className="h-4 w-4 text-brand" />
            <h2 className="text-sm font-semibold text-[#20242b]">企业专属品牌配置（即时生效）</h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">甲方企业名称</span>
              <input
                value={form.org_name}
                onChange={(e) => setForm({ ...form, org_name: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">平台名称</span>
              <input
                value={form.product_title}
                onChange={(e) => setForm({ ...form, product_title: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">英文副标题</span>
              <input
                value={form.product_subtitle}
                onChange={(e) => setForm({ ...form, product_subtitle: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">徽标缩写（1~4字）</span>
              <input
                maxLength={4}
                value={form.monogram}
                onChange={(e) => setForm({ ...form, monogram: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
          </div>

          <label className="block">
            <span className="text-xs font-medium text-[#344054]">登录页主标语</span>
            <input
              value={form.tagline}
              onChange={(e) => setForm({ ...form, tagline: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>

          <div>
            <span className="text-xs font-medium text-[#344054]">行业配色预设</span>
            <div className="mt-2 flex flex-wrap gap-2">
              {THEME_PRESETS.map((p) => (
                <button
                  key={p.name}
                  type="button"
                  onClick={() =>
                    setForm({
                      ...form,
                      brand_color: p.color,
                      brand_hover: p.hover,
                      brand_soft: p.soft,
                      brand_line: p.line,
                    })
                  }
                  className="inline-flex items-center gap-2 rounded-lg border border-[#d0d5dd] bg-white px-2.5 py-1.5 text-xs hover:bg-[#f8fafc] cursor-pointer"
                >
                  <span className="h-3 w-3 rounded-full" style={{ background: p.color }} />
                  {p.name}
                </button>
              ))}
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs text-[#475467]">
            <input
              type="checkbox"
              checked={form.demo_mode}
              onChange={(e) => setForm({ ...form, demo_mode: e.target.checked })}
            />
            在登录页显示现场演示快捷填充按钮（正式交付企业时建议关闭）
          </label>

          <div className="pt-2">
            <Button type="submit" disabled={brandMut.isPending}>
              {brandMut.isPending ? "正在保存…" : "保存并立即应用品牌"}
            </Button>
          </div>
        </form>

        {/* Runtime LLM Hot-Switch */}
        <form onSubmit={saveLlm} className="panel p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#eef0f4] pb-3">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-brand" />
              <h2 className="text-sm font-semibold text-[#20242b]">大模型接口热切换</h2>
            </div>
            <Badge tone={llm.data?.configured ? "ok" : "neutral"}>
              {llm.data?.configured ? `已启用 · ${llm.data.model}` : "离线确定性模式"}
            </Badge>
          </div>

          <label className="block">
            <span className="text-xs font-medium text-[#344054]">OpenAI 兼容接口地址（Base URL）</span>
            <input
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://api.openai.com/v1"
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[#344054]">模型名称</span>
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="例如：deepseek-chat / gpt-4o-mini"
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[#344054]">
              API Key {llm.data?.api_key_masked ? `（当前：${llm.data.api_key_masked}）` : ""}
            </span>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="留空保留原密钥"
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>

          {llm.data && (
            <div className="rounded-lg bg-[#f8fafc] border border-[#eef0f4] p-3 text-xs text-[#475467] flex flex-wrap gap-4">
              <span>已调用：{llm.data.usage.calls ?? 0} / {llm.data.max_calls} 次</span>
              <span>已用 Token：{llm.data.usage.total_tokens ?? 0} / {llm.data.max_tokens}</span>
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-2">
            <Button type="submit" disabled={llmMut.isPending}>
              {llmMut.isPending ? "保存中…" : "保存模型配置"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={llmMut.isPending}
              onClick={() => llmMut.mutate({ api_key: "" })}
            >
              清除密钥并切回离线模式
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
