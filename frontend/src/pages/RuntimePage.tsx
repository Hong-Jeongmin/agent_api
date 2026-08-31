import { useRuntimeStatus } from "../api/hooks";
import PageShell from "../components/layout/PageShell";
import { formatDateTime } from "../lib/format";
import Spinner from "../components/common/Spinner";

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="mt-1 text-sm font-semibold text-slate-800">{value}</div>
    </div>
  );
}

export default function RuntimePage() {
  const { data: status, isLoading } = useRuntimeStatus();

  return (
    <PageShell title="Local Runtime" subtitle="엔지니어 PC/분석 서버 연결 상태">
      <div className="mx-auto max-w-2xl p-6">
        {isLoading && <div className="flex justify-center py-10"><Spinner /></div>}
        {status && (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
              <span className={`h-2.5 w-2.5 rounded-full ${status.connected ? "bg-emerald-500" : "bg-rose-500"}`} />
              <span className="font-semibold text-slate-800">{status.runtime_id}</span>
              <span className="ml-auto rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-700">
                {status.connected ? "연결됨" : "연결 끊김"}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3 p-4">
              <Stat label="마지막 연결" value={formatDateTime(status.last_connected_at)} />
              <Stat label="버전" value={status.version} />
              <Stat label="가용 메모리" value={`${status.memory_available_gb} GB / ${status.memory_total_gb} GB (${status.memory_used_pct}% 사용중)`} />
              <Stat label="가용 디스크" value={`${status.disk_available_gb} GB / ${status.disk_total_gb} GB`} />
              <Stat label="등록된 Tool 수" value={String(status.registered_tool_count)} />
              <Stat label="기동 시각" value={formatDateTime(status.started_at)} />
            </div>
            <div className="border-t border-slate-200 px-4 py-3">
              <div className="mb-1 text-xs text-slate-400">등록된 Tool</div>
              <div className="flex flex-wrap gap-1.5">
                {status.registered_tools.map((t) => (
                  <span key={t} className="rounded-full bg-blue-50 px-2 py-0.5 text-xs text-blue-700">{t}</span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </PageShell>
  );
}
