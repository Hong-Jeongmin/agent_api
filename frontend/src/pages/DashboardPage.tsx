import { useDashboardSummary } from "../api/hooks";
import PageShell from "../components/layout/PageShell";
import StatTile from "../components/dashboard/StatTile";
import LocationRatioBar from "../components/dashboard/LocationRatioBar";
import WeeklyQualityTable from "../components/dashboard/WeeklyQualityTable";
import OpsSection from "../components/dashboard/OpsSection";
import { formatCompact, formatDuration } from "../lib/format";
import Spinner from "../components/common/Spinner";

export default function DashboardPage() {
  const { data, isLoading } = useDashboardSummary();

  return (
    <PageShell title="Dashboard" subtitle="실행 요약">
      <div className="mx-auto max-w-4xl space-y-6 p-6">
        {isLoading && <div className="flex justify-center py-10"><Spinner /></div>}
        {data && (
          <>
            <OpsSection />
            <div className="grid grid-cols-3 gap-4">
              <StatTile label="총 토큰 사용량" value={formatCompact(data.total_tokens_used)} />
              <StatTile label="총 실행 횟수" value={formatCompact(data.total_run_count)} />
              <StatTile label="평균 응답 시간" value={formatDuration(data.avg_response_time_ms)} />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold text-slate-700">실행 위치 비율</h3>
              <LocationRatioBar ratios={data.location_ratio_pct} />
            </div>

            <div>
              <h3 className="mb-3 text-sm font-semibold text-slate-700">도메인 KPI</h3>
              <div className="grid grid-cols-3 gap-4">
                <StatTile label="이번 주 분석한 Lot 수" value={formatCompact(data.domain_kpis.lots_analyzed_this_week)} />
                <StatTile label="수율 분석 실행 건수" value={formatCompact(data.domain_kpis.yield_analyses_run)} />
                <StatTile label="생성된 리포트 수" value={formatCompact(data.domain_kpis.reports_generated)} />
                <StatTile label="긍정 피드백" value={formatCompact(data.domain_kpis.positive_feedback_count)} />
                <StatTile label="부정 피드백" value={formatCompact(data.domain_kpis.negative_feedback_count)} />
                <StatTile label="Golden Dataset 크기" value={formatCompact(data.domain_kpis.golden_dataset_size)} />
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold text-slate-700">주간 답변 만족도 추세</h3>
              <WeeklyQualityTable />
            </div>
          </>
        )}
      </div>
    </PageShell>
  );
}
