import type { McpPackageStatus } from "../../api/types";

export const STATUS_META: Record<McpPackageStatus, { label: string; className: string }> = {
  submitted: { label: "제출됨", className: "bg-slate-100 text-slate-600" },
  validated: { label: "검증 통과", className: "bg-teal-100 text-teal-700" },
  approved: { label: "승인됨", className: "bg-blue-100 text-blue-700" },
  enabled: { label: "활성", className: "bg-emerald-100 text-emerald-700" },
  rejected: { label: "반려됨", className: "bg-slate-200 text-slate-600" },
  invalid_manifest: { label: "검증 실패 · 매니페스트", className: "bg-rose-100 text-rose-700" },
  namespace_conflict: { label: "검증 실패 · 네임스페이스 충돌", className: "bg-rose-100 text-rose-700" },
  discovery_failed: { label: "검증 실패 · 실행 불가", className: "bg-rose-100 text-rose-700" },
  invalid_schema: { label: "검증 실패 · 스키마", className: "bg-rose-100 text-rose-700" },
  contract_violation: { label: "검증 실패 · Tool 규약", className: "bg-rose-100 text-rose-700" },
  smoke_failed: { label: "검증 실패 · Smoke Test", className: "bg-rose-100 text-rose-700" },
  hash_mismatch: { label: "해시 불일치", className: "bg-rose-100 text-rose-700" },
};

export const FAILURE_STATUSES = new Set<McpPackageStatus>([
  "invalid_manifest", "namespace_conflict", "discovery_failed", "invalid_schema", "contract_violation",
  "smoke_failed", "hash_mismatch",
]);

export default function PackageStatusBadge({ status }: { status: McpPackageStatus }) {
  const meta = STATUS_META[status] ?? { label: status, className: "bg-slate-100 text-slate-600" };
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${meta.className}`}>
      {meta.label}
    </span>
  );
}
