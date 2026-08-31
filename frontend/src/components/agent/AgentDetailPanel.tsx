import { useAgentDetail } from "../../api/hooks";
import LocationBadge from "../common/LocationBadge";
import Spinner from "../common/Spinner";

const APPROVAL_LABEL: Record<string, string> = { auto: "자동 실행", conditional: "조건부 승인", always: "항상 승인" };
const APPROVAL_STYLE: Record<string, string> = {
  auto: "bg-slate-100 text-slate-600",
  conditional: "bg-amber-100 text-amber-700",
  always: "bg-rose-100 text-rose-700",
};

export default function AgentDetailPanel({ agentId }: { agentId: string }) {
  const { data: agent, isLoading } = useAgentDetail(agentId);

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!agent) return null;

  return (
    <div className="flex-1 overflow-auto p-6">
      <h2 className="text-lg font-semibold text-slate-900">{agent.name}</h2>
      <p className="mt-1 text-sm text-slate-500">{agent.description}</p>
      <div className="mt-3 text-sm text-slate-500">
        Local({agent.location_breakdown.LOCAL}) · Hub({agent.location_breakdown.HUB}) · Remote({agent.location_breakdown.REMOTE})
      </div>

      <h3 className="mt-6 mb-2 text-sm font-semibold text-slate-700">바인딩된 Tool ({agent.tools.length})</h3>
      {agent.tools.length === 0 ? (
        <p className="text-sm text-slate-400">바인딩된 Tool이 없습니다.</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
            <tr>
              <th className="py-2">도구</th>
              <th>설명</th>
              <th>위치</th>
              <th>승인 정책</th>
            </tr>
          </thead>
          <tbody>
            {agent.tools.map((t) => (
              <tr key={t.name} className="border-b border-slate-100">
                <td className="py-2 font-medium text-slate-800">{t.name}</td>
                <td className="max-w-xs text-slate-500">{t.description}</td>
                <td><LocationBadge location={t.location} /></td>
                <td>
                  <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${APPROVAL_STYLE[t.approval]}`}>
                    {APPROVAL_LABEL[t.approval]}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
