import { API_BASE } from "./client";
import type { Run, TurnResult } from "./types";

export interface ChatStreamHandlers {
  onRun: (run: Run) => void;
  onFinal: (result: TurnResult) => void;
  onError: (message: string) => void;
}

/**
 * POST /threads/{id}/messages/stream is Server-Sent Events, but native
 * EventSource only supports GET. We parse the text/event-stream body
 * ourselves off a fetch() ReadableStream — same "event:"/"data:" framing
 * sse_starlette emits, mirroring the parser used to verify the endpoint
 * from the backend side.
 */
export async function streamChatMessage(
  threadId: string,
  message: string,
  handlers: ChatStreamHandlers,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/threads/${threadId}/messages/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
  } catch {
    handlers.onError("서버에 연결할 수 없습니다.");
    return;
  }

  if (!res.ok || !res.body) {
    handlers.onError(`요청 실패 (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventType = "";
  let dataLines: string[] = [];

  const flush = () => {
    if (!eventType || dataLines.length === 0) {
      eventType = "";
      dataLines = [];
      return;
    }
    const data = dataLines.join("\n");
    try {
      if (eventType === "run") {
        handlers.onRun(JSON.parse(data) as Run);
      } else if (eventType === "final") {
        handlers.onFinal(JSON.parse(data) as TurnResult);
      } else if (eventType === "error") {
        const parsed = JSON.parse(data) as { message?: string };
        handlers.onError(parsed.message ?? "알 수 없는 오류가 발생했습니다.");
      }
    } catch {
      // ignore malformed frames (e.g. keep-alive comments)
    }
    eventType = "";
    dataLines = [];
  };

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    // sse_starlette's DEFAULT_SEPARATOR is "\r\n" — normalize to "\n" before
    // splitting, otherwise the blank line between frames survives as a lone
    // "\r" and never matches the empty-string check below, so flush() never
    // fires and every event gets silently absorbed into one final blob.
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line.trim() === "") {
        flush();
      } else if (line.startsWith("event:")) {
        eventType = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
  }
  flush();
}
