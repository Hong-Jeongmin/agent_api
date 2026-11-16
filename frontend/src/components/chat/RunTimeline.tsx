import { useState } from "react";
import { useRuns } from "../../api/hooks";
import type { Run } from "../../api/types";
import LocationBadge from "../common/LocationBadge";
import StatusBadge from "../common/StatusBadge";
import { formatDuration } from "../../lib/format";
import Spinner from "../common/Spinner";
import TurnProgress from "./TurnProgress";

const KIND_ICON: Record<Run["kind"], string> = { llm: "🧠", tool: "🔧", skill: "✨" };

function RunDetail({ run }: { run: Run }) {
  return (
    <div className="mt-2 rounded-lg border border-slate-200 bg-white p-3 text-xs">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <LocationBadge location={run.location} />
        <StatusBadge status={run.status} />
        <span className="text-slate-400">{formatDuration(run.duration_ms)}</span>
        {run.agent && <span className="text-slate-400">agent: {run.agent}</span>}
      </div>
      {run.error && <p className="mb-2 rounded bg-rose-50 p-2 text-rose-700">{run.error}</p>}
      <p className="mb-2 text-slate-600">{run.output_summary}</p>
      {Object.keys(run.input).length > 0 && (
        <>
          <div className="mb-1 font-semibold text-slate-500">입력</div>
          <pre className="overflow-x-auto rounded bg-slate-900 p-2 text-slate-100">
            {JSON.stringify(run.input, null, 2)}
          </pre>
        </>
      )}
    </div>
  );
}

export default function RunTimeline({ threadId }: { threadId: string }) {
  const { data: runs, isLoading } = useRuns(threadId);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [openTurns, setOpenTurns] = useState<Set<string>>(new Set());

  if (isLoading) return <div className="flex justify-center py-6"><Spinner /></div>;
  if (!runs || runs.length === 0) {
    return <p className="px-3 py-6 text-center text-xs text-slate-400">아직 실행된 Run이 없습니다.</p>;
  }

  const turnIds = [...new Set(runs.map((r) => r.turn_id))];
  const lastTurnId = turnIds[turnIds.length - 1];
  const isOpen = (turnId: string) => turnId === lastTurnId || openTurns.has(turnId);

  return (
    <div className="space-y-3 p-3">
      {turnIds.map((turnId) => {
        const turnRuns = runs.filter((r) => r.turn_id === turnId);
        const open = isOpen(turnId);
        return (
          <div key={turnId} className="rounded-lg border border-slate-200 bg-white">
            <button
              onClick={() =>
                setOpenTurns((prev) => {
                  const next = new Set(prev);
                  if (next.has(turnId)) next.delete(turnId);
                  else next.add(turnId);
                  return next;
                })
              }
              className="flex w-full items-center justify-between px-3 py-2 text-xs font-semibold text-slate-500"
            >
              <span>Turn #{turnId}</span>
              <span>{turnRuns.length} steps</span>
            </button>
            {open && (
              <div className="border-t border-slate-100 px-3 pt-2">
                {/* 기록된 Run에서 단계를 유도하므로 지난 턴에도 그대로 적용된다 */}
                <TurnProgress
                  runs={turnRuns}
                  status={turnRuns.some((r) => r.status === "running") ? "streaming"
                    : turnRuns.some((r) => r.status === "error") ? "error"
                    : turnRuns.some((r) => r.status === "awaiting_approval") ? "awaiting_approval"
                    : "completed"}
                  compact
                />
              </div>
            )}
            {open && (
              <ol className="space-y-1 border-t border-slate-100 px-3 py-2">
                {turnRuns.map((run) => (
                  <li key={run.id}>
                    <button
                      onClick={() => setSelectedRunId(selectedRunId === run.id ? null : run.id)}
                      className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-slate-50 ${
                        selectedRunId === run.id ? "bg-blue-50" : ""
                      }`}
                    >
                      <span className="w-4 text-slate-400">{run.step_index}</span>
                      <span>{KIND_ICON[run.kind]}</span>
                      <span className="flex-1 truncate text-slate-700">{run.name}</span>
                      <LocationBadge location={run.location} />
                      <span className="w-12 text-right text-slate-400">{formatDuration(run.duration_ms)}</span>
                    </button>
                    {selectedRunId === run.id && <RunDetail run={run} />}
                  </li>
                ))}
              </ol>
            )}
          </div>
        );
      })}
    </div>
  );
}
