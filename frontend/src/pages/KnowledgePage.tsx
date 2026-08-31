import { useState } from "react";
import { useCreateDraft, useDrafts } from "../api/hooks";
import type { DraftStatus, KnowledgeDraft } from "../api/types";
import PageShell from "../components/layout/PageShell";
import Spinner from "../components/common/Spinner";
import ConfidenceChip from "../components/knowledge/ConfidenceChip";
import DraftEditor from "../components/knowledge/DraftEditor";
import KnowledgeMap from "../components/knowledge/KnowledgeMap";
import KnowledgeTable from "../components/knowledge/KnowledgeTable";
import { GapsPanel } from "../components/quality/KnowledgeOpsPanel";
import { formatDateTime } from "../lib/format";

type TabKey = DraftStatus | "table" | "map" | "gaps";

const TABS: { key: TabKey; label: string }[] = [
  { key: "draft", label: "작성 중" },
  { key: "submitted", label: "승인 대기" },
  { key: "published", label: "반영 완료" },
  { key: "rejected", label: "반려" },
  { key: "table", label: "지식 테이블" },
  { key: "map", label: "지식 맵" },
  // Feedback 화면에서 옮겨왔다 — "무슨 문서를 써야 하는가"는 초안 작성 옆에 있어야 한다
  { key: "gaps", label: "지식 공백" },
];
const DRAFT_TABS: TabKey[] = ["draft", "submitted", "published", "rejected"];

const STATUS_HINT: Record<DraftStatus, string> = {
  draft: "ENGR가 작성 중입니다. 형식 검증을 통과해야 승인 요청할 수 있습니다.",
  submitted: "관리자 승인을 기다립니다. 승인하면 그 자리에서 위키에 기록되고 챗봇이 검색합니다.",
  published: "위키에 반영되어 답변 근거로 쓰이고 있습니다.",
  rejected: "반려된 초안입니다. 사유를 반영해 다시 제출할 수 있습니다.",
};

function DraftRow({ draft, active, onClick }: { draft: KnowledgeDraft; active: boolean; onClick: () => void }) {
  return (
    <button onClick={onClick}
            className={`block w-full rounded-lg border p-3 text-left ${active ? "border-blue-400 bg-blue-50" : "border-slate-200 hover:bg-slate-50"}`}>
      <div className="flex items-start gap-2">
        <span className="mt-0.5 text-xs">{draft.origin === "feedback" ? "💬" : "✍️"}</span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium text-slate-800">{draft.title || "(제목 없음)"}</div>
          <div className="mt-1 flex flex-wrap items-center gap-1 text-xs text-slate-400">
            <span>{draft.category}</span>
            <span>· {draft.doc_type}</span>
            {draft.author && <span>· {draft.author}</span>}
            <span>· {formatDateTime(draft.updated_at)}</span>
          </div>
        </div>
        <ConfidenceChip value={draft.confidence} compact />
      </div>
    </button>
  );
}

/**
 * 지식 등록 화면. ENGR가 초안을 쓰고 관리자가 승인해야 챗봇이 볼 수 있다 —
 * 승인 전 초안은 위키 파일로 존재하지 않으므로 검색 자체가 불가능하다.
 */
export default function KnowledgePage() {
  const [tab, setTab] = useState<TabKey>("submitted");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [origin, setOrigin] = useState<"" | "manual" | "feedback">("");
  const isDraftTab = DRAFT_TABS.includes(tab);
  const { data: all, isLoading } = useDrafts(isDraftTab ? (tab as DraftStatus) : undefined);
  const create = useCreateDraft();

  const drafts = origin ? all?.filter((d) => d.origin === origin) : all;
  const selected = drafts?.find((d) => d.id === selectedId) ?? drafts?.[0] ?? null;

  const newDraft = () =>
    create.mutate(
      { title: "", category: "concepts", doc_type: "concept", source_status: "compiled-research",
        confidence: "medium", tags: "", sources: "", related: "", body: "", author: "" },
      { onSuccess: (d) => { setTab("draft"); setSelectedId(d.id); } },
    );

  return (
    <PageShell
      title="Knowledge"
      subtitle="ENGR 초안 → 관리자 승인 → 위키 기록 + 재색인 · 승인된 지식만 챗봇이 인용합니다"
      actions={
        <div className="flex flex-wrap gap-1">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => { setTab(t.key); setSelectedId(null); }}
                    className={`rounded-md px-3 py-1.5 text-sm font-medium ${tab === t.key ? "bg-blue-600 text-white" : "border border-slate-300 text-slate-600"}`}>
              {t.label}
            </button>
          ))}
          <button onClick={newDraft} disabled={create.isPending}
                  className="ml-2 rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700 disabled:bg-slate-300">
            + 새 지식
          </button>
        </div>
      }
    >
      {tab === "table" ? <KnowledgeTable />
        : tab === "map" ? <KnowledgeMap />
        : tab === "gaps" ? <div className="h-full overflow-auto"><GapsPanel /></div>
        : (
          <div className="flex h-full">
            <div className="w-80 shrink-0 overflow-auto border-r border-slate-200 bg-white p-3">
              <p className="mb-2 rounded-lg bg-slate-50 p-2 text-xs text-slate-500">{STATUS_HINT[tab as DraftStatus]}</p>
              <div className="mb-2 flex gap-1">
                {([["", "전체"], ["manual", "✍️ 직접"], ["feedback", "💬 피드백"]] as const).map(([k, label]) => (
                  <button key={k} onClick={() => { setOrigin(k); setSelectedId(null); }}
                          className={`flex-1 rounded-md px-2 py-1 text-xs ${origin === k ? "bg-slate-800 text-white" : "border border-slate-200 text-slate-500"}`}>
                    {label}{k && all ? ` ${all.filter((d) => d.origin === k).length}` : ""}
                  </button>
                ))}
              </div>
              {isLoading && <div className="flex justify-center py-6"><Spinner /></div>}
              {drafts?.length === 0 && <p className="py-6 text-center text-xs text-slate-400">항목이 없습니다.</p>}
              <div className="space-y-2">
                {drafts?.map((d) => (
                  <DraftRow key={d.id} draft={d} active={selected?.id === d.id} onClick={() => setSelectedId(d.id)} />
                ))}
              </div>
            </div>
            {selected ? (
              // 상태가 바뀌면 그 탭으로 따라가 방금 처리한 항목을 계속 보게 한다
              <DraftEditor draft={selected} onMoved={(s) => { setTab(s); setSelectedId(selected.id); }} />
            ) : (
              <div className="flex flex-1 items-center justify-center text-sm text-slate-400">
                좌측에서 항목을 선택하거나 <b className="mx-1">+ 새 지식</b>으로 시작하세요.
              </div>
            )}
          </div>
        )}
    </PageShell>
  );
}
