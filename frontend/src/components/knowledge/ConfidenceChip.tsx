import type { Confidence } from "../../api/types";

const STYLE: Record<Confidence, { label: string; cls: string }> = {
  high: { label: "신뢰도 높음", cls: "bg-emerald-100 text-emerald-800" },
  medium: { label: "신뢰도 중간", cls: "bg-amber-100 text-amber-800" },
  low: { label: "신뢰도 낮음", cls: "bg-slate-100 text-slate-600" },
};

/** 신뢰도는 답변이 이 문서에 얼마나 기대는지를 정하므로, 목록에서도 색으로 읽혀야 한다. */
export default function ConfidenceChip({ value, compact = false }: { value: Confidence; compact?: boolean }) {
  const s = STYLE[value] ?? STYLE.low;
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${s.cls}`}>
      {compact ? value : s.label}
    </span>
  );
}
