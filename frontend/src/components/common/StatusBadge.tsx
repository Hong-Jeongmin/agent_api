import type { RunStatus } from "../../api/types";

const STYLES: Record<RunStatus, string> = {
  success: "bg-emerald-100 text-emerald-700",
  error: "bg-rose-100 text-rose-700",
  running: "bg-blue-100 text-blue-700",
  awaiting_approval: "bg-amber-100 text-amber-700",
  rejected: "bg-slate-200 text-slate-600",
};

const LABELS: Record<RunStatus, string> = {
  success: "성공",
  error: "오류",
  running: "실행 중",
  awaiting_approval: "승인 대기",
  rejected: "거부됨",
};

export default function StatusBadge({ status }: { status: RunStatus }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>
      {LABELS[status] ?? status}
    </span>
  );
}
