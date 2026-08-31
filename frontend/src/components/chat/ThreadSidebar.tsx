import { useCreateThread, useThreads } from "../../api/hooks";
import { formatDateTime } from "../../lib/format";
import Spinner from "../common/Spinner";

export default function ThreadSidebar({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const { data: threads, isLoading } = useThreads();
  const createThread = useCreateThread();

  const handleCreate = () => {
    const title = window.prompt("새 세션 이름", "새 분석 세션") ?? "새 분석 세션";
    createThread.mutate(title, {
      onSuccess: (thread) => onSelect(thread.id),
    });
  };

  return (
    <div className="flex h-full w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center justify-between px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-700">Threads</h2>
        <button
          onClick={handleCreate}
          className="rounded-md bg-blue-600 px-2 py-1 text-xs font-medium text-white hover:bg-blue-700"
        >
          + 새 세션
        </button>
      </div>
      <div className="flex-1 space-y-1 overflow-auto px-2 pb-3">
        {isLoading && (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        )}
        {threads?.map((t) => (
          <button
            key={t.id}
            onClick={() => onSelect(t.id)}
            className={`block w-full rounded-lg px-3 py-2 text-left text-sm transition-colors ${
              selectedId === t.id ? "bg-blue-50 text-blue-700" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <div className="truncate font-medium">{t.title}</div>
            <div className="text-xs text-slate-400">{formatDateTime(t.created_at)}</div>
          </button>
        ))}
        {threads?.length === 0 && !isLoading && (
          <p className="px-3 py-4 text-center text-xs text-slate-400">세션이 없습니다. 새 세션을 만들어보세요.</p>
        )}
      </div>
    </div>
  );
}
