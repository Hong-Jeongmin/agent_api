import { useEffect } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useDevMode } from "../../lib/devMode";

const NAV_ITEMS = [
  { to: "/chat", label: "Chat", icon: "💬" },
  { to: "/tools", label: "Tool 실행", icon: "🧰" },
  { to: "/workspace", label: "Workspace", icon: "🗂️" },
  { to: "/hitl", label: "HITL 승인", icon: "✅" },
  { to: "/runtime", label: "Local Runtime", icon: "🖥️" },
  { to: "/dashboard", label: "Dashboard", icon: "📊" },
  { to: "/knowledge", label: "Knowledge", icon: "📚" },
  { to: "/feedback", label: "Feedback", icon: "🛠️" },
];

// Developer-only screens: collapsed into a small toggle at the bottom of the
// sidebar. Hidden from the default view, but not access-controlled — that is
// the admin-token work deferred to the deployment phase.
const DEV_ITEMS = [
  { to: "/agents", label: "Agent (tool 바인딩)", icon: "🤖" },
  { to: "/mcp-packages", label: "MCP Package 제출", icon: "📦" },
];

function linkClass(isActive: boolean, compact = false): string {
  return `flex items-center gap-2 rounded-lg px-3 ${compact ? "py-1.5 text-xs" : "py-2 text-sm"} font-medium transition-colors ${
    isActive ? "bg-blue-600 text-white" : "text-slate-300 hover:bg-slate-800 hover:text-white"
  }`;
}

export default function Sidebar() {
  const location = useLocation();
  const onDevPage = DEV_ITEMS.some((d) => location.pathname.startsWith(d.to));
  const [devOpen, setDevOpen] = useDevMode();

  // landing directly on a dev page (deep link / refresh) reveals the group
  useEffect(() => {
    if (onDevPage && !devOpen) setDevOpen(true);
  }, [onDevPage, devOpen, setDevOpen]);

  const toggleDev = () => setDevOpen(!devOpen);

  return (
    <aside className="flex h-full w-56 shrink-0 flex-col bg-slate-900 text-slate-300">
      <div className="flex items-center gap-2 px-4 py-4 text-white">
        <span className="text-lg font-bold">🧭 WATI Agent Hub</span>
      </div>
      <nav className="flex-1 space-y-1 px-2">
        {NAV_ITEMS.map((item) => (
          <NavLink key={item.to} to={item.to} className={({ isActive }) => linkClass(isActive)}>
            <span>{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-800 px-2 py-2">
        <button
          onClick={toggleDev}
          className={`flex w-full items-center gap-2 rounded-md px-3 py-1.5 text-xs transition-colors ${
            devOpen || onDevPage ? "text-slate-300" : "text-slate-600 hover:text-slate-400"
          }`}
          title="개발자 전용 화면"
        >
          <span className="text-[10px]">{devOpen ? "▾" : "▸"}</span>
          <span>개발자</span>
          {!devOpen && onDevPage && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-blue-500" />}
        </button>
        {devOpen && (
          <div className="mt-1 space-y-1 pl-2">
            {DEV_ITEMS.map((item) => (
              <NavLink key={item.to} to={item.to} className={({ isActive }) => linkClass(isActive, true)}>
                <span>{item.icon}</span>
                {item.label}
              </NavLink>
            ))}
          </div>
        )}
      </div>

      <div className="border-t border-slate-800 px-4 py-3 text-xs text-slate-500">
        WATI (WT AI Orchestrator)
        <br />
        v0.1.0
      </div>
    </aside>
  );
}
