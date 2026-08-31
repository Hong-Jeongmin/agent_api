import type { Location } from "../../api/types";

const STYLES: Record<Location, string> = {
  HUB: "bg-purple-100 text-purple-700 ring-purple-600/20",
  LOCAL: "bg-blue-100 text-blue-700 ring-blue-600/20",
  REMOTE: "bg-amber-100 text-amber-700 ring-amber-600/20",
};

export default function LocationBadge({ location }: { location: Location | string }) {
  const style = STYLES[location as Location] ?? "bg-slate-100 text-slate-600 ring-slate-500/20";
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${style}`}>
      {location}
    </span>
  );
}
