import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApplyGolden, useApproveGolden, useCreateDraftFromMessage, useGoldenEntries, useUpdateGolden } from "../api/hooks";
import type { GoldenEntry, GoldenRootCause, GoldenStatus } from "../api/types";
import PageShell from "../components/layout/PageShell";
import Spinner from "../components/common/Spinner";
import EvalPanel from "../components/quality/EvalPanel";
import { formatDateTime } from "../lib/format";

type TabKey = GoldenStatus | "eval";
const NON_GOLDEN_TABS: TabKey[] = ["eval"];

// 지식 공백·문서 현황은 Knowledge 화면으로 옮겼다. 문서 현황은 Knowledge의
// 지식 테이블과 같은 API(GET /knowledge/docs)를 보여주고 있었고, 지식 공백은
// "무슨 문서를 써야 하는가"라는 신호라 초안 작성 화면 옆에 있는 편이 맞다.
const STATUS_TABS: { key: TabKey; label: string }[] = [
  { key: "draft", label: "검수 대기" },
  { key: "approved", label: "승인됨" },
  { key: "applied", label: "적용 완료" },
  { key: "eval", label: "회귀 평가" },
];

const ROOT_CAUSES: { key: GoldenRootCause; label: string; hint: string }[] = [
  { key: "missing_knowledge", label: "지식 자체가 없음", hint: "위키에 답이 없었다 → 교정 답변이 새 문서로 추가됨" },
  { key: "retrieval_miss", label: "검색이 못 찾음", hint: "답은 있는데 검색되지 않았다 → 질문 표현이 함께 색인됨" },
  { key: "generation_error", label: "생성 오류", hint: "검색은 맞았는데 답을 틀리게 썼다 → 유사 질문에 검증 답변 직접 서빙" },
  { key: "ambiguous_question", label: "질문이 모호", hint: "되묻기가 필요했던 케이스" },
];

const REASON_LABEL: Record<string, string> = {
  incorrect: "사실 오류", no_source: "출처 없음/틀림", incomplete: "불완전", irrelevant: "무관", slow: "느림", other: "기타",
};

const FIELD = "w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-400";

