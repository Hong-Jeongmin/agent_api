import { useState } from "react";
import type { Artifact } from "../../api/types";
import { fileUrl } from "../../api/client";
import { formatBytes } from "../../lib/format";
import GenericResultTable from "../data/GenericResultTable";

const KIND_ICON: Record<string, string> = { Table: "📋", Image: "🖼️", File: "📄", JSON: "🔡" };

function hasContent(a: Artifact): boolean {
  return (a.has_file && !!a.file_url) || a.preview.length > 0;
}

function ArtifactPreviewCard({ artifact: a }: { artifact: Artifact }) {
  return (
    <div className="max-w-2xl overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2">
        <span>{KIND_ICON[a.kind] ?? "📦"}</span>
        <span className="flex-1 truncate text-sm font-medium text-slate-800">{a.name}</span>
        <span className="text-xs text-slate-400">
          {a.row_count > 0 && `${a.row_count.toLocaleString()} rows`}
          {a.row_count > 0 && a.size_bytes > 0 && " · "}
          {a.size_bytes > 0 && formatBytes(a.size_bytes)}
        </span>
      </div>
      <div className="px-3 py-2">
        {a.has_file && a.file_url && a.kind === "Image" && (
          <img src={fileUrl(a.file_url)} alt={a.name} className="max-h-72 rounded border border-slate-100" />
        )}
        {a.has_file && a.file_url && a.kind === "File" && (
          <a
            href={fileUrl(a.file_url)}
            target="_blank"
            rel="noreferrer"
            className="inline-block rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            {a.name} 다운로드 →
          </a>
        )}
        {a.preview.length > 0 && (
          <div className={a.has_file ? "mt-2" : ""}>
            <GenericResultTable rows={a.preview} />
          </div>
        )}
      </div>
    </div>
  );
}

const INITIAL_VISIBLE = 4;

/** Deliverables first: chip-level evidence (inspection table, outlier
 *  scatters) when the turn was about a chip, then files/images, then Skill
 *  outputs; raw Tool query tables (yield_db_result, stdf_raw_*) and the rest
 *  of the analysis pareto stay behind "더 보기" until the user wants them. */
function priority(a: Artifact): number {
  if (a.name.startsWith("chip_")) return 0;
  if (a.kind === "File" || a.kind === "Image") return 1;
  if (a.created_by === "Skill") return 2;
  return 3;
}

export default function ArtifactPreviewList({ artifacts }: { artifacts: Artifact[] }) {
  const [expanded, setExpanded] = useState(false);
  const visible = artifacts
    .filter(hasContent)
    .map((a, i) => [a, i] as const)
    .sort(([a, i], [b, j]) => priority(a) - priority(b) || i - j)
    .map(([a]) => a);
  if (visible.length === 0) return null;
  const shown = expanded ? visible : visible.slice(0, INITIAL_VISIBLE);
  const hidden = visible.length - shown.length;

  return (
    <div className="space-y-2">
      {shown.map((a) => <ArtifactPreviewCard key={a.id} artifact={a} />)}
      {hidden > 0 && (
        <button onClick={() => setExpanded(true)} className="px-1 text-xs font-medium text-blue-600 hover:underline">
          아티팩트 {hidden}개 더 보기
        </button>
      )}
    </div>
  );
}
