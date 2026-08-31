import { useState } from "react";
import { useSubmitFeedback } from "../../api/hooks";
import type { FeedbackReason } from "../../api/types";
import { renderRichText } from "../../lib/richText";

export const FEEDBACK_REASONS: { key: FeedbackReason; label: string }[] = [
  { key: "incorrect", label: "사실이 틀림" },
  { key: "no_source", label: "출처 없음/틀림" },
  { key: "incomplete", label: "불완전" },
  { key: "irrelevant", label: "질문과 무관" },
  { key: "slow", label: "너무 느림" },
  { key: "other", label: "기타" },
];

export default function MessageBubble({
  role,
  content,
  messageId,
}: {
  role: "user" | "assistant";
  content: string;
  messageId?: string;
}) {
  const isUser = role === "user";
  const feedback = useSubmitFeedback();
  const [rated, setRated] = useState<"up" | "down" | null>(null);
  const [downOpen, setDownOpen] = useState(false);
  const [reason, setReason] = useState<FeedbackReason | null>(null);
  const [comment, setComment] = useState("");
  const [queued, setQueued] = useState(false);

  const submitDown = () => {
    if (!messageId || !reason) return;
    setRated("down");
    setDownOpen(false);
    feedback.mutate(
      { messageId, rating: "down", reason, comment },
      { onSuccess: (res) => setQueued(!!res.golden_entry_id) },
    );
  };

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-2xl rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
          isUser ? "bg-blue-600 text-white" : "bg-white text-slate-800 shadow-sm ring-1 ring-slate-200"
        }`}
      >
        {isUser ? content : renderRichText(content)}
        {!isUser && messageId && (
          <div className="mt-2 border-t border-slate-100 pt-1.5">
            <div className="flex items-center gap-1">
              <button
                disabled={!!rated}
                onClick={() => {
                  setRated("up");
                  feedback.mutate({ messageId, rating: "up" });
                }}
                className={`rounded px-1.5 py-0.5 text-xs ${rated === "up" ? "bg-emerald-100 text-emerald-700" : "text-slate-400 hover:bg-slate-100"}`}
              >
                👍
              </button>
              <button
                disabled={!!rated}
                onClick={() => setDownOpen((v) => !v)}
                className={`rounded px-1.5 py-0.5 text-xs ${rated === "down" ? "bg-rose-100 text-rose-700" : "text-slate-400 hover:bg-slate-100"}`}
              >
                👎
              </button>
              {rated === "up" && <span className="text-xs text-slate-400">감사합니다</span>}
              {rated === "down" && (
                <span className="text-xs text-slate-400">
                  {queued ? "검수 큐에 등록됨 — 전문가가 답변을 교정합니다" : "감사합니다"}
                </span>
              )}
            </div>
            {downOpen && !rated && (
              <div className="mt-2 space-y-2 rounded-lg bg-slate-50 p-2">
                <p className="text-xs text-slate-500">무엇이 문제였나요?</p>
                <div className="flex flex-wrap gap-1">
                  {FEEDBACK_REASONS.map((r) => (
                    <button
                      key={r.key}
                      onClick={() => setReason(r.key)}
                      className={`rounded-full px-2 py-0.5 text-xs ${reason === r.key ? "bg-rose-600 text-white" : "border border-slate-300 text-slate-600 hover:bg-white"}`}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>
                <input
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="(선택) 어떤 점이 틀렸는지 적어주세요"
                  className="w-full rounded-md border border-slate-300 px-2 py-1 text-xs outline-none focus:border-blue-400"
                />
                <div className="flex justify-end gap-1">
                  <button onClick={() => setDownOpen(false)} className="rounded px-2 py-0.5 text-xs text-slate-500 hover:bg-white">취소</button>
                  <button
                    disabled={!reason}
                    onClick={submitDown}
                    className="rounded bg-rose-600 px-2 py-0.5 text-xs font-medium text-white disabled:bg-slate-300"
                  >
                    제출
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
