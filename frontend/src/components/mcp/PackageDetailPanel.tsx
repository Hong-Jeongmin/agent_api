import { useState } from "react";
import {
  useApproveMcpPackage,
  useDisableMcpPackage,
  useEnableMcpPackage,
  useMcpPackage,
  useRejectMcpPackage,
  useRevalidateMcpPackage,
} from "../../api/hooks";
import { formatDateTime } from "../../lib/format";
import Spinner from "../common/Spinner";
import PackageStatusBadge, { FAILURE_STATUSES } from "./PackageStatusBadge";

export default function PackageDetailPanel({ packageId }: { packageId: string }) {
  const { data: pkg, isLoading } = useMcpPackage(packageId);
  const approve = useApproveMcpPackage();
  const reject = useRejectMcpPackage();
  const enable = useEnableMcpPackage();
  const disable = useDisableMcpPackage();
  const revalidate = useRevalidateMcpPackage();
  const [showReject, setShowReject] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [approverName, setApproverName] = useState("");

  if (isLoading) return <div className="flex flex-1 justify-center py-10"><Spinner /></div>;
  if (!pkg) return null;

  const canApprove = pkg.status === "validated";
  const canReject = pkg.status === "submitted" || pkg.status === "validated" || FAILURE_STATUSES.has(pkg.status);
  const canEnable = pkg.status === "approved";
  const canDisable = pkg.status === "enabled";

  return (
    <div className="flex-1 overflow-auto p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            {pkg.server_id} <span className="text-sm font-normal text-slate-400">v{pkg.version}</span>
          </h2>
          <p className="mt-1 text-sm text-slate-500">{pkg.description || "설명 없음"}</p>
        </div>
        <PackageStatusBadge status={pkg.status} />
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-3 text-xs text-slate-500 sm:grid-cols-5">
        <div><dt className="text-slate-400">카테고리</dt><dd className="font-medium text-slate-700">{pkg.domain_category || "—"}</dd></div>
        <div><dt className="text-slate-400">네임스페이스</dt><dd className="font-medium text-slate-700">{pkg.namespace}</dd></div>
        <div><dt className="text-slate-400">제출자</dt><dd className="font-medium text-slate-700">{pkg.owner || "—"}</dd></div>
        <div><dt className="text-slate-400">권한 등급</dt><dd className="font-medium text-slate-700">{pkg.permission_class}</dd></div>
        <div><dt className="text-slate-400">제출 시각</dt><dd className="font-medium text-slate-700">{formatDateTime(pkg.submitted_at)}</dd></div>
      </dl>
      {pkg.sha256 && <p className="mt-2 break-all font-mono text-[11px] text-slate-400">sha256: {pkg.sha256}</p>}
      {pkg.approved_by && (
        <p className="mt-1 text-xs text-slate-500">
          승인자: {pkg.approved_by}{pkg.approved_at && ` (${formatDateTime(pkg.approved_at)})`}
        </p>
      )}
      {pkg.reject_reason && <p className="mt-1 text-xs text-rose-600">반려 사유: {pkg.reject_reason}</p>}

      <div className="mt-5 flex flex-wrap items-center gap-2">
        <button
          onClick={() => revalidate.mutate(packageId)}
          disabled={revalidate.isPending}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          재검증
        </button>
        {canApprove && (
          <>
            <input
              value={approverName}
              onChange={(e) => setApproverName(e.target.value)}
              placeholder="승인자 이름"
              className="w-28 rounded-md border border-slate-300 px-2 py-1.5 text-xs"
            />
            <button
              onClick={() => approve.mutate({ packageId, approvedBy: approverName })}
              disabled={approve.isPending}
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              승인
            </button>
          </>
        )}
        {canEnable && (
          <button
            onClick={() => enable.mutate(packageId)}
            disabled={enable.isPending}
            className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            title="같은 server_id의 다른 활성 버전은 자동으로 '승인됨' 상태로 내려갑니다"
          >
            활성화
          </button>
        )}
        {canDisable && (
          <button
            onClick={() => disable.mutate(packageId)}
            disabled={disable.isPending}
            className="rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
          >
            비활성화 (즉시 중단)
          </button>
        )}
        {canReject && (
          <button
            onClick={() => setShowReject((v) => !v)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            반려
          </button>
        )}
      </div>

      {showReject && canReject && (
        <div className="mt-3 flex gap-2">
          <input
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="반려 사유"
            className="flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs"
          />
          <button
            onClick={() => {
              reject.mutate({ packageId, reason: rejectReason });
              setShowReject(false);
              setRejectReason("");
            }}
            className="rounded-md bg-slate-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            반려 확정
          </button>
        </div>
      )}
      {canEnable && (
        <p className="mt-2 text-[11px] text-slate-400">
          활성화는 이 패키지의 tool을 GET /mcp/tools·에이전트 분석 루프에 즉시 노출합니다(코드 수정 없음).
        </p>
      )}

      {pkg.declared_tools?.length > 0 && (
        <>
          <h3 className="mb-2 mt-6 text-sm font-semibold text-slate-700">폼에서 선언한 Tool ({pkg.declared_tools.length})</h3>
          <ul className="space-y-1 text-xs text-slate-600">
            {pkg.declared_tools.map((t) => (
              <li key={t.name} className="rounded border border-slate-100 bg-slate-50 px-2 py-1">
                <code className="font-mono text-slate-800">{t.name}</code>
                <span className="text-slate-400"> ({t.params.map((p) => p.name).join(", ")})</span>
                {t.finding_key && <span className="ml-2 text-slate-400">→ {t.finding_key}</span>}
                <div className="text-slate-500">{t.description}</div>
              </li>
            ))}
          </ul>
        </>
      )}

      <h3 className="mb-2 mt-6 text-sm font-semibold text-slate-700">발견된 Tool ({pkg.discovered_tools.length})</h3>
      {pkg.discovered_tools.length === 0 ? (
        <p className="text-sm text-slate-400">발견된 tool이 없습니다.</p>
      ) : (
        <div className="space-y-2">
          {pkg.discovered_tools.map((t) => (
            <div key={t.name} className="rounded-lg border border-slate-200 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-sm font-medium text-slate-800">{t.name}</span>
                <span className="truncate font-mono text-xs text-slate-400">{t.llm_name}</span>
              </div>
              <p className="mt-1 text-xs text-slate-500">{t.description}</p>
              <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-2 text-[11px] text-slate-100">
                {JSON.stringify(t.input_schema, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}

      <h3 className="mb-2 mt-6 text-sm font-semibold text-slate-700">검증 로그</h3>
      <pre className="overflow-x-auto whitespace-pre-wrap rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
        {pkg.validation_log || "(없음)"}
      </pre>
    </div>
  );
}
