import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, FileText, Send, Sparkles, Trash2, UploadCloud } from "lucide-react";
import { api, formatShortTime } from "../api";
import { Badge, Button, ErrorBanner, Spinner } from "../components/ui";

const QUICK_QUESTIONS = [
  "供应商对账单价偏差超过 2% 应该如何处置？",
  "哪些业务单据属于高优先级待办？",
  "门店试点降低食材损耗的具体成效是什么？",
];

export default function AssistantPage() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState<string | null>(null);

  const docs = useQuery({ queryKey: ["documents"], queryFn: api.listDocuments });
  const history = useQuery({ queryKey: ["assistant-history"], queryFn: api.assistantHistory });

  const uploadMut = useMutation({
    mutationFn: api.uploadDocuments,
    onSuccess: () => {
      setError(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "上传失败"),
  });

  const sampleMut = useMutation({
    mutationFn: api.loadSampleDocuments,
    onSuccess: () => {
      setError(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "加载示例失败"),
  });

  const deleteDocMut = useMutation({
    mutationFn: api.deleteDocument,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const askMut = useMutation({
    mutationFn: api.askAssistant,
    onSuccess: () => {
      setQuestion("");
      setError(null);
      qc.invalidateQueries({ queryKey: ["assistant-history"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "提问失败"),
  });

  function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!question.trim() || askMut.isPending) return;
    askMut.mutate(question.trim());
  }

  return (
    <div className="space-y-5">
      <div>
        <p className="text-xs font-medium uppercase tracking-[0.14em] text-[#667085]">KNOWLEDGE & AI COPILOT</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#20242b]">AI 协同与知识库溯源</h1>
        <p className="mt-1 text-sm text-[#667085]">
          联合检索企业文档（PDF/Word/Excel/CSV）与业务台账，所有回答均附带原文或单据证据来源。
        </p>
      </div>

      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 xl:grid-cols-[360px_1fr] gap-5 items-start">
        {/* Left: Document Knowledge Repository */}
        <section className="panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#20242b]">企业资料库</h2>
              <p className="text-xs text-[#667085]">支持 PDF / DOCX / XLSX / CSV / TXT</p>
            </div>
            <Badge tone="neutral">{docs.data?.length ?? 0} 份</Badge>
          </div>

          <input
            ref={fileRef}
            type="file"
            multiple
            accept=".pdf,.docx,.xlsx,.xlsm,.xls,.csv,.txt,.md"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) {
                uploadMut.mutate(e.target.files);
                e.target.value = "";
              }
            }}
          />

          <div className="flex flex-col gap-2">
            <Button
              variant="primary"
              onClick={() => fileRef.current?.click()}
              disabled={uploadMut.isPending}
              className="w-full"
            >
              <UploadCloud className="h-4 w-4" />
              {uploadMut.isPending ? "正在解析入库…" : "上传企业文档"}
            </Button>
            <Button
              variant="secondary"
              onClick={() => sampleMut.mutate()}
              disabled={sampleMut.isPending}
              className="w-full"
            >
              <Sparkles className="h-4 w-4 text-brand" />
              {sampleMut.isPending ? "正在写入…" : "一键导入企业制度与复盘示例"}
            </Button>
          </div>

          <div className="border-t border-[#eef0f4] pt-3 space-y-2 max-h-[420px] overflow-y-auto">
            {docs.isLoading ? (
              <Spinner label="读取文档库…" />
            ) : !docs.data?.length ? (
              <p className="py-6 text-center text-xs text-[#667085]">
                尚未导入文档。当前 AI 仍可直接检索在库业务单据；点击上方按钮即可导入制度与报表。
              </p>
            ) : (
              docs.data.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-[#eef0f4] bg-[#f8fafc] p-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-[#20242b]">
                      <FileText className="h-3.5 w-3.5 text-brand shrink-0" />
                      <span className="truncate">{doc.filename}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#667085]">
                      {doc.chunk_count} 个片段 · {(doc.size_bytes / 1024).toFixed(1)} KB · {formatShortTime(doc.created_at)}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label={`删除 ${doc.filename}`}
                    onClick={() => deleteDocMut.mutate(doc.id)}
                    className="rounded p-1 text-[#98a2b3] hover:bg-white hover:text-[#b42318] cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </section>

        {/* Right: Cited AI Q&A Workspace */}
        <section className="panel p-5 space-y-4">
          <form onSubmit={handleAsk} className="space-y-3">
            <div className="flex gap-2">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="输入业务问题，例如：对账差异超过 2% 如何处置？哪些项目高优先？"
                className="flex-1 rounded-lg border border-[#d0d5dd] bg-white px-3.5 py-2.5 text-sm text-[#20242b]"
              />
              <Button type="submit" disabled={askMut.isPending || !question.trim()}>
                <Send className="h-4 w-4" />
                {askMut.isPending ? "检索中…" : "提问"}
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => askMut.mutate(q)}
                  className="rounded-full border border-[#e5e7eb] bg-[#f8fafc] px-3 py-1 text-xs text-[#475467] hover:border-brand-line hover:bg-brand-soft hover:text-brand cursor-pointer transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </form>

          <div className="border-t border-[#eef0f4] pt-4 space-y-4">
            {history.isLoading ? (
              <Spinner label="加载历史问答…" />
            ) : !history.data?.length ? (
              <div className="rounded-xl border border-dashed border-[#d0d5dd] bg-[#f8fafc] p-8 text-center">
                <Bot className="mx-auto h-7 w-7 text-brand" />
                <p className="mt-2 text-sm font-medium text-[#20242b]">开始第一次企业溯源问答</p>
                <p className="mt-1 text-xs text-[#667085]">
                  离线模式下基于本机确定性索引输出证据摘要；配置在线模型后自动启用多文档深度综合。
                </p>
              </div>
            ) : (
              history.data.map((run) => (
                <article key={run.id} className="rounded-xl border border-[#e5e7eb] bg-white p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-[#20242b]">{run.question}</h3>
                    <div className="flex items-center gap-2">
                      <Badge tone={run.mode === "online" ? "ok" : "brand"}>
                        {run.mode === "online" ? `在线 · ${run.model}` : "离线确定性检索"}
                      </Badge>
                      <span className="text-[11px] tabular-nums text-[#98a2b3]">{formatShortTime(run.created_at)}</span>
                    </div>
                  </div>
                  <div className="whitespace-pre-wrap text-sm leading-relaxed text-[#344054]">{run.answer}</div>
                  {run.citations.length > 0 && (
                    <div className="border-t border-[#eef0f4] pt-3 space-y-2">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                        证据溯源 ({run.citations.length})
                      </p>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {run.citations.map((c, idx) => (
                          <div
                            key={`${run.id}-${idx}`}
                            className="rounded-lg border-l-2 border-brand bg-[#f8fafc] px-3 py-2 text-xs"
                          >
                            <div className="font-medium text-[#20242b]">{c.source}</div>
                            <p className="mt-1 text-[#667085] leading-relaxed">{c.excerpt}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
