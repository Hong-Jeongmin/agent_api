import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { useAnalyzeCsv, useCreateThread, useMessages, useThreads } from "../api/hooks";
import { apiPost } from "../api/client";
import { streamChatMessage } from "../api/chatStream";
import type { Artifact, HitlPayload, Run, TurnResult } from "../api/types";
import { TOOL_BY_KEY, type ToolKey } from "../lib/tools";
import ThreadSidebar from "../components/chat/ThreadSidebar";
import MessageBubble from "../components/chat/MessageBubble";
import ToolRunCard from "../components/chat/ToolRunCard";
import HitlInlineCard from "../components/chat/HitlInlineCard";
import ChatInput from "../components/chat/ChatInput";
import ToolComposer from "../components/chat/ToolComposer";
import ArtifactPreviewList from "../components/chat/ArtifactPreviewCard";
import RightPanel from "../components/chat/RightPanel";
import Spinner from "../components/common/Spinner";

interface InFlightTurn {
  userText: string;
  runs: Run[];
  status: "streaming" | "awaiting_approval" | "completed" | "error";
  answer?: string;
  approvalId?: string;
  payload?: HitlPayload;
  errorMessage?: string;
}

export default function ChatPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { data: threads } = useThreads();
  const createThread = useCreateThread();
  const analyzeCsv = useAnalyzeCsv();
  const [threadId, setThreadId] = useState<string | null>(null);
  const { data: messages } = useMessages(threadId);
  const [turn, setTurn] = useState<InFlightTurn | null>(null);
  // Artifacts of the most recent completed turn, kept inline after the turn's
  // bubbles are replaced by the persisted messages — cleared on the next send.
  const [lastArtifacts, setLastArtifacts] = useState<Artifact[]>([]);
  const [activeTool, setActiveTool] = useState<ToolKey | null>(
    () => ((location.state as { tool?: ToolKey } | null)?.tool ?? null),
  );
  const qc = useQueryClient();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if ((location.state as { tool?: ToolKey } | null)?.tool) {
      navigate(".", { replace: true, state: null });
    }
  }, [location.state, navigate]);

  useEffect(() => {
    if (!threadId && threads && threads.length > 0) setThreadId(threads[0].id);
  }, [threads, threadId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, turn, lastArtifacts]);

  const refreshThreadData = (id: string) =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["messages", id] }),
      qc.invalidateQueries({ queryKey: ["runs", id] }),
      qc.invalidateQueries({ queryKey: ["artifacts", id] }),
      qc.invalidateQueries({ queryKey: ["hitl-pending"] }),
    ]);

  const busy = turn?.status === "streaming" || turn?.status === "awaiting_approval";

  /** Ensures a thread exists (auto-creating one named after the active tool),
   *  then hands its id to `fn`. */
  const withThread = (fn: (id: string) => void) => {
    if (threadId) return fn(threadId);
    const title = activeTool ? `${TOOL_BY_KEY[activeTool].title} 세션` : "새 분석 세션";
    createThread.mutate(title, {
      onSuccess: (t) => {
        setThreadId(t.id);
        fn(t.id);
      },
    });
  };

  const sendCommand = (id: string, text: string) => {
    setLastArtifacts([]);
    setTurn({ userText: text, runs: [], status: "streaming" });
    streamChatMessage(id, text, {
      onRun: (run) => setTurn((prev) => (prev ? { ...prev, runs: [...prev.runs, run] } : prev)),
      onFinal: async (result: TurnResult) => {
        if (result.status === "completed") {
          setTurn((prev) => (prev ? { ...prev, status: "completed", answer: result.answer } : prev));
          await refreshThreadData(id);
          setLastArtifacts(result.artifacts ?? []);
          setTurn(null);
        } else {
          setTurn((prev) =>
            prev ? { ...prev, status: "awaiting_approval", approvalId: result.approval_id, payload: result.payload } : prev,
          );
          qc.invalidateQueries({ queryKey: ["hitl-pending"] });
        }
      },
      onError: (message) => setTurn((prev) => (prev ? { ...prev, status: "error", errorMessage: message } : prev)),
    });
  };

  const handleSend = (text: string) => withThread((id) => sendCommand(id, text));

  const handleUploadCsv = (file: File) =>
    withThread((id) => {
      setLastArtifacts([]);
      setTurn({ userText: `[Test Data Analysis] ${file.name} 업로드 분석`, runs: [], status: "streaming" });
      analyzeCsv.mutate(
        { file, threadId: id },
        {
          onSuccess: async (result) => {
            await refreshThreadData(id);
            setLastArtifacts(result.artifacts);
            setTurn(null);
          },
          onError: (err) =>
            setTurn((prev) => (prev ? { ...prev, status: "error", errorMessage: err.message } : prev)),
        },
      );
    });

  const handleResolveHitl = async (approved: boolean) => {
    if (!turn?.approvalId || !threadId) return;
    try {
      const result = await apiPost<TurnResult>(`/hitl/${turn.approvalId}/resolve`, { approved });
      if (result.status === "completed") {
        setTurn((prev) => (prev ? { ...prev, status: "completed", answer: result.answer } : prev));
      }
      await refreshThreadData(threadId);
      setTurn(null);
    } catch {
      setTurn((prev) => (prev ? { ...prev, status: "error", errorMessage: "승인 처리 중 오류가 발생했습니다." } : prev));
    }
  };

  const handleSelectThread = (id: string) => {
    setThreadId(id);
    setLastArtifacts([]);
  };

  return (
    <div className="flex h-full">
      <ThreadSidebar selectedId={threadId} onSelect={handleSelectThread} />
      <div className="flex min-w-0 flex-1 flex-col">
        {!threadId && !activeTool ? (
          <div className="flex flex-1 items-center justify-center text-sm text-slate-400">
            좌측에서 세션을 선택하거나 새로 만들어주세요.
          </div>
        ) : (
          <>
            <div className="flex-1 space-y-3 overflow-auto px-6 py-4">
              {messages?.map((m) => (
                <MessageBubble key={m.id} role={m.role} content={m.content} messageId={m.role === "assistant" ? m.id : undefined} />
              ))}
              {!turn && lastArtifacts.length > 0 && <ArtifactPreviewList artifacts={lastArtifacts} />}
              {turn && (
                <>
                  <MessageBubble role="user" content={turn.userText} />
                  {turn.status === "streaming" && turn.runs.length === 0 && (
                    <div className="flex max-w-2xl items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm text-slate-500 shadow-sm ring-1 ring-slate-200">
                      <Spinner />
                      요청을 분석하고 있습니다...
                    </div>
                  )}
                  {turn.runs.map((run) => (
                    <ToolRunCard key={run.id} run={run} />
                  ))}
                  {turn.status === "streaming" && turn.runs.length > 0 && (
                    <div className="flex max-w-2xl items-center gap-2 px-1 text-xs text-slate-400">
                      <Spinner className="h-3 w-3" />
                      계속 진행 중...
                    </div>
                  )}
                  {turn.status === "awaiting_approval" && turn.payload && (
                    <HitlInlineCard payload={turn.payload} onResolve={handleResolveHitl} />
                  )}
                  {turn.status === "completed" && turn.answer && <MessageBubble role="assistant" content={turn.answer} />}
                  {turn.status === "error" && (
                    <div className="max-w-2xl rounded-xl bg-rose-50 px-4 py-2.5 text-sm text-rose-700 ring-1 ring-rose-200">
                      {turn.errorMessage}
                    </div>
                  )}
                </>
              )}
              <div ref={bottomRef} />
            </div>
            {activeTool && (
              <ToolComposer
                tool={activeTool}
                disabled={!!busy}
                onSend={handleSend}
                onUploadCsv={handleUploadCsv}
                onDismiss={() => setActiveTool(null)}
              />
            )}
            <ChatInput disabled={!!busy} onSend={handleSend} />
          </>
        )}
      </div>
      {threadId && <RightPanel threadId={threadId} />}
    </div>
  );
}
