import type { Location } from "../../api/types";

// dataviz skill: part-to-whole -> stacked bar, not a donut. Fixed categorical
// order (never cycled), validated 3-slot palette (blue/orange/aqua clear all
// CVD/normal-vision floors as a set — see references/palette.md).
const ORDER: Location[] = ["HUB", "LOCAL", "REMOTE"];
const COLOR: Record<Location, string> = { HUB: "#2a78d6", LOCAL: "#eb6834", REMOTE: "#1baf7a" };

export default function LocationRatioBar({ ratios }: { ratios: Partial<Record<Location, number>> }) {
  const segments = ORDER.map((loc) => ({ loc, pct: ratios[loc] ?? 0 })).filter((s) => s.pct > 0);
  const total = segments.reduce((sum, s) => sum + s.pct, 0);

  if (total === 0) {
    return <p className="text-sm text-slate-400">아직 집계된 실행이 없습니다.</p>;
  }

  return (
    <div>
      <div className="flex h-6 w-full overflow-hidden rounded-full" style={{ gap: "2px", background: "#fcfcfb" }}>
        {segments.map((s) => (
          <div
            key={s.loc}
            style={{ width: `${(s.pct / total) * 100}%`, backgroundColor: COLOR[s.loc] }}
            className="h-full first:rounded-l-full last:rounded-r-full"
            title={`${s.loc}: ${s.pct}%`}
          />
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5">
        {segments.map((s) => (
          <div key={s.loc} className="flex items-center gap-1.5 text-sm">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: COLOR[s.loc] }} />
            <span className="text-slate-600">{s.loc}</span>
            <span className="font-semibold text-slate-800">{s.pct}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}
