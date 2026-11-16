import type { Run } from "../../api/types";

/**
 * 한 턴이 지금 어느 단계에 있는지 한눈에 보여준다.
 *
 * Run 카드 목록은 상세하지만 "몇 단계 중 어디인지"를 읽으려면 세어 봐야 한다.
 * 오케스트레이터 그래프가 `planner → (intent별 노드) → synthesize` 구조이므로
 * 계획 / 실행 / 종합 세 단계로 접었다. 단계는 백엔드가 따로 알려주는 값이 아니라
 * **이미 기록되는 Run 이름에서 유도**한다 — 새 필드를 추가하지 않으므로 지난 턴의
 * 기록에도 그대로 적용된다.
 */

const PLANNER_RUN = "Planner (LangGraph)";
// 종합 단계로 취급하는 Run — 답변 문장을 만드는 마지막 LLM 호출들
const SYNTH_RUNS = ["LLM 종합 해석", "Smart Report 결론 생성"];
// agentic 루프의 판단 step ("Analysis Planner · step 3")
const AGENT_STEP = /^Analysis Planner · step (\d+)$/;

export type TurnStatus = "streaming" | "awaiting_approval" | "completed" | "error";
type StageState = "pending" | "active" | "done" | "error" | "waiting";

interface Stage {
  key: string;
  label: string;
  state: StageState;
  detail?: string;
}

const isSynth = (r: Run) => SYNTH_RUNS.includes(r.name);
const isPlanner = (r: Run) => r.name === PLANNER_RUN;

export function deriveStages(runs: Run[], status: TurnStatus): Stage[] {
  const planner = runs.filter(isPlanner);
  const synth = runs.filter(isSynth);
  const work = runs.filter((r) => !isPlanner(r) && !isSynth(r));

  const failed = runs.find((r) => r.status === "error");
  const awaiting = status === "awaiting_approval" || runs.some((r) => r.status === "awaiting_approval");
  const finished = status === "completed";

  /** 이 단계 뒤에 이미 Run이 있으면 지나간 것으로 본다. */
  const stage = (mine: Run[], laterCount: number, activeWhenEmpty: boolean): StageState => {
    if (mine.some((r) => r.status === "error")) return "error";
    if (mine.length === 0) {
      if (laterCount > 0 || finished) return "done";        // 건너뛴 단계(해당 intent에 없음)
      return activeWhenEmpty && status === "streaming" ? "active" : "pending";
    }
    if (mine.some((r) => r.status === "running")) return "active";
    if (laterCount > 0 || finished) return "done";
    if (awaiting) return "waiting";
    return status === "streaming" ? "active" : "done";
  };

  // 실행 단계의 진척 — agentic 루프가 돌면 판단 횟수를, 아니면 실행한 tool/skill 수를 보여준다
  const stepNos = work
    .map((r) => AGENT_STEP.exec(r.name)?.[1])
    .filter((v): v is string => !!v)
    .map(Number);
  const workDetail = stepNos.length > 0
    ? `분석 판단 ${Math.max(...stepNos)}회 · 실행 ${work.length - stepNos.length}건`
    : work.length > 0
      ? `실행 ${work.length}건`
      : undefined;

  return [
    {
      key: "plan",
      label: "계획",
      state: stage(planner, work.length + synth.length, true),
      detail: planner.length > 0 ? planner[0].output_summary?.slice(0, 40) || undefined : undefined,
    },
    { key: "work", label: "실행", state: stage(work, synth.length, planner.length > 0), detail: workDetail },
    {
      key: "synth",
      label: "종합",
      state: failed && synth.length === 0 ? "pending" : stage(synth, 0, work.length > 0),
      detail: finished ? "답변 완료" : undefined,
    },
  ];
}

const DOT: Record<StageState, string> = {
  done: "border-emerald-500 bg-emerald-500 text-white",
  active: "border-blue-500 bg-white text-blue-600",
  waiting: "border-amber-500 bg-white text-amber-600",
  error: "border-rose-500 bg-rose-500 text-white",
  pending: "border-slate-300 bg-white text-slate-300",
};
const LABEL: Record<StageState, string> = {
  done: "text-slate-700",
  active: "text-blue-700 font-semibold",
  waiting: "text-amber-700 font-semibold",
  error: "text-rose-700 font-semibold",
  pending: "text-slate-400",
};
const MARK: Record<StageState, string> = { done: "✓", active: "", waiting: "!", error: "✕", pending: "" };

export default function TurnProgress({
  runs, status, compact = false,
}: {
  runs: Run[];
  status: TurnStatus;
  compact?: boolean;
}) {
  const stages = deriveStages(runs, status);
  const current = stages.find((s) => s.state === "active" || s.state === "waiting" || s.state === "error");
  const summary =
    status === "error" ? "오류로 중단됨"
      : status === "awaiting_approval" ? "승인 대기 중"
      : status === "completed" ? (stages.at(-1)?.detail ?? "완료")
      : current ? (current.detail ?? `${current.label} 중`)
      : "";

  return (
    <div className={compact ? "px-1 py-1.5" : "rounded-xl border border-slate-200 bg-white px-3 py-2.5"}>
      {!compact && (
        <div className="mb-2 text-xs font-semibold text-slate-500">진행 상황</div>
      )}
      <ol className="flex items-start gap-0">
        {stages.map((s, i) => (
          <li key={s.key} className={`flex items-start ${i < stages.length - 1 ? "flex-1" : ""}`}>
            <div className="flex w-16 shrink-0 flex-col items-center gap-1">
              <span
                className={`flex h-6 w-6 items-center justify-center rounded-full border-2 text-[11px] leading-none ${DOT[s.state]}`}
                aria-hidden="true"
              >
                {s.state === "active" ? (
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-500" />
                ) : (
                  MARK[s.state]
                )}
              </span>
              <span className={`text-[11px] leading-tight ${LABEL[s.state]}`}>{s.label}</span>
            </div>
            {i < stages.length - 1 && (
              <span
                className={`mt-3 h-0.5 flex-1 rounded ${
                  stages[i + 1].state === "pending" ? "bg-slate-200" : "bg-emerald-400"
                }`}
                aria-hidden="true"
              />
            )}
          </li>
        ))}
      </ol>
      {/* 상태 요약 — 이 한 줄만 읽어도 진행 상황을 알 수 있게 한다 */}
      {summary && <p className="mt-1.5 text-[11px] text-slate-500">{summary}</p>}
    </div>
  );
}
