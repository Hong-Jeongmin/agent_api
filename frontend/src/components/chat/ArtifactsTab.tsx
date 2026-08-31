import { useArtifacts } from "../../api/hooks";
import { fileUrl } from "../../api/client";
import LocationBadge from "../common/LocationBadge";
import { formatBytes, formatDateTime } from "../../lib/format";
import Spinner from "../common/Spinner";

const KIND_ICON: Record<string, string> = { Table: "📋", Image: "🖼️", File: "📄", JSON: "🔡" };

export default function ArtifactsTab({ threadId }: { threadId: string }) {
  const { data: artifacts, isLoading } = useArtifacts(threadId);

  if (isLoading) return <div className="flex justify-center py-6"><Spinner /></div>;
  if (!artifacts || artifacts.length === 0) {
    return <p className="px-3 py-6 text-center text-xs text-slate-400">아직 생성된 아티팩트가 없습니다.</p>;
  }

  return (
    <div className="space-y-2 p-3">
      {artifacts.map((a) => (
        <div key={a.id} className="rounded-lg border border-slate-200 bg-white p-3">
          <div className="flex items-center gap-2">
            <span>{KIND_ICON[a.kind] ?? "📦"}</span>
            <span className="flex-1 truncate text-sm font-medium text-slate-800">{a.name}</span>
            <LocationBadge location={a.location} />
          </div>
          <div className="mt-1 flex flex-wrap gap-x-3 text-xs text-slate-400">
            <span>{a.created_by_name}</span>
            {a.row_count > 0 && <span>{a.row_count.toLocaleString()} rows</span>}
            {a.size_bytes > 0 && <span>{formatBytes(a.size_bytes)}</span>}
            <span>{formatDateTime(a.created_at)}</span>
          </div>
          {a.has_file && a.file_url && (
            a.kind === "Image" ? (
              <img src={fileUrl(a.file_url)} alt={a.name} className="mt-2 max-h-40 rounded border border-slate-100" />
            ) : (
              <a href={fileUrl(a.file_url)} target="_blank" rel="noreferrer" className="mt-2 inline-block text-xs font-medium text-blue-600 hover:underline">
                파일 다운로드 →
              </a>
            )
          )}
        </div>
      ))}
    </div>
  );
}
