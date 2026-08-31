import { useHitlPending, useResolveHitl } from "../api/hooks";
import PageShell from "../components/layout/PageShell";
import RiskBadge from "../components/common/RiskBadge";
import { formatDateTime } from "../lib/format";
import Spinner from "../components/common/Spinner";

export default function HitlPage() {
  const { data: pending, isLoading } = useHitlPending();
  const resolve = useResolveHitl();

  return (
    <PageShell title="HITL 승인" subtitle="대기 중인 Tool 실행 승인 요청">
      <div className="mx-auto max-w-3xl space-y-3 p-6">
        {isLoading && <div className="flex justify-center py-10"><Spinner /></div>}
        {pending?.length === 0 && (
          <p className="py-10 text-center text-sm text-slate-400">대기 중인 승인 요청이 없습니다.</p>
        )}
        {pending?.map((p) => (
          <div key={p.id} className="overflow-hidden rounded-xl border border-amber-300 bg-amber-50">
            <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-100/60 px-4 py-2">
              <span>⚠️</span>
              <span className="text-sm font-semibold text-amber-900">{p.tool_name}</span>
              <span className="ml-auto text-xs text-amber-700">{formatDateTime(p.created_at)}</span>
            </div>
            <div className="space-y-2 px-4 py-3">
              {p.request_summary && (
                <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{p.request_summary}</pre>
              )}
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                <span>실행 위치: <strong>{p.location}</strong></span>
                <RiskBadge level={p.risk_level} />
              </div>
              {p.reason && <p className="text-xs text-amber-800">{p.reason}</p>}
            </div>
            <div className="flex justify-end gap-2 border-t border-amber-200 px-4 py-2">
              <button
                onClick={() => resolve.mutate({ approvalId: p.id, approved: false })}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                거부
              </button>
              <button
                onClick={() => resolve.mutate({ approvalId: p.id, approved: true })}
                className="rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
              >
                실행 승인
              </button>
            </div>
          </div>
        ))}
      </div>
    </PageShell>
  );
}
