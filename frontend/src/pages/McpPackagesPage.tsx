import { useState } from "react";
import { useMcpPackages } from "../api/hooks";
import PageShell from "../components/layout/PageShell";
import PackageDetailPanel from "../components/mcp/PackageDetailPanel";
import PackageList from "../components/mcp/PackageList";
import PackageSubmitPanel from "../components/mcp/PackageSubmitPanel";

export default function McpPackagesPage() {
  const { data: packages } = useMcpPackages();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<"detail" | "submit">("submit");

  return (
    <PageShell
      title="MCP Package"
      subtitle="개발자가 MCP 서버 패키지를 제출하고, 관리자가 검증 결과를 보고 승인·활성화합니다"
    >
      <div className="flex h-full">
        <div className="w-72 shrink-0 overflow-auto border-r border-slate-200 p-4">
          <PackageList
            packages={packages}
            selectedId={mode === "detail" ? selectedId : null}
            onSelect={(id) => {
              setSelectedId(id);
              setMode("detail");
            }}
            onNew={() => setMode("submit")}
          />
        </div>
        {mode === "submit" && (
          <PackageSubmitPanel
            onSubmitted={(pkg) => {
              setSelectedId(pkg.id);
              setMode("detail");
            }}
          />
        )}
        {mode === "detail" && selectedId && <PackageDetailPanel packageId={selectedId} />}
        {mode === "detail" && !selectedId && (
          <div className="flex flex-1 items-center justify-center text-sm text-slate-400">왼쪽에서 패키지를 선택하세요.</div>
        )}
      </div>
    </PageShell>
  );
}
