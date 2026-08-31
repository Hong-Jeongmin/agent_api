import { useState } from "react";
import type { Run } from "../../api/types";
import LocationBadge from "../common/LocationBadge";
import StatusBadge from "../common/StatusBadge";
import { formatDuration } from "../../lib/format";

const KIND_ICON: Record<Run["kind"], string> = { llm: "🧠", tool: "🔧", skill: "✨" };

export default function ToolRunCard({ run }: { run: Run }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="max-w-2xl overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50"
      >
        <span>{KIND_ICON[run.kind]}</span>
        <span className="flex-1 truncate text-sm font-medium text-slate-800">{run.name}</span>
        <LocationBadge location={run.location} />
        <StatusBadge status={run.status} />
        <span className="text-xs text-slate-400">{formatDuration(run.duration_ms)}</span>
      </button>
      {open && (
        <div className="border-t border-slate-100 bg-slate-50 px-3 py-2 text-xs text-slate-600">
          <p className="mb-1">{run.output_summary || run.error || "실행 중..."}</p>
          {Object.keys(run.input).length > 0 && (
            <pre className="overflow-x-auto rounded bg-slate-900 p-2 text-[11px] text-slate-100">
              {JSON.stringify(run.input, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
