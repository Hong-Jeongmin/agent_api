import { useWeeklyMetrics } from "../../api/hooks";
import Spinner from "../common/Spinner";

const REASON_LABEL: Record<string, string> = {
  incorrect: "사실 오류", no_source: "출처 없음", incomplete: "불완전", irrelevant: "무관", slow: "느림", other: "기타", unspecified: "미기재",
};

function pct(v: number | null): string {
  return v === null ? "–" : `${v.toFixed(1)}%`;
}

function delta(cur: number | null, prev: number | null): string {
  if (cur === null || prev === null) return "";
  const d = cur - prev;
  if (Math.abs(d) < 0.05) return "→";
  return d > 0 ? `▲ ${d.toFixed(1)}` : `▼ ${Math.abs(d).toFixed(1)}`;
}

/** Weekly satisfaction / coverage trend. Each satisfaction figure shows its n
 *  because thumbs are sparse — a 100% built on 2 ratings is not a trend. */
export default function WeeklyQualityTable() {
  const { data, isLoading } = useWeeklyMetrics(8);
  if (isLoading) return <div className="flex justify-center py-6"><Spinner /></div>;
  if (!data || data.weeks.length === 0) {
    return <p className="py-6 text-center text-sm text-slate-400">아직 평가된 답변이 없습니다.</p>;
  }
  const latest = data.weeks[data.weeks.length - 1];
  const reasons = Object.entries(latest.down_reasons).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
            <tr>
              <th className="py-2 pr-3">주 (시작일)</th>
              <th className="pr-3">답변</th>
              <th className="pr-3">평가</th>
              <th className="pr-3">👍</th>
              <th className="pr-3">👎</th>
              <th className="pr-3">만족도</th>
              <th className="pr-3">전주 대비</th>
              <th className="pr-3">4주 이동</th>
              <th className="pr-3">응답률</th>
              <th className="pr-3">정확도 (회귀평가)</th>
              <th className="pr-3">검색 hit</th>
            </tr>
          </thead>
          <tbody>
            {data.weeks.map((w, i) => {
              const prev = i > 0 ? data.weeks[i - 1] : null;
              return (
                <tr key={w.week} className="border-b border-slate-100">
                  <td className="py-2 pr-3 font-medium text-slate-700">{w.week} <span className="text-xs text-slate-400">({w.week_start})</span></td>
                  <td className="pr-3 text-slate-600">{w.answers}</td>
                  <td className="pr-3 text-slate-600">{w.rated}</td>
                  <td className="pr-3 text-emerald-700">{w.up}</td>
                  <td className="pr-3 text-rose-700">{w.down}</td>
                  <td className="pr-3 font-semibold text-slate-800">{pct(w.satisfaction_pct)} <span className="text-xs font-normal text-slate-400">n={w.up + w.down}</span></td>
                  <td className={`pr-3 text-xs ${delta(w.satisfaction_pct, prev?.satisfaction_pct ?? null).startsWith("▼") ? "text-rose-600" : "text-emerald-600"}`}>
                    {delta(w.satisfaction_pct, prev?.satisfaction_pct ?? null)}
                  </td>
                  <td className="pr-3 text-slate-600">{pct(w.rolling_4w_satisfaction_pct)}</td>
                  <td className="pr-3 text-slate-600">{pct(w.coverage_pct)}</td>
                  <td className="pr-3 font-semibold text-slate-800">
                    {w.eval ? <>{pct(w.eval.accuracy_pct)} <span className="text-xs font-normal text-slate-400">n={w.eval.n_entries}</span></> : <span className="text-slate-300">–</span>}
                  </td>
                  <td className="pr-3 text-slate-600">{w.eval ? pct(w.eval.retrieval_hit_rate_pct) : <span className="text-slate-300">–</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-4 text-xs text-slate-500">
        <span>
          이번 주 👎 사유: {reasons.length === 0 ? "없음" : reasons.map(([k, n]) => `${REASON_LABEL[k] ?? k} ${n}`).join(" · ")}
        </span>
        <span>
          Golden dataset: 검수 대기 {data.golden_dataset.draft} · 승인 {data.golden_dataset.approved} · 적용 {data.golden_dataset.applied}
        </span>
      </div>
    </div>
  );
}
