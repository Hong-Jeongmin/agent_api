import { useKnowledgeGaps } from "../../api/hooks";
import { formatDateTime } from "../../lib/format";
import Spinner from "../common/Spinner";

const REASON_LABEL: Record<string, string> = {
  clarify: "되물음(LOT/대상 불명확)", no_hits: "검색 결과 없음", low_similarity: "검색 유사도 낮음",
  "thumbs_down:no_source": "👎 출처 없음", "thumbs_down:irrelevant": "👎 무관", "thumbs_down:incorrect": "👎 사실 오류",
};

/** Coverage gaps: questions the wiki probably doesn't answer. */
export function GapsPanel() {
  const { data, isLoading } = useKnowledgeGaps(30);
  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!data) return null;
  return (
    <div className="space-y-4 p-6">
      <div className="flex flex-wrap gap-3 text-sm">
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-2">최근 {data.window_days}일 지식 질문 <b>{data.domain_qa_turns}</b>건 중 공백 후보 <b className="text-rose-700">{data.count}</b>건</div>
        {Object.entries(data.summary).map(([k, n]) => (
          <div key={k} className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-slate-600">{REASON_LABEL[k] ?? k}: <b>{n}</b></div>
        ))}
      </div>
      <p className="text-xs text-slate-400">
        검색 유사도 임계치 {data.low_similarity_threshold} 미만 · 되물음 · 검색 결과 없음 · 👎(출처 없음/무관/사실 오류) 중 하나라도 해당하면 표시됩니다.
        같은 주제가 반복되면 그 주제의 문서를 추가하거나 기존 문서에 질문 표현(별칭)을 보강하세요.
      </p>
      {data.gaps.length === 0 ? (
        <p className="py-6 text-center text-sm text-slate-400">공백 후보가 없습니다.</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
            <tr><th className="py-2 pr-3">시각</th><th className="pr-3">질문</th><th className="pr-3">사유</th><th className="pr-3">top 유사도 / 문서</th><th>👎 코멘트</th></tr>
          </thead>
          <tbody>
            {data.gaps.map((g) => (
              <tr key={g.message_id} className="border-b border-slate-100 align-top">
                <td className="py-2 pr-3 whitespace-nowrap text-xs text-slate-400">{formatDateTime(g.asked_at)}</td>
                <td className="pr-3 text-slate-800">{g.question || "(질문 없음)"}</td>
                <td className="pr-3">
                  <div className="flex flex-wrap gap-1">{g.reasons.map((r) => <span key={r} className="rounded-full bg-rose-50 px-2 py-0.5 text-xs text-rose-700">{REASON_LABEL[r] ?? r}</span>)}</div>
                </td>
                <td className="pr-3 text-xs text-slate-500">{g.top_similarity ?? "–"}{g.top_source ? ` · ${g.top_source}` : ""}</td>
                <td className="text-xs text-slate-500">{g.feedback_comment}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** Document health: retrieval counts, 👎 co-occurrence, owner/revision, flags. */
