import { useEffect, useState } from "react";
import { useThreads } from "../api/hooks";
import type { Artifact } from "../api/types";
import PageShell from "../components/layout/PageShell";
import ArtifactTable from "../components/workspace/ArtifactTable";
import ArtifactDetailPanel from "../components/workspace/ArtifactDetailPanel";

export default function WorkspacePage() {
  const { data: threads } = useThreads();
  const [threadId, setThreadId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Artifact | null>(null);

  useEffect(() => {
    if (!threadId && threads && threads.length > 0) setThreadId(threads[0].id);
  }, [threads, threadId]);

  return (
    <PageShell
      title="Workspace"
      subtitle="세션별 아티팩트 (Tool/Skill 실행으로 생성된 데이터)"
      actions={
        <select
          value={threadId ?? ""}
          onChange={(e) => {
            setThreadId(e.target.value);
            setSelected(null);
          }}
          className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"
        >
          {threads?.map((t) => (
            <option key={t.id} value={t.id}>{t.title}</option>
          ))}
        </select>
      }
    >
      {!threadId ? (
        <p className="p-6 text-sm text-slate-400">세션이 없습니다.</p>
      ) : (
        <div className="flex h-full">
          <div className="flex-1 overflow-auto p-4">
            <ArtifactTable threadId={threadId} selectedId={selected?.id ?? null} onSelect={setSelected} />
          </div>
          {selected && <ArtifactDetailPanel artifact={selected} />}
        </div>
      )}
    </PageShell>
  );
}
