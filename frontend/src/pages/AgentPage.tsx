import { useEffect, useState } from "react";
import { useAgents } from "../api/hooks";
import PageShell from "../components/layout/PageShell";
import AgentList from "../components/agent/AgentList";
import AgentDetailPanel from "../components/agent/AgentDetailPanel";

export default function AgentPage() {
  const { data: agents } = useAgents();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedId && agents && agents.length > 0) setSelectedId(agents[0].id);
  }, [agents, selectedId]);

  return (
    <PageShell title="Agent" subtitle="도구/스킬 관리 — 에이전트별 Tool 바인딩, 실행 위치, 승인 정책">
      <div className="flex h-full">
        <div className="w-72 shrink-0 overflow-auto border-r border-slate-200 p-4">
          <AgentList selectedId={selectedId} onSelect={setSelectedId} />
        </div>
        {selectedId && <AgentDetailPanel agentId={selectedId} />}
      </div>
    </PageShell>
  );
}
