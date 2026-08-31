import { useState } from "react";

export default function ChatInput({ disabled, onSend }: { disabled: boolean; onSend: (message: string) => void }) {
  const [value, setValue] = useState("");

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setValue("");
  };

  return (
    <div className="border-t border-slate-200 bg-white px-4 py-3">
      <div className="flex items-end gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 focus-within:border-blue-400">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          rows={1}
          placeholder="메시지를 입력하세요... (예: LOT ABC123 7월 수율 왜 떨어졌어?)"
          className="max-h-32 flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-slate-400"
        />
        <button
          onClick={submit}
          disabled={disabled || !value.trim()}
          className="rounded-lg bg-blue-600 px-3 py-1.5 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          전송
        </button>
      </div>
    </div>
  );
}
