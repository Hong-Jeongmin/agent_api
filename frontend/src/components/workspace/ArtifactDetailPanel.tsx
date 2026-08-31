import { useState } from "react";
import type { Artifact } from "../../api/types";
import { fileUrl } from "../../api/client";
import LocationBadge from "../common/LocationBadge";
import { formatBytes, formatDateTime } from "../../lib/format";

export default function ArtifactDetailPanel({ artifact }: { artifact: Artifact }) {
  const [tab, setTab] = useState<"overview" | "data">("overview");
  const previewColumns = artifact.preview.length > 0 ? Object.keys(artifact.preview[0]) : [];

  return (
    <div className="flex h-full w-96 shrink-0 flex-col border-l border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-4 py-3">
        <h2 className="truncate text-sm font-semibold text-slate-800">{artifact.name}</h2>
        <div className="mt-1 flex items-center gap-2">
          <LocationBadge location={artifact.location} />
          <span className="text-xs text-slate-400">{artifact.kind}</span>
        </div>
      </div>
      <div className="flex border-b border-slate-200">
        {(["overview", "data"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 border-b-2 px-3 py-2 text-sm font-medium ${
              tab === t ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500"
            }`}
          >
            {t === "overview" ? "개요" : "데이터"}
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-auto p-4 text-sm">
        {tab === "overview" ? (
          <dl className="space-y-2">
            <Row label="생성 방법" value={`${artifact.created_by} · ${artifact.created_by_name}`} />
            <Row label="행수" value={artifact.row_count > 0 ? artifact.row_count.toLocaleString() : "–"} />
            <Row label="크기" value={artifact.size_bytes > 0 ? formatBytes(artifact.size_bytes) : "–"} />
            <Row label="생성 시간" value={formatDateTime(artifact.created_at)} />
            <Row label="Run ID" value={artifact.run_id || "–"} />
          </dl>
        ) : (
          <>
            {artifact.has_file && artifact.file_url && artifact.kind === "Image" && (
              <img src={fileUrl(artifact.file_url)} alt={artifact.name} className="mb-3 w-full rounded border border-slate-200" />
            )}
            {artifact.has_file && artifact.file_url && artifact.kind === "File" && (
              <a href={fileUrl(artifact.file_url)} target="_blank" rel="noreferrer" className="mb-3 inline-block text-sm font-medium text-blue-600 hover:underline">
                파일 다운로드 →
              </a>
            )}
            {previewColumns.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-400">
                      {previewColumns.map((c) => (
                        <th key={c} className="py-1 pr-3">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {artifact.preview.map((row, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        {previewColumns.map((c) => (
                          <td key={c} className="py-1 pr-3 text-slate-600">{String(row[c] ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              !artifact.has_file && <p className="text-slate-400">미리볼 데이터가 없습니다.</p>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-400">{label}</dt>
      <dd className="text-slate-700">{value}</dd>
    </div>
  );
}
