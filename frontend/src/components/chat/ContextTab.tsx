import { useState } from "react";
import { useArtifacts, useRuns } from "../../api/hooks";
import Spinner from "../common/Spinner";

const CATEGORY_LABEL: Record<string, string> = {
  system_errors: "테스트 전산 에러",
  test_item_ontology: "Test Item Ontology",
  equipment_manuals: "장비 매뉴얼",
  issue_reports: "8D 이슈 리포트",
  bin_definitions: "Bin 정의서",
  test_program_specs: "Test Program Spec",
  glossary: "용어집",
  golden: "전문가 검증 답변",
};

interface KnowledgePreview {
  source?: string;
  category?: string;
  excerpt?: string;
}

/** What the bot consulted for the latest answer — as knowledge *categories*
 *  (click a chip for the document names). Excerpts were removed: the answer
 *  already cites its 참고 문서, and users don't need raw chunk text. Token
 *  usage is developer information and only shows in developer mode. */
export default function ContextTab({ threadId, devMode = false }: { threadId: string; devMode?: boolean }) {
  const { data: runs, isLoading: runsLoading } = useRuns(threadId);
  const { data: artifacts, isLoading: artifactsLoading } = useArtifacts(threadId);
  const [open, setOpen] = useState<string | null>(null);

  if (runsLoading || artifactsLoading) return <div className="flex justify-center py-6"><Spinner /></div>;

  const lastTurnId = runs && runs.length > 0 ? runs[runs.length - 1].turn_id : null;
  const lastTurnRuns = runs?.filter((r) => r.turn_id === lastTurnId) ?? [];
  const tokensThisTurn = lastTurnRuns.reduce((sum, r) => sum + (r.tokens_used ?? 0), 0);
  const lastTurnRunIds = new Set(lastTurnRuns.map((r) => r.id));
  const knowledgeThisTurn = (artifacts ?? []).filter((a) => a.created_by_name === "knowledge.search" && lastTurnRunIds.has(a.run_id));

  // group the retrieved chunks by category → unique document names
  const byCategory = new Map<string, Set<string>>();
  for (const a of knowledgeThisTurn) {
    for (const p of a.preview as KnowledgePreview[]) {
      const cat = p.category || "glossary";
      if (!byCategory.has(cat)) byCategory.set(cat, new Set());
      if (p.source) byCategory.get(cat)!.add(p.source);
    }
  }
  const categories = [...byCategory.entries()].sort((a, b) => b[1].size - a[1].size);
  // served straight from an expert-verified golden answer (no retrieval happened)
  const servedVerified = lastTurnRuns.some((r) => r.name === "golden.lookup" && r.output_summary.includes("matched"));
  const analysisTurn = lastTurnRuns.some((r) => r.kind === "skill");

  return (
    <div className="space-y-4 p-3">
      <div>
        <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-400 uppercase">이번 답변이 참고한 지식</h3>
        {lastTurnRuns.length === 0 && <p className="text-xs text-slate-400">아직 실행된 턴이 없습니다.</p>}
        {servedVerified && (
          <span className="mb-2 inline-block rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs text-emerald-700">
            ✓ 도메인 전문가 검증 답변으로 응답 (검색 생략)
          </span>
        )}
        {lastTurnRuns.length > 0 && categories.length === 0 && !servedVerified && (
          <p className="text-xs text-slate-400">
            {analysisTurn ? "이번 답변은 지식 검색 없이 데이터 분석 결과로 작성되었습니다." : "이번 답변에 참고한 지식 문서가 없습니다."}
          </p>
        )}
        <div className="flex flex-wrap gap-1.5">
          {categories.map(([cat, docs]) => (
            <button
              key={cat}
              onClick={() => setOpen(open === cat ? null : cat)}
              className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                open === cat ? "border-blue-400 bg-blue-50 text-blue-700" : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
              }`}
            >
              {CATEGORY_LABEL[cat] ?? cat} <span className="text-slate-400">{docs.size}</span>
            </button>
          ))}
        </div>
        {open && byCategory.get(open) && (
          <ul className="mt-2 space-y-1">
            {[...byCategory.get(open)!].map((src) => (
              <li key={src} className="truncate rounded-md bg-white px-2 py-1 text-xs text-slate-600 ring-1 ring-slate-200" title={src}>
                {src.split("/").pop()?.replace(/\.md$/, "")}
              </li>
            ))}
          </ul>
        )}
      </div>
      {devMode && lastTurnRuns.length > 0 && (
        <div>
          <h3 className="mb-1 text-xs font-semibold tracking-wide text-slate-400 uppercase">이번 턴 사용 토큰 (개발자)</h3>
          <p className="text-sm text-slate-700">{tokensThisTurn.toLocaleString()} tokens · {lastTurnRuns.length} runs</p>
        </div>
      )}
    </div>
  );
}
