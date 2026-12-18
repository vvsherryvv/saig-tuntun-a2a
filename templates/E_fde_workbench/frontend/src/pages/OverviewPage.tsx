import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FolderKanban,
  TrendingUp,
} from "lucide-react";
import { api, formatShortTime, PRIORITY_META, STATUS_META } from "../api";
import { Badge, ErrorBanner, Spinner } from "../components/ui";

export default function OverviewPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: api.dashboard,
  });

  if (isLoading) return <Spinner label="正在汇总工作台实时指标…" />;
  if (error || !data) return <ErrorBanner message={error instanceof Error ? error.message : "无法读取工作台概览"} />;

  const maxStatusCount = Math.max(1, ...data.status_breakdown.map((s) => s.count));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#667085]">EXECUTIVE OVERVIEW</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#20242b]">业务总览与交付态势</h1>
          <p className="mt-1 text-sm text-[#667085]">实时聚合持久化业务单据、知识溯源资产与操作审计流。</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {[
            { fmt: "xlsx", label: "Excel" },
            { fmt: "docx", label: "Word" },
            { fmt: "pptx", label: "PPT" },
            { fmt: "html", label: "HTML" },
            { fmt: "csv", label: "CSV" },
          ].map((ex) => (
            <a
              key={ex.fmt}
              href={`/api/export/${ex.fmt}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#d0d5dd] bg-white px-3 py-1.5 text-xs font-medium text-[#344054] hover:bg-[#f9fafb]"
            >
              <Download className="h-3.5 w-3.5 text-[#667085]" />
              {ex.label}
            </a>
          ))}
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="panel p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#667085]">
            <span>在库业务事项</span>
            <FolderKanban className="h-4 w-4 text-brand" />
          </div>
          <div className="mt-2.5 text-3xl font-semibold tabular-nums text-[#20242b]">{data.total_items}</div>
          <p className="mt-1 text-xs text-[#667085]">已闭环 {data.completed_items} 项 · 持久化落库</p>
        </div>

        <div className="panel p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#667085]">
            <span>高优先级待办</span>
            <AlertTriangle className="h-4 w-4 text-[#b54708]" />
          </div>
          <div className="mt-2.5 text-3xl font-semibold tabular-nums text-[#20242b]">{data.high_priority_open}</div>
          <p className="mt-1 text-xs text-[#667085]">需负责人优先推进或复核</p>
        </div>

        <div className="panel p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#667085]">
            <span>核心指标合计</span>
            <TrendingUp className="h-4 w-4 text-[#067647]" />
          </div>
          <div className="mt-2.5 text-3xl font-semibold tabular-nums text-[#20242b]">
            {data.total_metric_value.toLocaleString("zh-CN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
          </div>
          <p className="mt-1 text-xs text-[#667085]">单位随单据业务口径（默认万元）</p>
        </div>

        <div className="panel p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#667085]">
            <span>知识库与 AI 协同</span>
            <Bot className="h-4 w-4 text-brand" />
          </div>
          <div className="mt-2.5 text-3xl font-semibold tabular-nums text-[#20242b]">{data.document_count}</div>
          <p className="mt-1 text-xs text-[#667085]">
            {data.chunk_count} 个可溯源片段 · AI 问答 {data.ai_run_count} 次
          </p>
        </div>
      </div>

      {/* Main split content */}
      <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5">
        {/* Priority queue */}
        <section className="panel overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#e5e7eb] px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-[#20242b]">重点推进事项</h2>
              <p className="text-xs text-[#667085]">点击进入分屏台账查看完整来源与跟进记录</p>
            </div>
            <Link
              to="/workbench"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand hover:underline"
            >
              全部台账
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="divide-y divide-[#eef0f4]">
            {data.priority_items.map((item) => {
              const st = STATUS_META[item.status];
              const pr = PRIORITY_META[item.priority];
              return (
                <Link
                  key={item.id}
                  to={`/workbench?item=${item.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#f8fafc] transition-colors"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs text-[#667085]">{item.code}</span>
                      <Badge tone={pr.tone}>{pr.label}</Badge>
                      <span className="text-xs text-[#667085]">{item.category}</span>
                    </div>
                    <p className="mt-1 truncate text-sm font-medium text-[#20242b]">{item.title}</p>
                    <p className="mt-0.5 truncate text-xs text-[#667085]">
                      负责人：{item.owner_name} · 来源：{item.source_ref}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <div className="text-right">
                      <div className="text-sm font-semibold tabular-nums text-[#20242b]">
                        {item.metric_value.toLocaleString("zh-CN")}
                      </div>
                      <div className="text-[11px] text-[#667085]">{item.metric_label}</div>
                    </div>
                    <Badge tone={st.tone}>{st.label}</Badge>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>

        {/* Right rail: Status distribution + audit stream */}
        <div className="space-y-5">
          <section className="panel p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#20242b]">流程状态分布</h2>
              <FileSpreadsheet className="h-4 w-4 text-[#667085]" />
            </div>
            <div className="mt-4 space-y-3">
              {data.status_breakdown.map((s) => (
                <div key={s.status}>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#344054] font-medium">{s.label}</span>
                    <span className="tabular-nums text-[#667085]">{s.count} 项</span>
                  </div>
                  <div className="mt-1.5 h-2 rounded-full bg-[#f2f4f7] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-brand transition-all"
                      style={{ width: `${Math.round((s.count / maxStatusCount) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="panel p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#20242b]">操作审计轨迹</h2>
              <CheckCircle2 className="h-4 w-4 text-[#067647]" />
            </div>
            <div className="mt-3.5 space-y-3 max-h-64 overflow-y-auto pr-1">
              {data.recent_audit.map((log) => (
                <div key={log.id} className="flex items-start justify-between gap-3 text-xs border-b border-[#f2f4f7] pb-2.5 last:border-0 last:pb-0">
                  <div className="min-w-0">
                    <span className="font-medium text-[#20242b]">{log.actor}</span>
                    <span className="mx-1.5 text-[#98a2b3]">·</span>
                    <span className="text-[#475467]">{log.detail || log.action}</span>
                    <div className="mt-0.5 font-mono text-[11px] text-[#98a2b3]">{log.target}</div>
                  </div>
                  <span className="shrink-0 tabular-nums text-[11px] text-[#98a2b3]">
                    {formatShortTime(log.created_at)}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