function EntryEditor({ entry, onStatusChange }: { entry: GoldenEntry; onStatusChange: (status: GoldenStatus, id: string) => void }) {
  const update = useUpdateGolden();
  const approve = useApproveGolden();
  const apply = useApplyGolden();
  // 같은 👎 항목을 Q&A 교정으로 끝낼 수도, 제대로 된 위키 문서로 승격할 수도 있다.
  // 승격하면 Knowledge 화면의 같은 편집기·같은 승인 경로를 탄다.
  const promote = useCreateDraftFromMessage();
  const navigate = useNavigate();
  // Reviewers edit the bot's answer rather than writing from scratch — cheaper,
  // and the diff itself is error-type data.
  const [corrected, setCorrected] = useState(entry.corrected_answer || entry.bad_answer);
  const [rootCause, setRootCause] = useState<GoldenRootCause>(entry.root_cause);
  const [reviewer, setReviewer] = useState(entry.reviewer);
  const [expected, setExpected] = useState(entry.expected_sources);
  const [tags, setTags] = useState(entry.tags);
  const [applyResult, setApplyResult] = useState<string | null>(null);

  useEffect(() => {
    setCorrected(entry.corrected_answer || entry.bad_answer);
    setRootCause(entry.root_cause);
    setReviewer(entry.reviewer);
    setExpected(entry.expected_sources);
    setTags(entry.tags);
    setApplyResult(null);
  }, [entry.id, entry.corrected_answer, entry.bad_answer, entry.root_cause, entry.reviewer, entry.expected_sources, entry.tags]);

  const save = () => update.mutate({ id: entry.id, corrected_answer: corrected, root_cause: rootCause, reviewer, expected_sources: expected, tags });
  const busy = update.isPending || approve.isPending || apply.isPending;
  const editable = entry.status === "draft";

  return (
    <div className="flex-1 space-y-4 overflow-auto p-6">
      <div>
        <div className="text-xs text-slate-400">질문 · {formatDateTime(entry.created_at)}{entry.feedback_reason && ` · 👎 사유: ${REASON_LABEL[entry.feedback_reason] ?? entry.feedback_reason}`}</div>
        <p className="mt-1 rounded-lg bg-slate-50 p-3 text-sm text-slate-800">{entry.user_question || "(질문 없음)"}</p>
      </div>

      <div>
        <div className="text-xs text-slate-400">봇이 검색해 참고한 문서 ({entry.retrieved_sources.length})</div>
        {entry.retrieved_sources.length === 0 ? (
          <p className="mt-1 text-xs text-slate-400">이 답변은 지식 검색을 거치지 않았습니다 (분석 결과 답변 등).</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {entry.retrieved_sources.map((s, i) => (
              <li key={i} className="rounded-lg border border-slate-200 bg-white p-2 text-xs">
                <div className="font-medium text-slate-700">{s.source}</div>
                <div className="mt-0.5 text-slate-500">{s.excerpt}</div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <div className="text-xs text-slate-400">봇의 답변 (Bad answer)</div>
        <p className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-rose-50 p-3 text-sm text-slate-700 ring-1 ring-rose-100">{entry.bad_answer}</p>
      </div>

      <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
        <label className="block text-sm">
          <span className="mb-1 block text-xs text-slate-500">원인 유형 (되돌리는 경로가 달라집니다)</span>
          <select value={rootCause} onChange={(e) => setRootCause(e.target.value as GoldenRootCause)} disabled={!editable} className={FIELD}>
            <option value="">선택하세요</option>
            {ROOT_CAUSES.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
          </select>
          {rootCause && <span className="mt-1 block text-xs text-slate-400">{ROOT_CAUSES.find((r) => r.key === rootCause)?.hint}</span>}
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-xs text-slate-500">교정 답변 (봇 답변을 편집하세요)</span>
          <textarea value={corrected} onChange={(e) => setCorrected(e.target.value)} rows={8} disabled={!editable} className={`${FIELD} font-normal`} />
        </label>
        <div className="grid grid-cols-3 gap-2">
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">검수자</span>
            <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} disabled={!editable} className={FIELD} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">근거 문서 (쉼표 구분 wiki 경로)</span>
            <input value={expected} onChange={(e) => setExpected(e.target.value)} disabled={!editable} placeholder="issue_reports/8D_bin7_probe_card_wear_1.md" className={FIELD} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-xs text-slate-500">태그</span>
            <input value={tags} onChange={(e) => setTags(e.target.value)} disabled={!editable} className={FIELD} />
          </label>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <button
            onClick={() => promote.mutate(
              {
                messageId: entry.source_message_id,
                input: {
                  title: entry.user_question.slice(0, 60), category: "concepts", doc_type: "concept",
                  source_status: "compiled-research", confidence: "medium",
                  tags: entry.tags, sources: "", related: "",
                  body: corrected || entry.bad_answer, author: reviewer,
                },
              },
              { onSuccess: () => navigate("/knowledge") },
            )}
            disabled={busy || promote.isPending || !entry.source_message_id}
            title="이 답변을 바탕으로 위키 문서 초안을 만들어 Knowledge 화면에서 승인받습니다"
            className="mr-auto rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            📚 지식 문서로 작성
          </button>
          {entry.status === "draft" && (
            <>
              <button onClick={save} disabled={busy} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50">저장</button>
              <button
                onClick={() => update.mutate(
                  { id: entry.id, corrected_answer: corrected, root_cause: rootCause, reviewer, expected_sources: expected, tags },
                  { onSuccess: () => approve.mutate(entry.id, { onSuccess: () => onStatusChange("approved", entry.id) }) },
                )}
                disabled={busy || !corrected.trim() || corrected === entry.bad_answer}
                title={corrected === entry.bad_answer ? "답변을 교정한 뒤 승인할 수 있습니다" : ""}
                className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:bg-slate-300"
              >
                저장 후 승인
              </button>
            </>
          )}
          {entry.status === "approved" && (
            <button
              onClick={() => apply.mutate(entry.id, {
                onSuccess: (r) => {
                  setApplyResult(`위키 문서 ${r.doc_path} 생성 · RAG 인덱스 ${r.index_chunks} chunk로 재빌드`);
                  onStatusChange("applied", entry.id);
                },
              })}
              disabled={busy}
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:bg-slate-300"
            >
              지식 DB에 적용 (위키 문서화 + RAG 재빌드)
            </button>
          )}
          {entry.status === "applied" && (
            <span className="text-xs text-emerald-700">적용 완료 · {entry.applied_at && formatDateTime(entry.applied_at)} — 유사 질문에 이 답변이 검증 답변으로 서빙됩니다</span>
          )}
        </div>
        {applyResult && <p className="text-xs text-emerald-700">{applyResult}</p>}
        {(update.isError || approve.isError || apply.isError) && (
          <p className="text-xs text-rose-600">{((update.error ?? approve.error ?? apply.error) as Error)?.message}</p>
        )}
      </div>
    </div>
  );
}

export default function QualityPage() {
  const [status, setStatus] = useState<TabKey>("draft");
  const goldenStatus: GoldenStatus | undefined = NON_GOLDEN_TABS.includes(status) ? undefined : (status as GoldenStatus);
  const { data: entries, isLoading } = useGoldenEntries(goldenStatus);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = entries?.find((e) => e.id === selectedId) ?? entries?.[0] ?? null;

  return (
    <PageShell
      title="Feedback"
      subtitle="👎 검수 큐 → 전문가 교정 → 지식 DB 반영 → 회귀 평가"
      actions={
        <div className="flex gap-1">
          {STATUS_TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => { setStatus(t.key); setSelectedId(null); }}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${status === t.key ? "bg-blue-600 text-white" : "border border-slate-300 text-slate-600"}`}
            >
              {t.label}
            </button>
          ))}
        </div>
      }
    >
      {status === "eval" ? <EvalPanel /> : (
      <div className="flex h-full">
        <div className="w-80 shrink-0 overflow-auto border-r border-slate-200 bg-white p-3">
          {isLoading && <div className="flex justify-center py-6"><Spinner /></div>}
          {entries?.length === 0 && <p className="py-6 text-center text-xs text-slate-400">항목이 없습니다.</p>}
          <div className="space-y-2">
            {entries?.map((e) => (
              <button
                key={e.id}
                onClick={() => setSelectedId(e.id)}
                className={`block w-full rounded-lg border p-3 text-left ${selected?.id === e.id ? "border-blue-400 bg-blue-50" : "border-slate-200 hover:bg-slate-50"}`}
              >
                <div className="truncate text-sm font-medium text-slate-800">{e.user_question || "(질문 없음)"}</div>
                <div className="mt-1 text-xs text-slate-400">
                  {formatDateTime(e.created_at)}
                  {e.feedback_reason && ` · ${REASON_LABEL[e.feedback_reason] ?? e.feedback_reason}`}
                  {e.root_cause && ` · ${ROOT_CAUSES.find((r) => r.key === e.root_cause)?.label}`}
                </div>
              </button>
            ))}
          </div>
        </div>
        {selected ? (
          // follow the entry into its new tab so the reviewer keeps seeing what they just acted on
          <EntryEditor entry={selected} onStatusChange={(s, id) => { setStatus(s); setSelectedId(id); }} />
        ) : (
          <div className="flex flex-1 items-center justify-center text-sm text-slate-400">좌측에서 항목을 선택하세요.</div>
        )}
      </div>
      )}
    </PageShell>
  );
}
