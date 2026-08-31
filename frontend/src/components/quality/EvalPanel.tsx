import { useState } from "react";
import { useEvalRun, useEvalRuns, useStartEval } from "../../api/hooks";
import type { EvalResult } from "../../api/types";
import { formatDateTime, formatDuration } from "../../lib/format";
import Spinner from "../common/Spinner";

function pct(v: number | null): string {
  return v === null ? "–" : `${v.toFixed(1)}%`;
}

const SCORE_STYLE: Record<number, string> = {
  2: "bg-emerald-100 text-emerald-700",
  1: "bg-amber-100 text-amber-700",
  0: "bg-rose-100 text-rose-700",
};

function ResultRow({ r }: { r: EvalResult }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <button onClick={() => setOpen((v) => !v)} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50">
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${SCORE_STYLE[r.factual_score] ?? ""}`}>{r.error ? "ERR" : `${r.factual_score}/2`}</span>
        <span className="flex-1 truncate text-sm text-slate-800">{r.question}</span>
        <span className={`text-xs ${r.retrieval_hit ? "text-emerald-600" : "text-rose-600"}`}>검색 {r.retrieval_hit ? "hit" : "miss"}</span>
        <span className={`text-xs ${r.citation_correct ? "text-emerald-600" : "text-slate-400"}`}>인용 {r.citation_correct ? "✓" : "✗"}</span>
        <span className="text-xs text-slate-400">{formatDuration(r.duration_ms)}</span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-slate-100 bg-slate-50 px-3 py-2 text-xs">
          {r.error && <p className="text-rose-600">{r.error}</p>}
          <div className="grid grid-cols-2 gap-2">
            <div>
              <div className="text-slate-400">기준 답변 (전문가)</div>
              <p className="whitespace-pre-wrap rounded bg-white p-2 text-slate-700">{r.reference_answer}</p>
            </div>
            <div>
              <div className="text-slate-400">봇 답변 (이번 평가)</div>
              <p className="max-h-60 overflow-auto whitespace-pre-wrap rounded bg-white p-2 text-slate-700">{r.bot_answer}</p>
            </div>
          </div>
          {r.missing_points.length > 0 && <p><span className="text-slate-400">누락:</span> {r.missing_points.join(" · ")}</p>}
          {r.hallucinations.length > 0 && <p className="text-rose-700"><span className="text-slate-400">근거 없는 주장:</span> {r.hallucinations.join(" · ")}</p>}
          <p><span className="text-slate-400">기대 근거:</span> {r.expected_sources || "(미지정)"} <span className="ml-2 text-slate-400">검색됨:</span> {r.retrieved_sources.join(", ") || "(없음)"}</p>
          {r.judge_rationale && <p className="text-slate-500">심사 근거: {r.judge_rationale}</p>}
        </div>
      )}
    </div>
  );
}

/** Regression evaluation over the approved golden dataset: re-ask every
 *  verified question with the answer cache bypassed, judge against the expert
 *  answer, and check whether the expected documents were retrieved. */
export default function EvalPanel() {
  const { data: runs, isLoading } = useEvalRuns();
  const start = useStartEval();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const runId = selectedId ?? runs?.[0]?.id ?? null;
  const { data: detail } = useEvalRun(runId);

  return (
    <div className="flex h-full">
      <div className="w-80 shrink-0 space-y-3 overflow-auto border-r border-slate-200 bg-white p-3">
        <button
          onClick={() => start.mutate()}
          disabled={start.isPending}
          className="w-full rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:bg-slate-300"
        >
          {start.isPending ? "평가 실행 중… (항목당 수십 초)" : "지금 회귀 평가 실행"}
        </button>
        {start.isError && <p className="text-xs text-rose-600">{(start.error as Error).message}</p>}
        <p className="text-xs text-slate-400">
          승인/적용된 golden 항목 전체를 다시 질문하고 전문가 답변과 대조합니다. 매주 자동 실행은
          <code className="mx-1 rounded bg-slate-100 px-1">python -m backend.scripts.run_weekly_eval</code>을 스케줄러에 등록하세요.
        </p>
        {isLoading && <div className="flex justify-center py-6"><Spinner /></div>}
        {runs?.length === 0 && <p className="py-4 text-center text-xs text-slate-400">아직 실행된 평가가 없습니다.</p>}
        {runs?.map((r) => (
          <button
            key={r.id}
            onClick={() => setSelectedId(r.id)}
            className={`block w-full rounded-lg border p-3 text-left ${runId === r.id ? "border-blue-400 bg-blue-50" : "border-slate-200 hover:bg-slate-50"}`}
          >
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium text-slate-800">{r.week}</span>
              <span className={`text-xs ${r.status === "completed" ? "text-emerald-600" : r.status === "failed" ? "text-rose-600" : "text-amber-600"}`}>{r.status}</span>
            </div>
            <div className="mt-1 text-xs text-slate-500">정확도 {pct(r.accuracy_pct)} · 검색 hit {pct(r.retrieval_hit_rate_pct)} · n={r.n_entries}</div>
            <div className="text-xs text-slate-400">{formatDateTime(r.started_at)} · 심사: {r.judge_model}</div>
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-auto p-6">
        {!detail ? (
          <p className="text-sm text-slate-400">좌측에서 평가 실행을 선택하세요.</p>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-4 gap-3">
              {[
                ["정확도 (사실 일치)", pct(detail.accuracy_pct)],
                ["검색 hit rate", pct(detail.retrieval_hit_rate_pct)],
                ["인용 정확", pct(detail.citation_rate_pct)],
                ["평가 항목", String(detail.n_entries)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl border border-slate-200 bg-white p-3">
                  <div className="text-xs text-slate-500">{label}</div>
                  <div className="mt-1 text-xl font-semibold text-slate-900">{value}</div>
                </div>
              ))}
            </div>
            {detail.notes && <p className="text-xs text-rose-600">{detail.notes}</p>}
            <div className="space-y-2">
              {detail.results.map((r) => <ResultRow key={r.id} r={r} />)}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
