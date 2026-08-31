import { useCallback, useMemo, useRef, useState } from "react";
import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from "d3-force";
import { useKnowledgeGraph } from "../../api/hooks";
import type { GraphNode } from "../../api/types";
import Spinner from "../common/Spinner";

const W = 1400;
const H = 780;
const PAD = 60;
const MIN_K = 0.35;
const MAX_K = 4;

const CATEGORY_COLOR: Record<string, string> = {
  concepts: "#3b82f6", runbooks: "#14b8a6", cases: "#d946ef",
  system_errors: "#ef4444", equipment_manuals: "#06b6d4", issue_reports: "#ec4899",
  test_item_ontology: "#84cc16", test_program_specs: "#eab308", bin_definitions: "#8b5cf6",
  glossary: "#64748b", golden: "#10b981", raw: "#94a3b8",
};
const color = (c: string) => CATEGORY_COLOR[c] ?? "#64748b";

interface SimNode extends SimulationNodeDatum, GraphNode { r: number; label: string }

/** 라벨은 경로의 마지막 조각을 쓴다 — Obsidian이 파일명을 쓰는 것과 같은 이유로,
 *  긴 frontmatter 제목("Test Item Ontology — VOH (test_no 1009)")을 그대로 쓰면
 *  중앙 밀집 구역에서 서로 겹쳐 아무것도 읽을 수 없다. 전체 제목은 아래 상세에 있다. */
function shortLabel(slug: string): string {
  const leaf = slug.split("/").pop() ?? slug;
  return leaf.length > 24 ? `${leaf.slice(0, 23)}…` : leaf;
}

/** 노드 id에서 결정론적 초기 좌표 — 새로고침해도 같은 그림이 나온다. */
function seed(id: string): [number, number] {
  let h = 2166136261;
  for (let i = 0; i < id.length; i++) { h ^= id.charCodeAt(i); h = Math.imul(h, 16777619); }
  const a = ((h >>> 0) / 4294967295) * Math.PI * 2;
  const rad = 80 + (((h >>> 8) & 0xff) / 255) * 320;
  return [W / 2 + Math.cos(a) * rad, H / 2 + Math.sin(a) * rad];
}

function layout(nodes: GraphNode[], edges: { source: string; target: string }[]) {
  const sim: SimNode[] = nodes.map((n) => {
    const [x, y] = seed(n.id);
    const deg = n.links + n.backlinks;
    return { ...n, x, y, r: 5 + Math.min(11, deg * 0.85), label: shortLabel(n.id) };
  });
  const byId = new Map(sim.map((n) => [n.id, n]));
  const links: SimulationLinkDatum<SimNode>[] = edges
    .filter((e) => byId.has(e.source) && byId.has(e.target))
    .map((e) => ({ source: byId.get(e.source)!, target: byId.get(e.target)! }));

  forceSimulation(sim)
    .force("charge", forceManyBody<SimNode>().strength(-420).distanceMax(650))
    .force("link", forceLink<SimNode, SimulationLinkDatum<SimNode>>(links).distance(110).strength(0.35))
    .force("center", forceCenter(W / 2, H / 2).strength(0.04))
    // 라벨이 겹치지 않을 만큼 서로 밀어낸다 — 전부 표시하려면 이게 필요하다
    .force("collide", forceCollide<SimNode>((d) => d.r + Math.min(46, d.label.length * 3.2)).strength(0.95))
    .stop()
    .tick(500);

  // 힘 파라미터를 어떻게 잡아도 결과가 캔버스 한쪽에 몰릴 수 있으므로, 끝난 뒤
  // 실제 경계에 맞춰 한 번 늘려 화면을 채운다.
  const xs = sim.map((n) => n.x ?? 0), ys = sim.map((n) => n.y ?? 0);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const k = Math.min((W - PAD * 2) / Math.max(x1 - x0, 1), (H - PAD * 2) / Math.max(y1 - y0, 1));
  for (const n of sim) {
    n.x = PAD + ((n.x ?? 0) - x0) * k + (W - PAD * 2 - (x1 - x0) * k) / 2;
    n.y = PAD + ((n.y ?? 0) - y0) * k + (H - PAD * 2 - (y1 - y0) * k) / 2;
  }

  return { sim, links };
}

