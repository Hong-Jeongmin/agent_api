import { useWikiDocument } from "../../api/hooks";
import Spinner from "../common/Spinner";
import ConfidenceChip from "./ConfidenceChip";
import WikiBody from "./WikiBody";

/**
 * knowledge_wiki에 실제로 들어 있는 문서를 열어 보는 패널.
 * 지식 테이블과 지식 맵이 같은 이 패널을 띄우므로, 표에서 고른 문서와 맵에서 누른
 * 노드가 같은 화면으로 이어진다. 본문의 [[링크]]를 누르면 그 문서로 계속 이동한다.
 */
export default function DocumentPanel({
  path, onOpen, onClose, onShowInMap, onShowInTable, inMap,
}: {
  path: string;
  onOpen: (slug: string) => void;
  onClose: () => void;
  onShowInMap: () => void;
  onShowInTable: () => void;
  inMap: boolean;
}) {
  const { data: doc, isLoading, isError, error } = useWikiDocument(path);

  return (
    <aside className="flex w-[30rem] shrink-0 flex-col border-l border-slate-200 bg-white">
      <div className="flex items-start gap-2 border-b border-slate-200 px-4 py-3">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold text-slate-900">{doc?.title ?? path}</h2>
          <code className="block truncate text-xs text-slate-400">{path}</code>
        </div>
        <button onClick={onClose} className="rounded px-2 text-slate-400 hover:bg-slate-100" aria-label="닫기">×</button>
      </div>

      {isLoading && <div className="flex justify-center py-10"><Spinner /></div>}
      {isError && <p className="p-4 text-sm text-rose-600">{(error as Error)?.message}</p>}

      {doc && (
        <div className="flex-1 space-y-4 overflow-auto p-4">
          <div className="flex flex-wrap items-center gap-1.5">
            <ConfidenceChip value={doc.confidence} />
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{doc.doc_type}</span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{doc.source_status}</span>
            {doc.generated && <span className="rounded-full bg-orange-100 px-2 py-0.5 text-xs text-orange-700">생성물 · 직접 수정 금지</span>}
            {!doc.indexed && <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600">검색 색인 제외</span>}
          </div>

          <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 rounded-lg bg-slate-50 p-3 text-xs">
            <dt className="text-slate-400">분류</dt><dd className="text-slate-700">{doc.category}</dd>
            <dt className="text-slate-400">담당자</dt><dd className="text-slate-700">{doc.owner || "없음"}</dd>
            <dt className="text-slate-400">갱신</dt><dd className="text-slate-700">{doc.updated || "–"}</dd>
            <dt className="text-slate-400">검색 색인</dt>
            <dd className="text-slate-700">{doc.indexed ? `${doc.chunks} chunk` : "제외"} · {doc.size_chars.toLocaleString()}자</dd>
          </dl>

          {doc.tags.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {doc.tags.map((t) => <span key={t} className="rounded bg-blue-50 px-1.5 py-0.5 text-xs text-blue-700">#{t}</span>)}
            </div>
          )}

          {doc.issues.length > 0 && (
            <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs">
              {doc.issues.map((i, n) => (
                <li key={n} className={i.severity === "error" ? "text-rose-700" : "text-amber-800"}>
                  {i.severity === "error" ? "✕" : "!"} {i.message}
                </li>
              ))}
            </ul>
          )}

          <div className="flex gap-2">
            <button onClick={inMap ? onShowInTable : onShowInMap}
                    className="rounded-md border border-slate-300 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50">
              {inMap ? "표에서 보기" : "맵에서 보기"}
            </button>
          </div>

          <div className="border-t border-slate-100 pt-3">
            <WikiBody markdown={doc.body} onOpen={onOpen} />
          </div>

          <div className="space-y-3 border-t border-slate-100 pt-3">
            <div>
              <div className="mb-1 text-xs font-medium text-slate-500">나가는 링크 ({doc.related.length})</div>
              {doc.related.length === 0 ? <p className="text-xs text-slate-400">없음</p> : (
                <ul className="space-y-1">
                  {doc.related.map((r) => (
                    <li key={r.target}>
                      {r.slug ? (
                        <button onClick={() => onOpen(r.slug!)} className="text-left text-xs text-blue-700 hover:underline">
                          {r.title} <span className="text-slate-400">({r.slug})</span>
                        </button>
                      ) : (
                        <span className="text-xs text-rose-600">깨진 링크: {r.target}</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <div className="mb-1 text-xs font-medium text-slate-500">들어오는 링크 ({doc.backlinks.length})</div>
              {doc.backlinks.length === 0 ? (
                <p className="text-xs text-slate-400">이 문서를 인용하는 문서가 없습니다.</p>
              ) : (
                <ul className="space-y-1">
                  {doc.backlinks.map((b) => (
                    <li key={b.slug}>
                      <button onClick={() => onOpen(b.slug)} className="text-left text-xs text-blue-700 hover:underline">
                        {b.title} <span className="text-slate-400">({b.slug})</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
