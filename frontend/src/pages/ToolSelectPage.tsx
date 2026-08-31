import { useNavigate } from "react-router-dom";
import PageShell from "../components/layout/PageShell";
import { TOOLS } from "../lib/tools";

export default function ToolSelectPage() {
  const navigate = useNavigate();

  return (
    <PageShell title="Tool 실행" subtitle="실행할 tool을 선택하면 Chat 화면에서 추가 정보를 입력하고 실행합니다">
      <div className="p-6">
        <div className="grid grid-cols-5 gap-4">
          {TOOLS.map((tool) => (
            <button
              key={tool.key}
              onClick={() => navigate("/chat", { state: { tool: tool.key } })}
              className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 text-left transition-colors hover:border-blue-400 hover:bg-blue-50/40"
            >
              <div className="mb-2 text-2xl">{tool.icon}</div>
              <div className="text-sm font-semibold text-slate-800">{tool.title}</div>
              <p className="mt-1 flex-1 text-xs text-slate-500">{tool.description}</p>
              <p className="mt-2 text-[11px] text-slate-400">실행: {tool.agents.join(" → ")}</p>
              <span className="mt-3 inline-block self-start rounded-md bg-blue-600 px-2.5 py-1 text-xs font-medium text-white">
                선택
              </span>
            </button>
          ))}
        </div>
      </div>
    </PageShell>
  );
}
