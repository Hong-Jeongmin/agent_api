import { useEffect, useMemo, useState } from "react";
import {
  useApproveDraft,
  useDeleteDraft,
  useKnowledgeOptions,
  useRejectDraft,
  useSubmitDraft,
  useUpdateDraft,
} from "../../api/hooks";
import type { Confidence, DraftInput, KnowledgeDraft, SourceStatus } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import ConfidenceChip from "./ConfidenceChip";

const FIELD = "w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-400 disabled:bg-slate-50 disabled:text-slate-500";

const TYPE_HINT: Record<string, string> = {
  concept: "재사용 가능한 개념 설명 — concepts/ 에 저장",
  reference: "스펙·정의 표 — concepts/ 에 저장",
  runbook: "절차·조치 방법 — runbooks/ 에 저장",
  case: "과거 사례 기록 — cases/ 에 저장",
};
const CONFIDENCE_HINT: Record<Confidence, string> = {
  high: "사내 공식 스펙이거나 효과 검증까지 끝난 내용",
  medium: "원인은 규명됐으나 재발방지 검증이 없음 · 1회성 관찰",
  low: "미검증 · 추정 · 외부 의견",
};

function toInput(d: KnowledgeDraft): DraftInput {
  return {
    title: d.title, category: d.category, doc_type: d.doc_type,
    source_status: d.source_status, confidence: d.confidence,
    tags: d.tags, sources: d.sources, related: d.related, body: d.body, author: d.author,
  };
}

