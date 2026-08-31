import { useMemo, useState } from "react";
import { useKnowledgeGraph } from "../../api/hooks";
import type { GraphNode } from "../../api/types";
import Spinner from "../common/Spinner";

const W = 1000;
const H = 620;

const CATEGORY_COLOR: Record<string, string> = {
  concepts: "#2563eb", runbooks: "#0d9488", cases: "#c026d3",
  system_errors: "#dc2626", equipment_manuals: "#0891b2", issue_reports: "#db2777",
  test_item_ontology: "#65a30d", test_program_specs: "#ca8a04", bin_definitions: "#7c3aed",
  glossary: "#475569", golden: "#059669", raw: "#94a3b8",
};
const color = (c: string) => CATEGORY_COLOR[c] ?? "#64748b";

interface Placed extends GraphNode { x: number; y: number; r: number }

/**
 * 링크 그래프를 힘 기반으로 배치한다 — 라이브러리 없이 결정론적으로.
 * 시드가 노드 id 해시라 새로고침해도 같은 그림이 나온다(레이아웃이 매번 뒤집히면
 * "어제 본 그 문서"를 다시 찾을 수 없다).
 */
function layout(nodes: GraphNode[], edges: { source: string; target: string }[]): Placed[] {
  const idx = new Map(nodes.map((n, i) => [n.id, i]));
  const deg = new Map(nodes.map((n) => [n.id, n.links + n.backlinks]));

  const hash = (s: string) => {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  };
  const pts = nodes.map((n) => {
    const a = hash(n.id) * Math.PI * 2;
    const rad = 120 + hash(n.id + "r") * 200;
    return { x: W / 2 + Math.cos(a) * rad, y: H / 2 + Math.sin(a) * rad, vx: 0, vy: 0 };
  });

  const links = edges
    .map((e) => [idx.get(e.source), idx.get(e.target)] as [number | undefined, number | undefined])
    .filter((p): p is [number, number] => p[0] !== undefined && p[1] !== undefined);

  for (let step = 0; step < 320; step++) {
    const cool = 1 - step / 320;
    // 반발 — 모든 쌍
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        let dx = pts[i].x - pts[j].x, dy = pts[i].y - pts[j].y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 1) { dx = (i - j) * 0.5 + 0.1; dy = 0.1; d2 = 1; }
        const f = 5200 / d2;
        const d = Math.sqrt(d2);
        pts[i].vx += (dx / d) * f; pts[i].vy += (dy / d) * f;
        pts[j].vx -= (dx / d) * f; pts[j].vy -= (dy / d) * f;
      }
    }
    // 인력 — 연결된 쌍
    for (const [a, b] of links) {
      const dx = pts[b].x - pts[a].x, dy = pts[b].y - pts[a].y;
      const d = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
      const f = (d - 90) * 0.012;
      pts[a].vx += (dx / d) * f; pts[a].vy += (dy / d) * f;
      pts[b].vx -= (dx / d) * f; pts[b].vy -= (dy / d) * f;
    }
    for (const p of pts) {
      p.x += Math.max(-18, Math.min(18, p.vx)) * cool;
      p.y += Math.max(-18, Math.min(18, p.vy)) * cool;
      p.vx *= 0.82; p.vy *= 0.82;
      p.x = Math.max(40, Math.min(W - 40, p.x));
      p.y = Math.max(30, Math.min(H - 30, p.y));
    }
  }
  return nodes.map((n, i) => ({
    ...n, x: pts[i].x, y: pts[i].y,
    r: 5 + Math.min(10, (deg.get(n.id) ?? 0) * 0.9),
  }));
}

/** 문서가 어떻게 이어져 있는지 — 고립된 문서와 허브 문서가 한눈에 보인다. */
export default function KnowledgeMap() {
  const { data, isLoading } = useKnowledgeGraph();
  const [hover, setHover] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);

  const placed = useMemo(() => (data ? layout(data.nodes, data.edges) : []), [data]);
  const byId = useMemo(() => new Map(placed.map((p) => [p.id, p])), [placed]);

  const active = pinned ?? hover;
  const neighbours = useMemo(() => {
    if (!active || !data) return new Set<string>();
    const s = new Set<string>([active]);
    for (const e of data.edges) {
      if (e.source === active) s.add(e.target);
      if (e.target === active) s.add(e.source);
    }
    return s;
  }, [active, data]);

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!data) return null;

  const selected = active ? placed.find((p) => p.id === active) : null;
  const isolated = placed.filter((p) => p.links + p.backlinks === 0);

  return (
    <div className="space-y-3 p-6">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-2">문서 <b>{data.nodes.length}</b> · 연결 <b>{data.edges.length}</b></div>
        {isolated.length > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-amber-800">고립 문서 <b>{isolated.length}</b>건</div>
        )}
        <div className="ml-auto flex flex-wrap gap-2">
          {data.categories.map((c) => (
            <span key={c} className="flex items-center gap-1 text-xs text-slate-500">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color(c) }} />
              {c}
            </span>
          ))}
        </div>
      </div>

      <p className="text-xs text-slate-400">
        원 크기는 연결 수입니다. 문서를 클릭하면 그 문서와 이어진 것만 남습니다 · 점선 테두리는 검색 색인에서 제외된 <code>raw/</code> 원문입니다.
      </p>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full min-w-[720px]" role="img"
             aria-label={`지식 위키 링크 그래프: 문서 ${data.nodes.length}건, 연결 ${data.edges.length}개`}>
          {data.edges.map((e, i) => {
            const a = byId.get(e.source), b = byId.get(e.target);
            if (!a || !b) return null;
            const on = !active || (neighbours.has(e.source) && neighbours.has(e.target));
            return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                         stroke={on ? "#94a3b8" : "#e2e8f0"} strokeWidth={on ? 1 : 0.5} />;
          })}
          {placed.map((n) => {
            const on = !active || neighbours.has(n.id);
            return (
              <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)}
                 onClick={() => setPinned(pinned === n.id ? null : n.id)} style={{ cursor: "pointer" }}>
                <circle cx={n.x} cy={n.y} r={n.r} fill={color(n.category)}
                        fillOpacity={on ? (n.indexed ? 0.9 : 0.35) : 0.15}
                        stroke={n.indexed ? "#fff" : color(n.category)}
                        strokeWidth={n.indexed ? 1.5 : 1.5}
                        strokeDasharray={n.indexed ? undefined : "3 2"} />
                {(n.r > 9 || active === n.id) && on && (
                  <text x={n.x} y={n.y - n.r - 4} textAnchor="middle" fontSize="10" fill="#475569">
                    {n.title.length > 22 ? `${n.title.slice(0, 21)}…` : n.title}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      {selected ? (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color(selected.category) }} />
            <b className="text-slate-800">{selected.title}</b>
            {pinned && <button onClick={() => setPinned(null)} className="ml-auto text-xs text-slate-400 underline">선택 해제</button>}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            <code>{selected.id}</code> · {selected.doc_type} · 신뢰도 {selected.confidence} · {selected.source_status}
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
