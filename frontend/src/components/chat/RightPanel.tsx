import { useRef, useState } from "react";
import ContextTab from "./ContextTab";
import ArtifactsTab from "./ArtifactsTab";
import RunTimeline from "./RunTimeline";
import { useDevMode } from "../../lib/devMode";

type TabKey = "context" | "artifacts" | "run";
const PIN_KEY = "rightPanel.pinned";
const HIDE_DELAY_MS = 350;

/** Hidden by default: a thin handle on the right edge; hovering it (or the
 *  revealed panel) slides the panel in over the chat, leaving hides it again.
 *  The pin keeps it open and docks it (pushes the chat) for people who read
 *  it constantly — the pinned state is remembered per browser. */
export default function RightPanel({ threadId }: { threadId: string }) {
  const [devMode] = useDevMode();
  const [pinned, setPinned] = useState<boolean>(() => {
    try {
      return localStorage.getItem(PIN_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [hovering, setHovering] = useState(false);
  const hideTimer = useRef<number | null>(null);

  // All three tabs are always available — the panel itself is hidden until
  // hovered, so the Run inspector no longer needs the developer-mode gate.
  // devMode still controls the token counter inside the Context tab.
  const tabs: { key: TabKey; label: string }[] = [
    { key: "context", label: "Context" },
    { key: "artifacts", label: "Artifacts" },
    { key: "run", label: "Run" },
  ];
  const [tab, setTab] = useState<TabKey>("run");

  const togglePin = () => {
    setPinned((v) => {
      try {
        localStorage.setItem(PIN_KEY, v ? "0" : "1");
      } catch {
        // storage unavailable — in-memory only
      }
      return !v;
    });
  };

  const onEnter = () => {
    if (hideTimer.current) window.clearTimeout(hideTimer.current);
    setHovering(true);
  };
  const onLeave = () => {
    if (hideTimer.current) window.clearTimeout(hideTimer.current);
    hideTimer.current = window.setTimeout(() => setHovering(false), HIDE_DELAY_MS);
  };

  const open = pinned || hovering;

  const panel = (
    <div className="flex h-full w-80 flex-col border-l border-slate-200 bg-slate-50 shadow-xl">
      <div className="flex items-center border-b border-slate-200 bg-white">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`flex-1 border-b-2 px-3 py-2 text-sm font-medium transition-colors ${
              tab === t.key ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
        <button
          onClick={togglePin}
          title={pinned ? "고정 해제 (마우스를 떼면 숨김)" : "패널 고정"}
          className={`mx-1 rounded px-1.5 py-1 text-xs ${pinned ? "bg-blue-100 text-blue-700" : "text-slate-400 hover:bg-slate-100"}`}
        >
          📌
        </button>
      </div>
      <div className="flex-1 overflow-auto">
        {tab === "context" && <ContextTab threadId={threadId} devMode={devMode} />}
        {tab === "artifacts" && <ArtifactsTab threadId={threadId} />}
        {tab === "run" && <RunTimeline threadId={threadId} />}
      </div>
    </div>
  );

  if (pinned) {
    return <div className="h-full shrink-0">{panel}</div>;
  }

  return (
    <div className="relative h-full w-3 shrink-0" onMouseEnter={onEnter} onMouseLeave={onLeave}>
      {/* edge handle — the only thing visible while hidden */}
      <div
        className={`flex h-full w-3 cursor-pointer items-center justify-center border-l transition-colors ${
          open ? "border-blue-300 bg-blue-50" : "border-slate-200 bg-slate-100 hover:bg-blue-50"
        }`}
        title="Context / Artifacts 패널 (마우스를 올리면 열림)"
      >
        <span className="select-none text-[9px] leading-none text-slate-400" style={{ writingMode: "vertical-rl" }}>◂ 패널</span>
      </div>
      {/* slide-over panel */}
      <div
        className={`absolute top-0 right-3 z-20 h-full transition-transform duration-200 ease-out ${
          open ? "translate-x-0" : "pointer-events-none translate-x-full opacity-0"
        }`}
      >
        {panel}
      </div>
    </div>
  );
}
