export type Location = "HUB" | "LOCAL" | "REMOTE";
export type RunKind = "llm" | "tool" | "skill";
export type RunStatus = "running" | "success" | "error" | "awaiting_approval" | "rejected";
export type ArtifactKind = "Table" | "Image" | "File" | "JSON";
export type ApprovalStatus = "pending" | "approved" | "rejected";
export type RiskLevel = "Low" | "Medium" | "High";

export interface Thread {
  id: string;
  title: string;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  thread_id?: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface Run {
  id: string;
  thread_id: string;
  turn_id: string;
  step_index: number;
  kind: RunKind;
  name: string;
  agent: string;
  location: Location;
  status: RunStatus;
  input: Record<string, unknown>;
  output_summary: string;
  error: string;
  duration_ms: number;
  started_at: string;
  tokens_used: number;
}

export interface Artifact {
  id: string;
  thread_id: string;
  run_id: string;
  name: string;
  kind: ArtifactKind;
  created_by: string;
  created_by_name: string;
  row_count: number;
  size_bytes: number;
  location: "LOCAL" | "HUB";
  preview: Record<string, unknown>[];
  created_at: string;
  has_file: boolean;
  file_url: string | null;
}

export interface LocationBreakdown {
  LOCAL: number;
  HUB: number;
  REMOTE: number;
}

export interface AgentSummary {
  id: string;
  name: string;
  description: string;
  location_breakdown: LocationBreakdown;
  tool_count: number;
}

export interface ToolInfo {
  name: string;
  location: Location;
  approval: "auto" | "conditional" | "always";
  description: string;
}

export interface AgentDetail {
  id: string;
  name: string;
  description: string;
  location_breakdown: LocationBreakdown;
  tools: ToolInfo[];
}

export interface HitlApproval {
  id: string;
  thread_id: string;
  tool_name: string;
  location: string;
  risk_level: RiskLevel;
  reason: string;
  request_summary: string;
  params: Record<string, unknown>;
  status: ApprovalStatus;
  created_at: string;
}

export interface RuntimeStatus {
  runtime_id: string;
  connected: boolean;
  last_connected_at: string;
  started_at: string;
  version: string;
  memory_available_gb: number;
  memory_total_gb: number;
  memory_used_pct: number;
  disk_available_gb: number;
  disk_total_gb: number;
  registered_tool_count: number;
  registered_tools: string[];
}

export interface DashboardSummary {
  total_tokens_used: number;
  total_run_count: number;
  avg_response_time_ms: number;
  location_ratio_pct: Partial<Record<Location, number>>;
  domain_kpis: {
    lots_analyzed_this_week: number;
    yield_analyses_run: number;
    reports_generated: number;
    positive_feedback_count: number;
    negative_feedback_count: number;
    golden_dataset_size: number;
  };
}

export interface OntologyTestItemSummary {
  test_no: number;
  test_name: string;
  category_major: string;
  category_minor: string;
  unit: string;
}

export interface OntologyTestItemDetail {
  test_no: number;
  test_name: string;
  unit: string;
  lo_limit: number;
  hi_limit: number;
  mean: number;
  std: number;
  category_major: string;
  category_minor: string;
  definition: string;
  mechanism: string;
  related_bins: { bin_no: number; bin_name: string; description: string }[];
}

export interface HitlPayload {
  tool: string;
  location: string;
  risk_level: RiskLevel;
  reason: string;
  sql_preview: string;
  params: Record<string, unknown>;
}

export type FeedbackReason = "incorrect" | "no_source" | "incomplete" | "irrelevant" | "slow" | "other";
export type GoldenRootCause = "missing_knowledge" | "retrieval_miss" | "generation_error" | "ambiguous_question" | "";
export type GoldenStatus = "draft" | "approved" | "applied";

export interface RetrievedSource {
  source: string;
  category: string;
  excerpt: string;
}

export interface GoldenEntry {
  id: string;
  source_message_id: string;
  thread_id: string;
  user_question: string;
  bad_answer: string;
  corrected_answer: string;
  reviewer: string;
  status: GoldenStatus;
  tags: string;
  feedback_reason: string;
  root_cause: GoldenRootCause;
  retrieved_sources: RetrievedSource[];
  expected_sources: string;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface WeeklyMetricsRow {
  week: string;
  week_start: string;
  answers: number;
  rated: number;
  up: number;
  down: number;
  satisfaction_pct: number | null;
  coverage_pct: number | null;
  rolling_4w_satisfaction_pct: number | null;
  by_intent: Record<string, { answers: number; up: number; down: number }>;
  down_reasons: Record<string, number>;
  eval: {
    run_id: string;
    n_entries: number;
    accuracy_pct: number | null;
    retrieval_hit_rate_pct: number | null;
    citation_rate_pct: number | null;
    judge_model: string;
  } | null;
}

export interface EvalRun {
  id: string;
  week: string;
  status: "running" | "completed" | "failed";
  judge_model: string;
  n_entries: number;
  accuracy_pct: number | null;
  retrieval_hit_rate_pct: number | null;
  citation_rate_pct: number | null;
  notes: string;
  started_at: string;
  finished_at: string | null;
}

export interface EvalResult {
  id: string;
  entry_id: string;
  thread_id: string;
  turn_id: string;
  intent: string;
  question: string;
  reference_answer: string;
  bot_answer: string;
  factual_score: number;
  citation_correct: boolean;
  retrieval_hit: boolean;
  expected_sources: string;
  retrieved_sources: string[];
  missing_points: string[];
  hallucinations: string[];
  judge_rationale: string;
  duration_ms: number;
  error: string;
}

export type EvalRunDetail = EvalRun & { results: EvalResult[] };

export interface OpsBucket {
  turns: number;
  errors: number;
  fallbacks: number;
  no_knowledge_hits: number;
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_hit_pct: number | null;
  est_cost_usd: number;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
}

export interface OpsMetrics {
  window_days: number;
  since: string;
  total: OpsBucket & { fallback_rate_pct: number | null; error_rate_pct: number | null };
  by_day: (OpsBucket & { day: string })[];
  by_intent: (OpsBucket & { intent: string })[];
  models_in_use: string[];
}

export interface OpsAlert {
  severity: "warning" | "critical";
  code: string;
  message: string;
  value: number | null;
  threshold: number | null;
}

export interface AlertsPayload {
  count: number;
  alerts: OpsAlert[];
  checked_at: string;
}

export interface KnowledgeGap {
  message_id: string;
  turn_id: string;
  asked_at: string;
  question: string;
  intent: string;
  reasons: string[];
  top_similarity: number | null;
  top_source: string | null;
  feedback_comment: string;
}

export interface KnowledgeGaps {
  window_days: number;
  count: number;
  gaps: KnowledgeGap[];
  summary: Record<string, number>;
  low_similarity_threshold: number;
  domain_qa_turns: number;
}

export interface DocHealth {
  source: string;
  category: string;
  // wiki frontmatter — 답변이 이 문서를 어떤 등급으로 인용하는지 결정한다
  doc_type: string;
  confidence: Confidence;
  source_status: SourceStatus;
  size_chars: number;
  owner: string;
  revised_at: string;
  file_modified_at: string;
  retrievals: number;
  last_retrieved_at: string | null;
  down_turns: number;
  flags: string[];
}

export interface DocsHealth {
  window_days: number;
  doc_count: number;
  flag_counts: Record<string, number>;
  docs: DocHealth[];
  thresholds: { stale_days: number; unused_days: number };
}

export interface WeeklyMetrics {
  weeks: WeeklyMetricsRow[];
  golden_dataset: { draft: number; approved: number; applied: number };
  generated_at: string;
}

export type TurnResult =
  | { status: "completed"; answer: string; turn_id: string; artifacts?: Artifact[] }
  | { status: "awaiting_approval"; approval_id: string; payload: HitlPayload; turn_id: string };

export interface AnalysisTableResult {
  summary: string;
  table: Record<string, unknown>[];
}

export interface DataAnalyzeResponse {
  thread_id: string;
  turn_id: string;
  artifact_id: string | null;
  row_count: number;
  columns: string[];
  answer: string;
  artifacts: Artifact[];
  basic_stats: AnalysisTableResult;
  parametric_analysis?: AnalysisTableResult;
  site_correlation?: AnalysisTableResult;
  tester_correlation?: AnalysisTableResult;
}


// ---------------- Knowledge drafts (ENGR 작성 → 관리자 승인 → 색인) ----------------

export type DraftStatus = "draft" | "submitted" | "published" | "rejected";
export type DraftOrigin = "manual" | "feedback";
export type Confidence = "high" | "medium" | "low";
export type SourceStatus = "official" | "primary" | "compiled-research" | "verified-operation";

export interface DraftIssue {
  severity: "error" | "warning";
  code: string;
  message: string;
}

export interface DraftValidation {
  slug: string;
  doc_path: string;
  markdown: string;
  publishable: boolean;
  issues: DraftIssue[];
}

export interface KnowledgeDraft {
  id: string;
  origin: DraftOrigin;
  status: DraftStatus;
  source_message_id: string;
  thread_id: string;
  title: string;
  category: string;
  doc_type: string;
  source_status: SourceStatus;
  confidence: Confidence;
  tags: string;
  sources: string;
  related: string;
  body: string;
  author: string;
  reviewer: string;
  review_note: string;
  doc_path: string;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  validation?: DraftValidation;
}

export interface DraftInput {
  title: string;
  category: string;
  doc_type: string;
  source_status: SourceStatus;
  confidence: Confidence;
  tags: string;
  sources: string;
  related: string;
  body: string;
  author: string;
}

export interface KnowledgeOptions {
  categories: string[];
  doc_types: string[];
  source_status: SourceStatus[];
  confidence: Confidence[];
  confidence_ko: Record<string, string>;
  source_status_ko: Record<string, string>;
  link_targets: { slug: string; title: string; category: string }[];
}

export interface GraphNode {
  id: string;
  title: string;
  category: string;
  doc_type: string;
  confidence: Confidence;
  source_status: SourceStatus;
  generated: boolean;
  indexed: boolean;
  backlinks: number;
  links: number;
}

export interface KnowledgeGraph {
  nodes: GraphNode[];
  edges: { source: string; target: string }[];
  categories: string[];
}


// ---------------- MCP Package 제출 (docs/mcp/PACKAGE_SUBMISSION.md) ----------------

export type McpPackageStatus =
  | "submitted" | "validated" | "approved" | "enabled" | "rejected"
  | "invalid_manifest" | "namespace_conflict" | "discovery_failed" | "invalid_schema"
  | "contract_violation" | "smoke_failed" | "hash_mismatch";

// Tool Contract (docs/mcp/TOOL_CONTRACT.md) — the form renders from GET /mcp/packages/contract.
export interface McpContractParam {
  name: string;
  type: string;
  description: string;
  example: unknown;
  enum?: unknown[];
}

export interface McpContract {
  version: string;
  params: McpContractParam[];
  scalar_types: string[];
  categories: { key: string; label: string }[];
  output: { required: string[]; optional: string[]; max_table_rows: number; confidence: string[] };
  helpers: { name: string; signature: string; endpoint: string }[];
  test_items: string[];
  bins: { bin_no: number; bin_name: string }[];
}

export interface McpToolParamDecl {
  name: string;
  type: string;
  required: boolean;
  description?: string;
}

export interface McpToolDecl {
  name: string;
  description: string;
  params: McpToolParamDecl[];
  category?: string;
  finding_key?: string;
}

export interface McpScaffoldInput {
  server_id: string;
  version: string;
  description: string;
  domain_category: string;
  tools: McpToolDecl[];
}

/** POST /mcp/packages/kit — downloads a .zip dev kit (docs/mcp/TOOL_KIT.md).
 * Same declarations as McpScaffoldInput; tools may be empty (blank kit gets
 * an example tool), plus owner/namespace/smoke to pre-fill manifest.json. */
export interface McpKitInput {
  server_id: string;
  version: string;
  owner?: string;
  namespace?: string | null;
  description?: string;
  domain_category?: string;
  tools?: McpToolDecl[];
  smoke?: McpSmokeTest | null;
}

export interface McpDiscoveredTool {
  name: string;
  llm_name: string;
  description: string;
  input_schema: Record<string, unknown>;
}

export interface McpPackage {
  id: string;
  server_id: string;
  version: string;
  namespace: string;
  owner: string;
  permission_class: string;
  description: string;
  status: McpPackageStatus;
  sha256: string;
  reject_reason: string;
  approved_by: string;
  submitted_at: string;
  validated_at: string | null;
  approved_at: string | null;
  enabled_at: string | null;
  discovered_tools: McpDiscoveredTool[];
  domain_category: string;
  declared_tools: McpToolDecl[];
  /** list 응답에는 없고, 상세 조회·제출 응답에만 포함된다. */
  validation_log?: string;
}

export interface McpSmokeTest {
  tool: string;
  arguments?: Record<string, unknown>;
  expect_contains?: string;
}

export interface McpPackageSubmitInput {
  server_id: string;
  version: string;
  owner?: string;
  namespace?: string | null;
  permission_class?: string;
  description?: string;
  source_code: string;
  smoke?: McpSmokeTest | null;
  domain_category?: string;
  tools?: McpToolDecl[];
}

export interface WikiDocument {
  path: string;
  slug: string;
  title: string;
  category: string;
  doc_type: string;
  source_status: SourceStatus;
  confidence: Confidence;
  tags: string[];
  sources: string[];
  owner: string | null;
  updated: string | null;
  generated: boolean;
  has_frontmatter: boolean;
  indexed: boolean;
  /** 이 문서가 검색 색인에서 차지하는 조각 수 — 챗봇이 실제로 검색하는 단위 */
  chunks: number;
  size_chars: number;
  body: string;
  related: { target: string; slug: string | null; title: string | null }[];
  backlinks: { slug: string; title: string }[];
  issues: DraftIssue[];
}
