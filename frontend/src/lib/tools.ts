export type ToolKey = "gather" | "analyze" | "report" | "chip" | "compare";

export interface ToolDef {
  key: ToolKey;
  icon: string;
  title: string;
  description: string;
  /** Which executor agents (Agent 화면) carry out this workflow — a workflow
   *  is a user-facing task; an agent is the tool-binding boundary that runs it. */
  agents: string[];
}

/** Workflow tiles shown on /tools. Selecting one opens the ToolComposer in
 *  /chat — execution always happens through the chat turn, never here. */
export const TOOLS: ToolDef[] = [
  { key: "gather", icon: "📥", title: "Test Data Gathering", description: "특정 LOT 또는 날짜 범위의 test data 수집/다운로드", agents: ["Test Data Analysis Agent"] },
  { key: "analyze", icon: "📊", title: "Test Data Analysis", description: "기존 LOT 또는 업로드한 CSV 데이터 분석", agents: ["Test Data Analysis Agent"] },
  { key: "report", icon: "📝", title: "Smart Report Generation", description: "LOT 분석 결과 기반 리포트 생성", agents: ["Test Data Analysis Agent", "Smart Report Agent"] },
  { key: "chip", icon: "🔍", title: "Fail Chip Analysis", description: "불량 chip 지정 → 수집→분석→리포트 자동 실행", agents: ["Test Data Analysis Agent", "Smart Report Agent"] },
  { key: "compare", icon: "⚖️", title: "Lot Comparison", description: "두 LOT의 Bin 비율 차이 비교", agents: ["Test Data Analysis Agent"] },
];

export const TOOL_BY_KEY: Record<ToolKey, ToolDef> = Object.fromEntries(TOOLS.map((t) => [t.key, t])) as Record<ToolKey, ToolDef>;
