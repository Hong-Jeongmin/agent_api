import { useArtifacts } from "../../api/hooks";
import type { Artifact } from "../../api/types";
import LocationBadge from "../common/LocationBadge";
import { formatBytes, formatDateTime } from "../../lib/format";
import Spinner from "../common/Spinner";

const KIND_ICON: Record<string, string> = { Table: "📋", Image: "🖼️", File: "📄", JSON: "🔡" };

export default function ArtifactTable({
  threadId,
  selectedId,
  onSelect,
}: {
  threadId: string;
  selectedId: string | null;
  onSelect: (a: Artifact) => void;
}) {
  const { data: artifacts, isLoading } = useArtifacts(threadId);

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!artifacts || artifacts.length === 0) {
    return <p className="py-10 text-center text-sm text-slate-400">이 세션에는 아직 아티팩트가 없습니다.</p>;
  }

  return (
    <table className="w-full text-sm">
      <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
        <tr>
          <th className="py-2 pl-4">이름</th>
          <th>유형</th>
          <th>생성</th>
          <th>행수</th>
          <th>크기</th>
          <th>위치</th>
          <th>생성 시간</th>
        </tr>
      </thead>
      <tbody>
        {artifacts.map((a) => (
          <tr
            key={a.id}
            onClick={() => onSelect(a)}
            className={`cursor-pointer border-b border-slate-100 hover:bg-slate-50 ${selectedId === a.id ? "bg-blue-50" : ""}`}
          >
            <td className="py-2 pl-4 font-medium text-slate-800">
              {KIND_ICON[a.kind] ?? "📦"} {a.name}
            </td>
            <td className="text-slate-500">{a.kind}</td>
            <td className="text-slate-500">{a.created_by_name || a.created_by}</td>
            <td className="text-slate-500">{a.row_count > 0 ? a.row_count.toLocaleString() : "–"}</td>
            <td className="text-slate-500">{a.size_bytes > 0 ? formatBytes(a.size_bytes) : "–"}</td>
            <td><LocationBadge location={a.location} /></td>
            <td className="text-slate-400">{formatDateTime(a.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