/** ENGR가 초안을 쓰고, 관리자가 같은 화면에서 승인·반려한다. */
export default function DraftEditor({ draft, onMoved, onDeleted }: {
  draft: KnowledgeDraft;
  onMoved: (status: KnowledgeDraft["status"]) => void;
  onDeleted: () => void;
}) {
  const { data: options } = useKnowledgeOptions();
  const update = useUpdateDraft();
  const submit = useSubmitDraft();
  const approve = useApproveDraft();
  const reject = useRejectDraft();
  const remove = useDeleteDraft();

  const [form, setForm] = useState<DraftInput>(toInput(draft));
  const [reviewer, setReviewer] = useState(draft.reviewer);
  const [note, setNote] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const [showMarkdown, setShowMarkdown] = useState(false);
  // 되돌릴 수 없는 동작이라 한 번 더 묻는다 (작성한 내용이 사라진다)
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setForm(toInput(draft));
    setReviewer(draft.reviewer);
    setNote("");
    setResult(null);
    setConfirmDelete(false);
  }, [draft.id, draft.updated_at, draft.status]);

  const editable = draft.status === "draft" || draft.status === "rejected";
  const busy = update.isPending || submit.isPending || approve.isPending || reject.isPending || remove.isPending;
  const validation = draft.validation;
  const errors = validation?.issues.filter((i) => i.severity === "error") ?? [];
  const warnings = validation?.issues.filter((i) => i.severity === "warning") ?? [];

  const set = <K extends keyof DraftInput>(k: K, v: DraftInput[K]) => setForm((f) => ({ ...f, [k]: v }));

  // 종류를 고르면 저장 위치가 따라간다 — 어디에 쓰이는지 몰라도 맞는 폴더로 간다
  const setType = (t: string) => {
    const category = t === "runbook" ? "runbooks" : t === "case" ? "cases" : "concepts";
    setForm((f) => ({ ...f, doc_type: t, category }));
  };

  const relatedList = useMemo(
    () => form.related.split(/[\n,]/).map((s) => s.trim()).filter(Boolean),
    [form.related],
  );
  const addRelated = (slug: string) => {
    if (!slug || relatedList.includes(slug)) return;
    set("related", [...relatedList, slug].join("\n"));
  };

  const save = () => update.mutate({ id: draft.id, input: form });

  return (
    <div className="flex-1 space-y-4 overflow-auto p-6">
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
        <span>{draft.origin === "feedback" ? "💬 채팅 답변에서 시작" : "✍️ 직접 작성"}</span>
        <span>· {formatDateTime(draft.created_at)}</span>
        {draft.author && <span>· 작성 {draft.author}</span>}
        {draft.reviewer && <span>· 검토 {draft.reviewer}</span>}
      </div>

      {draft.status === "rejected" && draft.review_note && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <b>반려 사유</b> — {draft.review_note}
        </div>
      )}
      {draft.status === "published" && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          <b>승인 완료</b> · {draft.published_at && formatDateTime(draft.published_at)} — 위키 문서{" "}
          <code className="rounded bg-white px-1">{draft.doc_path}</code> 로 기록되어 챗봇이 검색합니다.
        </div>
      )}

      {/* ---------- 형식 검증 ---------- */}
      <div className={`rounded-xl border p-3 text-sm ${errors.length ? "border-rose-200 bg-rose-50" : warnings.length ? "border-amber-200 bg-amber-50" : "border-emerald-200 bg-emerald-50"}`}>
        <div className="flex items-center justify-between">
          <span className={errors.length ? "text-rose-800" : warnings.length ? "text-amber-800" : "text-emerald-800"}>
            {errors.length ? `형식 오류 ${errors.length}건 — 제출할 수 없습니다` : warnings.length ? `경고 ${warnings.length}건 — 제출은 가능합니다` : "위키 형식 검증 통과"}
          </span>
          {validation && (
            <button onClick={() => setShowMarkdown((v) => !v)} className="text-xs text-slate-500 underline">
              {showMarkdown ? "미리보기 닫기" : "저장될 문서 보기"}
            </button>
          )}
        </div>
        {validation && <div className="mt-1 text-xs text-slate-500">저장 위치: <code>{validation.doc_path}</code></div>}
        {(errors.length > 0 || warnings.length > 0) && (
          <ul className="mt-2 space-y-1 text-xs">
            {[...errors, ...warnings].map((i, n) => (
              <li key={n} className={i.severity === "error" ? "text-rose-700" : "text-amber-700"}>
                {i.severity === "error" ? "✕" : "!"} {i.message}
              </li>
            ))}
          </ul>
        )}
        {showMarkdown && validation && (
          <pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-white p-3 text-xs leading-relaxed text-slate-700 ring-1 ring-slate-200">{validation.markdown}</pre>
        )}
      </div>

      {/* ---------- frontmatter ---------- */}
      <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
        <label className="block text-sm">
          <span className="mb-1 block text-xs text-slate-500">제목 (문서 이름이자 파일명이 됩니다)</span>
          <input value={form.title} onChange={(e) => set("title", e.target.value)} disabled={!editable} className={FIELD} />
        </label>

        <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">종류</span>
            <select value={form.doc_type} onChange={(e) => setType(e.target.value)} disabled={!editable} className={FIELD}>
              {(options?.doc_types ?? []).map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">출처 상태</span>
            <select value={form.source_status} onChange={(e) => set("source_status", e.target.value as SourceStatus)} disabled={!editable} className={FIELD}>
              {(options?.source_status ?? []).map((v) => <option key={v} value={v}>{options?.source_status_ko[v] ?? v}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">신뢰도</span>
            <select value={form.confidence} onChange={(e) => set("confidence", e.target.value as Confidence)} disabled={!editable} className={FIELD}>
              {(options?.confidence ?? []).map((v) => <option key={v} value={v}>{options?.confidence_ko[v] ?? v}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">작성자 (ENGR)</span>
            <input value={form.author} onChange={(e) => set("author", e.target.value)} disabled={!editable} className={FIELD} />
          </label>
        </div>
        <p className="text-xs text-slate-400">
          {TYPE_HINT[form.doc_type]} · 신뢰도 {form.confidence}: {CONFIDENCE_HINT[form.confidence]}
        </p>

        <div className="grid grid-cols-2 gap-2">
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">태그 (쉼표 구분)</span>
            <input value={form.tags} onChange={(e) => set("tags", e.target.value)} disabled={!editable} placeholder="probe-card, 유지보수" className={FIELD} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">출처 (줄바꿈 구분 · 사내 문서번호나 URL)</span>
            <input value={form.sources} onChange={(e) => set("sources", e.target.value)} disabled={!editable} placeholder="사내 표준 TE-014" className={FIELD} />
          </label>
        </div>
      </div>

      {/* ---------- 관련 문서 ---------- */}
      <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-4">
        <div className="text-xs text-slate-500">
          관련 문서 (2~5개 권장) — 목록에서 고르세요. 직접 입력한 오타는 곧 깨진 링크가 됩니다.
        </div>
        <div className="flex flex-wrap gap-1">
          {relatedList.map((slug) => (
            <span key={slug} className="flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
              {slug}
              {editable && (
                <button onClick={() => set("related", relatedList.filter((s) => s !== slug).join("\n"))} className="text-slate-400 hover:text-rose-600" aria-label={`${slug} 제거`}>×</button>
              )}
            </span>
          ))}
          {relatedList.length === 0 && <span className="text-xs text-slate-400">아직 없음</span>}
        </div>
        {editable && (
          <select value="" onChange={(e) => addRelated(e.target.value)} className={FIELD}>
            <option value="">+ 관련 문서 추가…</option>
            {(options?.link_targets ?? [])
              .filter((t) => !relatedList.includes(t.slug))
              .map((t) => <option key={t.slug} value={t.slug}>{t.category} / {t.title}</option>)}
          </select>
        )}
      </div>

      {/* ---------- 본문 ---------- */}
      <label className="block text-sm">
        <span className="mb-1 block text-xs text-slate-500">본문 (마크다운 · ## 로 절을 나누면 검색 단위가 됩니다)</span>
        <textarea value={form.body} onChange={(e) => set("body", e.target.value)} rows={14} disabled={!editable}
                  placeholder={"## 판단 기준\n...\n\n## 조치\n1. ..."} className={`${FIELD} font-mono text-xs leading-relaxed`} />
      </label>

      {/* ---------- 액션 ---------- */}
      <div className="flex flex-wrap items-center justify-end gap-2 rounded-xl border border-slate-200 bg-white p-4">
        {editable && (
          confirmDelete ? (
            <div className="mr-auto flex items-center gap-2 rounded-md bg-rose-50 px-2 py-1">
              <span className="text-xs text-rose-800">이 초안을 삭제할까요? 작성한 내용은 복구되지 않습니다.</span>
              <button
                onClick={() => remove.mutate(draft.id, { onSuccess: onDeleted })}
                disabled={busy}
                className="rounded-md bg-rose-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-rose-700 disabled:bg-slate-300"
              >
                삭제
              </button>
              <button onClick={() => setConfirmDelete(false)} disabled={busy}
                      className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50">
                취소
              </button>
            </div>
          ) : (
            <button onClick={() => setConfirmDelete(true)} disabled={busy}
                    className="mr-auto rounded-md border border-slate-300 px-3 py-1.5 text-sm text-rose-600 hover:bg-rose-50 disabled:opacity-50">
              초안 삭제
            </button>
          )
        )}
        {editable && (
          <>
            <button onClick={save} disabled={busy} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50">저장</button>
            <button
              onClick={() => update.mutate({ id: draft.id, input: form }, { onSuccess: () => submit.mutate(draft.id, { onSuccess: () => onMoved("submitted") }) })}
              disabled={busy || errors.length > 0}
              title={errors.length ? "형식 오류를 먼저 해결하세요" : ""}
              className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:bg-slate-300"
            >
              저장 후 승인 요청
            </button>
          </>
        )}
        {draft.status === "submitted" && (
          <>
            <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="승인자 이름" className={`${FIELD} w-40`} />
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="반려 사유 (반려 시 필수)" className={`${FIELD} w-64`} />
            <button
              onClick={() => reject.mutate({ id: draft.id, reviewer, note }, { onSuccess: () => onMoved("rejected") })}
              disabled={busy || !note.trim()}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              반려
            </button>
            <button
              onClick={() => approve.mutate({ id: draft.id, reviewer }, {
                onSuccess: (r) => { setResult(`위키 문서 ${r.doc_path} 기록 · 인덱스 ${r.index_chunks} chunk로 재빌드`); onMoved("published"); },
              })}
              disabled={busy || errors.length > 0}
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:bg-slate-300"
            >
              승인 후 지식 반영 (위키 기록 + 재색인)
            </button>
          </>
        )}
        {draft.status === "published" && <ConfidenceChip value={draft.confidence} />}
      </div>
      {result && <p className="text-xs text-emerald-700">{result}</p>}
      {(update.isError || submit.isError || approve.isError || reject.isError || remove.isError) && (
        <p className="text-xs text-rose-600">
          {((update.error ?? submit.error ?? approve.error ?? reject.error ?? remove.error) as Error)?.message}
        </p>
      )}
    </div>
  );
}