/** 문서가 어떻게 이어져 있는지 — 고립된 문서와 허브 문서가 한눈에 보인다. */
export default function KnowledgeMap({ onOpen, activeSlug }: { onOpen: (slug: string) => void; activeSlug: string | null }) {
  const { data, isLoading } = useKnowledgeGraph();
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [view, setView] = useState({ k: 1, x: 0, y: 0 });
  const [moved, setMoved] = useState<Record<string, { x: number; y: number }>>({});
  const drag = useRef<{ id: string | null; sx: number; sy: number; vx: number; vy: number } | null>(null);

  const { sim, links } = useMemo(
    () => (data ? layout(data.nodes, data.edges) : { sim: [], links: [] }),
    [data],
  );
  const at = useCallback(
    (n: SimNode) => moved[n.id] ?? { x: n.x ?? 0, y: n.y ?? 0 },
    [moved],
  );

  const active = activeSlug ?? hover;
  const near = useMemo(() => {
    if (!active || !data) return null;
    const s = new Set<string>([active]);
    for (const e of data.edges) {
      if (e.source === active) s.add(e.target);
      if (e.target === active) s.add(e.source);
    }
    return s;
  }, [active, data]);

  /** 화면 좌표 → viewBox 좌표 */
  const toSvg = (clientX: number, clientY: number) => {
    const r = svgRef.current!.getBoundingClientRect();
    return { x: ((clientX - r.left) / r.width) * W, y: ((clientY - r.top) / r.height) * H };
  };
  /** viewBox 좌표 → 그래프 좌표 (확대·이동 역변환) */
  const toGraph = (sx: number, sy: number) => ({ x: (sx - view.x) / view.k, y: (sy - view.y) / view.k });

  const onWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const { x: sx, y: sy } = toSvg(e.clientX, e.clientY);
    const g = toGraph(sx, sy);
    const k = Math.min(MAX_K, Math.max(MIN_K, view.k * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
    setView({ k, x: sx - g.x * k, y: sy - g.y * k });   // 커서 아래 지점을 고정
  };

  const onDown = (e: React.MouseEvent, id: string | null) => {
    const { x: sx, y: sy } = toSvg(e.clientX, e.clientY);
    drag.current = { id, sx, sy, vx: view.x, vy: view.y };
  };
  const onMove = (e: React.MouseEvent) => {
    const d = drag.current;
    if (!d) return;
    const { x: sx, y: sy } = toSvg(e.clientX, e.clientY);
    if (d.id) {
      const g = toGraph(sx, sy);
      setMoved((m) => ({ ...m, [d.id!]: g }));
    } else {
      setView((v) => ({ ...v, x: d.vx + (sx - d.sx), y: d.vy + (sy - d.sy) }));
    }
  };
  const onUp = (e: React.MouseEvent, id?: string) => {
    const d = drag.current;
    drag.current = null;
    // 거의 움직이지 않았으면 클릭으로 본다 (드래그와 클릭 구분)
    if (id && d?.id === id) {
      const { x: sx, y: sy } = toSvg(e.clientX, e.clientY);
      if (Math.hypot(sx - d.sx, sy - d.sy) < 4) onOpen(id);
    }
  };

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!data) return null;

  const selected = active ? sim.find((n) => n.id === active) : null;
  const isolated = sim.filter((n) => n.links + n.backlinks === 0);
  const showLabels = view.k >= 0.7;

  return (
    <div className="space-y-3 p-6">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-2">문서 <b>{data.nodes.length}</b> · 연결 <b>{data.edges.length}</b></div>
        {isolated.length > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-amber-800">고립 문서 <b>{isolated.length}</b>건</div>
        )}
        <div className="ml-auto flex items-center gap-1">
          <button onClick={() => setView((v) => ({ ...v, k: Math.max(MIN_K, v.k / 1.25) }))}
                  className="h-7 w-7 rounded-md border border-slate-300 text-slate-600 hover:bg-slate-50" aria-label="축소">−</button>
          <span className="w-12 text-center text-xs tabular-nums text-slate-500">{Math.round(view.k * 100)}%</span>
          <button onClick={() => setView((v) => ({ ...v, k: Math.min(MAX_K, v.k * 1.25) }))}
                  className="h-7 w-7 rounded-md border border-slate-300 text-slate-600 hover:bg-slate-50" aria-label="확대">+</button>
          <button onClick={() => { setView({ k: 1, x: 0, y: 0 }); setMoved({}); }}
                  className="ml-1 rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50">초기화</button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {data.categories.map((c) => (
          <span key={c} className="flex items-center gap-1 text-xs text-slate-500">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color(c) }} />{c}
          </span>
        ))}
      </div>

      <p className="text-xs text-slate-400">
        원 크기는 연결 수입니다 · 노드를 클릭하면 본문이 열리고, 끌어서 옮길 수 있습니다 · 휠로 확대, 빈 곳을 끌어 이동 ·
        점선 테두리는 검색 색인에서 제외된 <code>raw/</code> 원문입니다.
      </p>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <svg
          ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="h-auto w-full touch-none select-none"
          style={{ cursor: drag.current?.id ? "grabbing" : "grab" }}
          onWheel={onWheel} onMouseDown={(e) => onDown(e, null)} onMouseMove={onMove}
          onMouseUp={() => { drag.current = null; }} onMouseLeave={() => { drag.current = null; setHover(null); }}
          role="img" aria-label={`지식 위키 링크 그래프: 문서 ${data.nodes.length}건, 연결 ${data.edges.length}개`}
        >
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
            {links.map((l, i) => {
              const a = at(l.source as SimNode), b = at(l.target as SimNode);
              const on = !near || (near.has((l.source as SimNode).id) && near.has((l.target as SimNode).id));
              return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                           stroke={on ? "#cbd5e1" : "#f1f5f9"} strokeWidth={on ? 1 : 0.6} />;
            })}
            {sim.map((n) => {
              const p = at(n);
              const on = !near || near.has(n.id);
              const isActive = active === n.id;
              return (
                <g key={n.id} transform={`translate(${p.x},${p.y})`} style={{ cursor: "pointer" }}
                   onMouseEnter={() => setHover(n.id)}
                   onMouseDown={(e) => { e.stopPropagation(); onDown(e, n.id); }}
                   onMouseUp={(e) => { e.stopPropagation(); onUp(e, n.id); }}>
                  <circle r={n.r} fill={color(n.category)}
                          fillOpacity={on ? (n.indexed ? 0.9 : 0.3) : 0.12}
                          stroke={isActive ? "#0f172a" : "#fff"}
                          strokeWidth={isActive ? 2 : 1.2}
                          strokeDasharray={n.indexed ? undefined : "3 2"} />
                  {(showLabels || isActive) && on && (
                    <text y={n.r + 11} textAnchor="middle" fontSize={11 / Math.max(1, view.k * 0.75)}
                          fill={isActive ? "#0f172a" : "#475569"} fontWeight={isActive ? 600 : 400}
                          style={{ pointerEvents: "none" }}>
                      {n.label}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </svg>
      </div>

      {selected ? (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color(selected.category) }} />
            <b className="text-slate-800">{selected.title}</b>
            <code className="ml-auto text-xs text-slate-400">{selected.id}</code>
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {selected.doc_type} · 신뢰도 {selected.confidence} · {selected.source_status}
          </div>
          <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600">
            <span>나가는 링크 <b>{selected.links}</b></span>
            <span>들어오는 링크 <b>{selected.backlinks}</b></span>
            <span>{selected.indexed ? "검색 색인 포함" : "검색 색인 제외 (원문 보관)"}</span>
            {selected.generated && <span className="text-slate-400">생성물 — 직접 수정 금지</span>}
          </div>
        </div>
      ) : (
        <p className="text-xs text-slate-400">문서에 커서를 올리거나 클릭하면 상세가 표시됩니다.</p>
      )}
    </div>
  );
}
