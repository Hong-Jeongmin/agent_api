import { useAgents } from "../../api/hooks";
import Spinner from "../common/Spinner";

export default function AgentList({ selectedId, onSelect }: { selectedId: string | null; onSelect: (id: string) => void }) {
  const { data: agents, isLoading } = useAgents();

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;

  return (
    <div className="space-y-2">
      {agents?.map((a) => (
        <button
          key={a.id}
          onClick={() => onSelect(a.id)}
          className={`block w-full rounded-lg border p-3 text-left transition-colors ${
            selectedId === a.id ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-white hover:bg-slate-50"
          }`}
        >
          <div className="font-medium text-slate-800">{a.name}</div>
          <div className="mt-0.5 text-xs text-slate-500">{a.description}</div>
          <div className="mt-2 text-xs text-slate-400">
            Local({a.location_breakdown.LOCAL}) · Hub({a.location_breakdown.HUB}) · Remote({a.location_breakdown.REMOTE})
          </div>
        </button>
      ))}
    </div>
  );
}
