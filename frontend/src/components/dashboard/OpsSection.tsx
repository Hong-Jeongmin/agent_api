import { useAlerts, useOpsMetrics } from "../../api/hooks";
import type { OpsBucket } from "../../api/types";
import { formatDuration, formatNumber } from "../../lib/format";
import Spinner from "../common/Spinner";

function pct(v: number | null): string {
  return v === null ? "–" : `${v.toFixed(1)}%`;
}

function ms(v: number | null): string {
  return v === null ? "–" : formatDuration(v);
}

function Row({ label, b }: { label: string; b: OpsBucket }) {
  return (
    <tr className="border-b border-slate-100">
      <td className="py-2 pr-3 font-medium text-slate-700">{label}</td>
      <td className="pr-3 text-slate-600">{b.turns}</td>
      <td className={`pr-3 ${b.errors ? "text-rose-600" : "text-slate-600"}`}>{b.errors}</td>
      <td className={`pr-3 ${b.fallbacks ? "text-amber-600" : "text-slate-600"}`}>{b.fallbacks}</td>
      <td className="pr-3 text-slate-600">{ms(b.p50_latency_ms)}</td>
      <td className="pr-3 text-slate-600">{ms(b.p95_latency_ms)}</td>
      <td className="pr-3 text-slate-600">{b.llm_calls}</td>
      <td className="pr-3 text-slate-600">{formatNumber(b.input_tokens + b.output_tokens)}</td>
      <td className="pr-3 text-slate-600">{pct(b.cache_hit_pct)}</td>
      <td className="pr-3 font-semibold text-slate-800">${b.est_cost_usd.toFixed(3)}</td>
    </tr>
  );
}

/** Alerts banner + 7-day operational table (per day / per intent). Cost is a
 *  list-price estimate from the recorded input/output token split. */
export default function OpsSection() {
  const { data: alerts } = useAlerts();
  const { data, isLoading } = useOpsMetrics(7);

  return (
    <div className="space-y-4">
      {alerts && alerts.count > 0 && (
        <div className="space-y-1 rounded-xl border border-rose-300 bg-rose-50 p-4">
          <div className="text-sm font-semibold text-rose-800">🚨 운영 알림 {alerts.count}건</div>
          {alerts.alerts.map((a) => (
            <div key={a.code} className="text-sm text-rose-700">
              <span className={`mr-2 rounded px-1.5 py-0.5 text-xs font-semibold ${a.severity === "critical" ? "bg-rose-600 text-white" : "bg-amber-200 text-amber-900"}`}>{a.severity}</span>
              {a.message}
            </div>
          ))}
        </div>
      )}
      {alerts && alerts.count === 0 && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700">✅ 운영 알림 없음 (임계치: 폴백률·오류율·p95 지연·일일 토큰·주간 만족도·회귀 정확도)</div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-700">운영 지표 (최근 7일)</h3>
        {isLoading && <div className="flex justify-center py-6"><Spinner /></div>}
        {data && data.total.turns === 0 && <p className="py-4 text-center text-sm text-slate-400">최근 7일 대화가 없습니다.</p>}
        {data && data.total.turns > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
                <tr>
                  <th className="py-2 pr-3"></th>
                  <th className="pr-3">턴</th>
                  <th className="pr-3">오류</th>
                  <th className="pr-3">폴백</th>
                  <th className="pr-3">p50</th>
                  <th className="pr-3">p95</th>
                  <th className="pr-3">LLM 호출</th>
                  <th className="pr-3">토큰</th>
                  <th className="pr-3">캐시 hit</th>
                  <th className="pr-3">추정 비용</th>
                </tr>
              </thead>
              <tbody>
                <Row label="합계" b={data.total} />
                {data.by_day.map((d) => <Row key={d.day} label={d.day} b={d} />)}
              </tbody>
            </table>
            <div className="mt-3 border-t border-slate-100 pt-3">
              <div className="mb-1 text-xs font-semibold text-slate-500">intent별</div>
              <table className="w-full text-sm">
                <tbody>
                  {data.by_intent.map((d) => <Row key={d.intent} label={d.intent} b={d} />)}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              폴백률 {pct(data.total.fallback_rate_pct)} · 오류율 {pct(data.total.error_rate_pct)} · 사용 모델: {data.models_in_use.join(", ") || "–"} ·
              비용은 정가 기준 추정치(캐시 읽기는 입력의 10%로 계산)
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
