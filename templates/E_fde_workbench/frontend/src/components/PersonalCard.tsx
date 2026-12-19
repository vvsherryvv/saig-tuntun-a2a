import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, Plus, Trash2 } from "lucide-react";
import { Button, Modal } from "./ui";
import { refreshStudent, tuntunApi, type KBNote, type StudentProfile } from "../tuntun-api";

const fields = [
  ["nickname", "昵称", "怎么称呼你", 16],
  ["zone", "园区", "例如枫园", 12],
  ["building", "楼栋", "例如 2栋，不填门牌", 12],
  ["major", "专业", "例如计算机科学", 32],
  ["hobbies", "兴趣爱好", "例如羽毛球、摄影", 80],
  ["food", "饮食偏好", "例如少辣，不吃香菜", 80],
] as const;

export default function PersonalCard({ id, onSaved }: { id: number; onSaved?: () => void }) {
  const loadSequence = useRef(0);
  const [version, setVersion] = useState("");
  const [open, setOpen] = useState(false);
  const [profile, setProfile] = useState<StudentProfile>();
  const [notes, setNotes] = useState<KBNote[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const qc = useQueryClient();

  async function load() {
    const sequence = ++loadSequence.current;
    setOpen(true);
    setError("");
    setProfile(undefined);
    setNotes([]);
    try {
      const { student, kb_notes, version } = await tuntunApi.getPrivacy(id);
      if (sequence !== loadSequence.current) return;
      setVersion(version);
      setProfile({
        ...student,
        building: student.building.startsWith(student.zone)
          ? student.building.slice(student.zone.length)
          : student.building,
      });
      setNotes(kb_notes ?? []);
    } catch {
      if (sequence !== loadSequence.current) return;
      setError("知识库加载失败，请关闭后重试。");
    }
  }

  function addNote() {
    if (notes.length >= 20) return;
    setNotes((prev) => [...prev, { title: "", content: "", is_public: false }]);
  }

  function updateNote(index: number, patch: Partial<KBNote>) {
    setNotes((prev) => prev.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  function removeNote(index: number) {
    setNotes((prev) => prev.filter((_, i) => i !== index));
  }

  async function save() {
    if (!profile || busy) return;
    setBusy(true);
    setError("");
    try {
      await tuntunApi.updatePrivacy(id, {
        expected_version: version,
        card: Object.fromEntries(fields.map(([key]) => [key, profile[key].trim()])),
        privacy_public: profile.privacy_public,
        kb_notes: notes
          .map((n) => ({ id: n.id, title: n.title.trim(), content: n.content.trim(), is_public: n.is_public }))
          .filter((n) => n.title || n.content),
      });
      await refreshStudent(qc, id, ["privacy"]);
      setOpen(false);
      onSaved?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "保存失败，请重试。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={load}
        className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-full border border-teal-200 bg-white px-3 py-2 text-xs font-medium text-teal-800 hover:bg-teal-50"
      >
        <BookOpen size={15} />
        名片与知识库
      </button>
      <Modal
        open={open}
        onOpenChange={(value) => !busy && setOpen(value)}
        title="我的名片与本地知识库"
        description="仅自己可见的资料由本机回答。勾选公开后，AI 可检索这些内容并回答访客。请勿填写真实隐私或取件码。"
      >
        <form
          className="max-h-[70vh] space-y-4 overflow-y-auto px-1 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          {!profile && !error && <p>正在读取本地知识库…</p>}
          {profile && (
            <fieldset disabled={busy} className="space-y-4">
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold text-stone-500">基础名片（结构化公开项）</h3>
                {fields.map(([key, label, placeholder, length], i) => {
                  const visible = profile.privacy_public.includes(key);
                  return (
                    <div key={key} className="grid grid-cols-[4rem_minmax(0,1fr)_auto] items-center gap-2">
                      <label htmlFor={"card-" + key}>{label}</label>
                      <input
                        id={"card-" + key}
                        required={i < 3}
                        maxLength={length}
                        placeholder={placeholder}
                        className="min-w-0 rounded-lg border border-stone-200 px-2 py-2 outline-teal-600"
                        value={profile[key]}
                        onChange={(e) => setProfile({ ...profile, [key]: e.target.value })}
                      />
                      <label className="flex items-center gap-1 text-xs text-stone-600">
                        <input
                          type="checkbox"
                          aria-label={"公开" + label}
                          className="accent-teal-600"
                          checked={visible}
                          onChange={() =>
                            setProfile({
                              ...profile,
                              privacy_public: visible
                                ? profile.privacy_public.filter((v) => v !== key)
                                : [...profile.privacy_public, key],
                            })
                          }
                        />
                        公开
                      </label>
                    </div>
                  );
                })}
              </div>

              <div className="space-y-2.5 border-t border-stone-200 pt-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold text-stone-500">自定义本地知识条目（RAG 检索源）</h3>
                  <button
                    type="button"
                    onClick={addNote}
                    disabled={notes.length >= 20}
                    className="inline-flex items-center gap-1 rounded-full border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800 hover:bg-teal-100 disabled:opacity-40"
                  >
                    <Plus size={13} />
                    新增知识条目
                  </button>
                </div>
                {notes.length === 0 && (
                  <p className="rounded-lg border border-dashed border-stone-200 p-3 text-xs text-stone-500">
                    还没有自定义知识条目。可以补充交接习惯、常去食堂/自习点、借物说明等，AI 会按需检索并结合性格回答。
                  </p>
                )}
                {notes.map((note, idx) => (
                  <div key={idx} className="space-y-2 rounded-xl border border-stone-200 bg-stone-50/70 p-2.5">
                    <div className="flex items-center gap-2">
                      <input
                        aria-label={`知识标题${idx + 1}`}
                        maxLength={40}
                        placeholder="标题，例如：交接习惯、常去食堂"
                        className="min-w-0 flex-1 rounded-lg border border-stone-200 bg-white px-2 py-1.5 text-xs font-medium outline-teal-600"
                        value={note.title}
                        onChange={(e) => updateNote(idx, { title: e.target.value })}
                      />
                      <label className="flex shrink-0 items-center gap-1 text-xs text-stone-600">
                        <input
                          type="checkbox"
                          aria-label={`公开知识${idx + 1}`}
                          className="accent-teal-600"
                          checked={note.is_public}
                          onChange={(e) => updateNote(idx, { is_public: e.target.checked })}
                        />
                        公开
                      </label>
                      <button
                        type="button"
                        aria-label={`删除知识${idx + 1}`}
                        onClick={() => removeNote(idx)}
                        className="rounded-md p-1 text-stone-400 hover:bg-red-50 hover:text-red-600"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                    <textarea
                      aria-label={`知识内容${idx + 1}`}
                      rows={2}
                      maxLength={300}
                      placeholder="填写供豚豚检索回答的校园/个人公开说明（不填门牌、电话或取件码）"
                      className="w-full rounded-lg border border-stone-200 bg-white px-2 py-1.5 text-xs outline-teal-600"
                      value={note.content}
                      onChange={(e) => updateNote(idx, { content: e.target.value })}
                    />
                  </div>
                ))}
              </div>

              <p className="rounded-xl bg-teal-50 p-3 text-xs leading-5 text-teal-900">
                昵称、园区和楼栋必填。保存后可以直接问「我的专业是什么？」「平时怎么交接东西？」或任何你刚写的知识条目。
              </p>
            </fieldset>
          )}
          {error && (
            <p role="alert" className="text-red-700">
              {error}{" "}
              <button type="button" onClick={load} className="underline">
                放弃草稿并重新加载
              </button>
            </p>
          )}
          {profile && (
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? "正在保存…" : "保存名片与知识库"}
            </Button>
          )}
        </form>
      </Modal>
    </>
  );
}
