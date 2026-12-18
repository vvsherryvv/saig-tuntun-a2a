import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import type { SortingState } from "@tanstack/react-table";
import {
  ArrowUpDown,
  FileText,
  MessageSquarePlus,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { api, formatShortTime, PRIORITY_META, STATUS_META } from "../api";
import type { ItemPriority, ItemStatus, WorkspaceItem } from "../api";
import { Badge, Button, cn, ErrorBanner, Modal, Spinner } from "../components/ui";

const columnHelper = createColumnHelper<WorkspaceItem>();

export default function WorkbenchPage() {
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [selectedId, setSelectedId] = useState<number | null>(() => {
    const raw = Number(searchParams.get("item"));
    return Number.isFinite(raw) && raw > 0 ? raw : null;
  });
  const [createOpen, setCreateOpen] = useState(false);
  const [noteText, setNoteText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  // Create form fields
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("交付项目");
  const [ownerName, setOwnerName] = useState("张明远");
  const [priority, setPriority] = useState<ItemPriority>("medium");
  const [metricLabel, setMetricLabel] = useState("预计金额(万元)");
  const [metricValue, setMetricValue] = useState("15");
  const [sourceRef, setSourceRef] = useState("客户现场访谈记录");
  const [summary, setSummary] = useState("");
  const [tagsText, setTagsText] = useState("现场定制, 高频闭环");

  useEffect(() => {
    const qParam = searchParams.get("q");
    if (qParam !== null && qParam !== query) setQuery(qParam);
  }, [searchParams]);

  const { data: items = [], isLoading, error } = useQuery({
    queryKey: ["items", query, statusFilter],
    queryFn: () => api.listItems({ q: query, status: statusFilter }),
  });

  const selectedItem = useMemo(() => {
    if (!items.length) return null;
    return items.find((i) => i.id === selectedId) ?? items[0];
  }, [items, selectedId]);

  const createMut = useMutation({
    mutationFn: api.createItem,
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      setSelectedId(created.id);
      setCreateOpen(false);
      setTitle("");
      setSummary("");
      setFormError(null);
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : "创建失败"),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<WorkspaceItem> }) => api.updateItem(id, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: api.deleteItem,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      setSelectedId(null);
    },
  });

  const noteMut = useMutation({
    mutationFn: ({ id, content }: { id: number; content: string }) => api.addNote(id, content),
    onSuccess: () => {
      setNoteText("");
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const columns = useMemo(
    () => [
      columnHelper.accessor("code", {
        header: "单据编号",
        cell: (info) => <span className="font-mono text-xs text-[#667085] whitespace-nowrap">{info.getValue()}</span>,
      }),
      columnHelper.accessor("title", {
        header: "业务事项",
        cell: (info) => (
          <div className="max-w-[205px]">
            <div className="truncate font-medium text-[#20242b]">{info.getValue()}</div>
            <div className="truncate text-xs text-[#667085]">{info.row.original.category} · {info.row.original.owner_name}</div>
          </div>
        ),
      }),
      columnHelper.accessor("status", {
        header: "状态",
        cell: (info) => {
          const meta = STATUS_META[info.getValue()];
          return <Badge tone={meta.tone}>{meta.label}</Badge>;
        },
      }),
      columnHelper.accessor("priority", {
        header: "优先级",
        cell: (info) => {
          const meta = PRIORITY_META[info.getValue()];
          return <Badge tone={meta.tone}>{meta.label}</Badge>;
        },
      }),
      columnHelper.accessor("metric_value", {
        header: "核心指标",
        cell: (info) => (
          <div className="text-right tabular-nums whitespace-nowrap">
            <div className="font-medium text-[#20242b]">{info.getValue().toLocaleString("zh-CN")}</div>
            <div className="text-[11px] text-[#667085]">{info.row.original.metric_label}</div>
          </div>
        ),
      }),
    ],
    [],
  );

  const table = useReactTable({
    data: items,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    createMut.mutate({
      title,
      category,
      owner_name: ownerName,
      status: "open",
      priority,
      metric_label: metricLabel,
      metric_value: Number(metricValue) || 0,
      source_ref: sourceRef,
      summary,
      tags: tagsText.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
    });
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#667085]">SPLIT WORKBENCH</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#20242b]">业务台账与分屏协作</h1>
          <p className="mt-1 text-sm text-[#667085]">支持多维度排序筛选、来源溯源、状态流转与时间线批注。</p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" />
          新建业务单据
        </Button>
      </div>

      {/* Filter Toolbar */}
      <div className="panel p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { value: "", label: "全部" },
            { value: "open", label: "待启动" },
            { value: "in_progress", label: "推进中" },
            { value: "review", label: "待复核" },
            { value: "done", label: "已闭环" },
          ].map((tab) => (
            <button
              key={tab.value}
              type="button"
              onClick={() => setStatusFilter(tab.value)}
              className={cn(
                "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                statusFilter === tab.value
                  ? "bg-brand-soft text-brand border border-brand-line"
                  : "text-[#475467] hover:bg-[#f2f4f7]",
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#98a2b3]" />
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              if (searchParams.has("q")) setSearchParams({});
            }}
            placeholder="搜索编号、事项、负责人或来源…"
            className="w-full rounded-lg border border-[#d0d5dd] bg-white pl-8 pr-3 py-1.5 text-xs text-[#20242b]"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error instanceof Error ? error.message : "加载台账失败"} />}

      {/* Split Workspace: Left TanStack Table + Right Detail Dossier */}
      <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5 items-start">
        <section className="panel overflow-hidden">
          {isLoading ? (
            <Spinner />
          ) : items.length === 0 ? (
            <div className="py-16 text-center text-sm text-[#667085]">当前筛选条件下暂无业务单据。</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="bg-[#f8fafc] border-b border-[#e5e7eb] text-xs font-medium text-[#667085]">
                  {table.getHeaderGroups().map((hg) => (
                    <tr key={hg.id}>
                      {hg.headers.map((header) => (
                        <th key={header.id} className="px-3 py-3 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className="inline-flex items-center gap-1 hover:text-[#20242b] cursor-pointer"
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <ArrowUpDown className="h-3 w-3 opacity-50" />
                          </button>
                        </th>
                      ))}
                    </tr>
                  ))}
                </thead>
                <tbody className="divide-y divide-[#eef0f4]">
                  {table.getRowModel().rows.map((row) => {
                    const active = selectedItem?.id === row.original.id;
                    return (
                      <tr
                        key={row.id}
                        onClick={() => setSelectedId(row.original.id)}
                        className={cn(
                          "cursor-pointer transition-colors",
                          active ? "bg-brand-soft/65" : "hover:bg-[#f8fafc]",
                        )}
                      >
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id} className="px-3 py-3 align-middle">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Right Split Detail Dossier */}
        <aside className="panel p-5 sticky top-20">
          {!selectedItem ? (
            <div className="py-12 text-center text-sm text-[#667085]">选择左侧任一单据以查看详情与批注。</div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-3 border-b border-[#eef0f4] pb-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-[#667085]">{selectedItem.code}</span>
                    <Badge tone={PRIORITY_META[selectedItem.priority].tone}>
                      {PRIORITY_META[selectedItem.priority].label}
                    </Badge>
                  </div>
                  <h2 className="mt-1.5 text-base font-semibold leading-snug text-[#20242b]">
                    {selectedItem.title}
                  </h2>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label="删除单据"
                  onClick={() => {
                    if (window.confirm(`确认删除单据 ${selectedItem.code}？`)) {
                      deleteMut.mutate(selectedItem.id);
                    }
                  }}
                >
                  <Trash2 className="h-4 w-4 text-[#b42318]" />
                </Button>
              </div>

              {/* Status & Priority quick controls */}
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-xs">
                  <span className="text-[#667085]">当前状态</span>
                  <select
                    value={selectedItem.status}
                    onChange={(e) =>
                      updateMut.mutate({ id: selectedItem.id, body: { status: e.target.value as ItemStatus } })
                    }
                    className="mt-1 w-full rounded-lg border border-[#d0d5dd] bg-white px-2.5 py-1.5 text-xs text-[#20242b]"
                  >
                    <option value="open">待启动</option>
                    <option value="in_progress">推进中</option>
                    <option value="review">待复核</option>
                    <option value="done">已闭环</option>
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="text-[#667085]">优先级</span>
                  <select
                    value={selectedItem.priority}
                    onChange={(e) =>
                      updateMut.mutate({ id: selectedItem.id, body: { priority: e.target.value as ItemPriority } })
                    }
                    className="mt-1 w-full rounded-lg border border-[#d0d5dd] bg-white px-2.5 py-1.5 text-xs text-[#20242b]"
                  >
                    <option value="high">高优先</option>
                    <option value="medium">中优先</option>
                    <option value="low">低优先</option>
                  </select>
                </label>
              </div>

              <div className="rounded-lg border border-[#eef0f4] bg-[#f8fafc] p-3.5 space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-[#667085]">业务分类 / 负责人</span>
                  <span className="font-medium text-[#20242b]">{selectedItem.category} · {selectedItem.owner_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#667085]">{selectedItem.metric_label}</span>
                  <span className="font-semibold tabular-nums text-[#20242b]">
                    {selectedItem.metric_value.toLocaleString("zh-CN")}
                  </span>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <span className="text-[#667085] shrink-0">证据来源</span>
                  <span className="text-right font-medium text-brand inline-flex items-center gap-1">
                    <FileText className="h-3 w-3 shrink-0" />
                    {selectedItem.source_ref}
                  </span>
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold text-[#344054]">业务摘要</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-[#475467]">
                  {selectedItem.summary || "暂无摘要描述"}
                </p>
                {selectedItem.tags.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {selectedItem.tags.map((tag) => (
                      <Badge key={tag} tone="neutral">{tag}</Badge>
                    ))}
                  </div>
                )}
              </div>

              {/* Follow-up notes */}
              <div className="border-t border-[#eef0f4] pt-4">
                <h3 className="text-xs font-semibold text-[#344054]">跟进记录 ({selectedItem.notes.length})</h3>
                <form
                  className="mt-2 flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!noteText.trim()) return;
                    noteMut.mutate({ id: selectedItem.id, content: noteText.trim() });
                  }}
                >
                  <input
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    placeholder="添加推进进展或复核结论…"
                    className="flex-1 rounded-lg border border-[#d0d5dd] px-3 py-1.5 text-xs"
                  />
                  <Button type="submit" size="sm" disabled={noteMut.isPending || !noteText.trim()}>
                    <MessageSquarePlus className="h-3.5 w-3.5" />
                    记录
                  </Button>
                </form>
                <div className="mt-3 space-y-2.5 max-h-48 overflow-y-auto pr-1">
                  {selectedItem.notes.map((n) => (
                    <div key={n.id} className="rounded-lg bg-[#f8fafc] border border-[#eef0f4] px-3 py-2 text-xs">
                      <div className="flex items-center justify-between text-[11px] text-[#667085]">
                        <span className="font-medium text-[#344054]">{n.author}</span>
                        <span className="tabular-nums">{formatShortTime(n.created_at)}</span>
                      </div>
                      <p className="mt-1 text-[#475467] leading-relaxed">{n.content}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </aside>
      </div>

      {/* Create Item Radix Dialog */}
      <Modal
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="新建业务单据"
        description="单据将持久化写入本地 SQLite，并自动纳入 AI 协同检索与正式导出报告。"
      >
        <form onSubmit={handleCreate} className="space-y-3.5 text-sm">
          <ErrorBanner message={formError} />
          <label className="block">
            <span className="text-xs font-medium text-[#344054]">事项标题 *</span>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="例如：华东仓储月度盘点差异核对"
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">业务分类</span>
              <input
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">负责人</span>
              <input
                value={ownerName}
                onChange={(e) => setOwnerName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">优先级</span>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as ItemPriority)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-2.5 py-2 text-sm bg-white"
              >
                <option value="high">高优先</option>
                <option value="medium">中优先</option>
                <option value="low">低优先</option>
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">指标名称</span>
              <input
                value={metricLabel}
                onChange={(e) => setMetricLabel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-[#344054]">指标数值</span>
              <input
                type="number"
                step="0.01"
                value={metricValue}
                onChange={(e) => setMetricValue(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
              />
            </label>
          </div>
          <label className="block">
            <span className="text-xs font-medium text-[#344054]">证据来源</span>
            <input
              value={sourceRef}
              onChange={(e) => setSourceRef(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="text-xs font-medium text-[#344054]">业务摘要</span>
            <textarea
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="补充客户痛点、规则要求或验收标准…"
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="text-xs font-medium text-[#344054]">标签（逗号分隔）</span>
            <input
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#d0d5dd] px-3 py-2 text-sm"
            />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
              取消
            </Button>
            <Button type="submit" disabled={createMut.isPending}>
              {createMut.isPending ? "正在保存…" : "确认创建"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
