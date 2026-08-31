import { useState } from "react";
import type { HitlPayload } from "../../api/types";
import RiskBadge from "../common/RiskBadge";

export default function HitlInlineCard({
  payload,
  onResolve,
}: {
  payload: HitlPayload;
  onResolve: (approved: boolean) => void;
}) {
  const [resolved, setResolved] = useState<"approved" | "rejected" | null>(null);

  const handle = (approved: boolean) => {
    setResolved(approved ? "approved" : "rejected");
    onResolve(approved);
  };

  return (
    <div className="max-w-2xl overflow-hidden rounded-xl border border-amber-300 bg-amber-50 shadow-sm">
      <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-100/60 px-4 py-2">
        <span>⚠️</span>
        <span className="text-sm font-semibold text-amber-900">Agent가 다음 도구 실행을 요청했습니다</span>
      </div>
      <div className="space-y-2 px-4 py-3">
        <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{payload.sql_preview}</pre>
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span>실행 위치: <strong>{payload.location}</strong></span>
          <RiskBadge level={payload.risk_level} />
        </div>
        {payload.reason && <p className="text-xs text-amber-800">{payload.reason}</p>}
      </div>
      <div className="flex justify-end gap-2 border-t border-amber-200 px-4 py-2">
        {resolved ? (
          <span className={`text-sm font-medium ${resolved === "approved" ? "text-emerald-700" : "text-rose-700"}`}>
            {resolved === "approved" ? "승인되어 실행되었습니다" : "거부되었습니다"}
          </span>
        ) : (
          <>
            <button
              onClick={() => handle(false)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              거부
            </button>
            <button
              onClick={() => handle(true)}
              className="rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
            >
              실행 승인
            </button>
          </>
        )}
      </div>
    </div>
  );
}
