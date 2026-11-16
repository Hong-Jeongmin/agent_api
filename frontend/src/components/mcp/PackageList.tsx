import type { McpPackage } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import PackageStatusBadge from "./PackageStatusBadge";

export default function PackageList({
  packages,
  selectedId,
  onSelect,
  onNew,
}: {
  packages: McpPackage[] | undefined;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
}) {
  return (
    <div className="flex h-full flex-col">
      <button
        onClick={onNew}
        className="mb-3 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
      >
        + 새 패키지 제출
      </button>
      <div className="flex-1 space-y-1 overflow-auto">
        {packages?.length === 0 && (
          <p className="py-8 text-center text-xs text-slate-400">제출된 패키지가 없습니다.</p>
        )}
        {packages?.map((p) => (
          <button
            key={p.id}
            onClick={() => onSelect(p.id)}
            className={`w-full rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
              selectedId === p.id ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-white hover:bg-slate-50"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-medium text-slate-800">{p.server_id}</span>
              <span className="shrink-0 text-xs text-slate-400">v{p.version}</span>
            </div>
            <div className="mt-1 flex items-center justify-between gap-2">
              <PackageStatusBadge status={p.status} />
              <span className="shrink-0 text-[11px] text-slate-400">{formatDateTime(p.submitted_at)}</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
