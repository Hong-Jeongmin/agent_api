import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiDelete, apiGet, apiPost, apiPostBlob, apiPostForm, apiPut } from "./client";
import type {
  AgentDetail,
  AgentSummary,
  AlertsPayload,
  Artifact,
  DocsHealth,
  KnowledgeGaps,
  OpsMetrics,
  ChatMessage,
  DashboardSummary,
  DataAnalyzeResponse,
  EvalRun,
  EvalRunDetail,
  FeedbackReason,
  GoldenEntry,
  GoldenStatus,
  HitlApproval,
  DraftInput,
  DraftStatus,
  KnowledgeDraft,
  KnowledgeGraph,
  KnowledgeOptions,
  McpContract,
  McpKitInput,
  McpPackage,
  McpPackageSubmitInput,
  McpScaffoldInput,
  WikiDocument,
  WeeklyMetrics,
  OntologyTestItemDetail,
  OntologyTestItemSummary,
  RuntimeStatus,
  Thread,
} from "./types";

export function useThreads() {
  return useQuery({ queryKey: ["threads"], queryFn: () => apiGet<Thread[]>("/threads") });
}

export function useCreateThread() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (title: string) => apiPost<Thread>("/threads", { title }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["threads"] }),
  });
}

export function useMessages(threadId: string | null) {
  return useQuery({
    queryKey: ["messages", threadId],
    queryFn: () => apiGet<ChatMessage[]>(`/threads/${threadId}/messages`),
    enabled: !!threadId,
  });
}

export function useRuns(threadId: string | null) {
  return useQuery({
    queryKey: ["runs", threadId],
    queryFn: () => apiGet<import("./types").Run[]>(`/threads/${threadId}/runs`),
    enabled: !!threadId,
  });
}

export function useArtifacts(threadId: string | null) {
  return useQuery({
    queryKey: ["artifacts", threadId],
    queryFn: () => apiGet<Artifact[]>(`/threads/${threadId}/artifacts`),
    enabled: !!threadId,
  });
}

export function useAgents() {
  return useQuery({ queryKey: ["agents"], queryFn: () => apiGet<AgentSummary[]>("/agents") });
}

export function useAgentDetail(agentId: string | null) {
  return useQuery({
    queryKey: ["agent", agentId],
    queryFn: () => apiGet<AgentDetail>(`/agents/${agentId}`),
    enabled: !!agentId,
  });
}

export function useHitlPending(threadId?: string) {
  return useQuery({
    queryKey: ["hitl-pending", threadId],
    queryFn: () => apiGet<HitlApproval[]>("/hitl/pending", { thread_id: threadId }),
    refetchInterval: 5000,
  });
}

export function useResolveHitl() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ approvalId, approved }: { approvalId: string; approved: boolean }) =>
      apiPost(`/hitl/${approvalId}/resolve`, { approved }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["hitl-pending"] }),
  });
}

export function useRuntimeStatus() {
  return useQuery({
    queryKey: ["runtime-status"],
    queryFn: () => apiGet<RuntimeStatus>("/runtime/status"),
    refetchInterval: 10000,
  });
}

export function useDashboardSummary() {
  return useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiGet<DashboardSummary>("/dashboard/summary"),
    refetchInterval: 15000,
  });
}

export function useOntologyList() {
  return useQuery({
    queryKey: ["ontology-list"],
    queryFn: () => apiGet<OntologyTestItemSummary[]>("/ontology/test-items"),
  });
}

export function useOntologyDetail(testName: string | null) {
  return useQuery({
    queryKey: ["ontology-detail", testName],
    queryFn: () => apiGet<OntologyTestItemDetail>(`/ontology/test-items/${testName}`),
    enabled: !!testName,
  });
}

export function useSubmitFeedback() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, rating, reason, comment }: { messageId: string; rating: "up" | "down"; reason?: FeedbackReason; comment?: string }) =>
      apiPost<{ golden_entry_id?: string }>(`/messages/${messageId}/feedback`, { rating, reason: reason ?? "", comment: comment ?? "" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["golden"] });
      qc.invalidateQueries({ queryKey: ["weekly-metrics"] });
    },
  });
}

// --- 품질 관리 (weekly metrics + golden dataset review) -----------------

export function useWeeklyMetrics(weeks = 8) {
  return useQuery({
    queryKey: ["weekly-metrics", weeks],
    queryFn: () => apiGet<WeeklyMetrics>("/metrics/weekly", { weeks: String(weeks) }),
    refetchInterval: 30000,
  });
}

export function useGoldenEntries(status?: GoldenStatus) {
  return useQuery({
    queryKey: ["golden", status ?? "all"],
    queryFn: () => apiGet<GoldenEntry[]>("/golden-dataset", { status }),
  });
}

export function useUpdateGolden() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Partial<Pick<GoldenEntry, "corrected_answer" | "reviewer" | "tags" | "root_cause" | "expected_sources">>) =>
      apiPut<GoldenEntry>(`/golden-dataset/${id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["golden"] }),
  });
}

export function useApproveGolden() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiPost<GoldenEntry>(`/golden-dataset/${id}/approve`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["golden"] }),
  });
}

export function useOpsMetrics(days = 7) {
  return useQuery({
    queryKey: ["ops-metrics", days],
    queryFn: () => apiGet<OpsMetrics>("/metrics/ops", { days: String(days) }),
    refetchInterval: 30000,
  });
}

export function useAlerts() {
  return useQuery({ queryKey: ["alerts"], queryFn: () => apiGet<AlertsPayload>("/metrics/alerts"), refetchInterval: 60000 });
}

export function useKnowledgeGaps(days = 30) {
  return useQuery({ queryKey: ["knowledge-gaps", days], queryFn: () => apiGet<KnowledgeGaps>("/knowledge/gaps", { days: String(days) }) });
}

export function useDocsHealth(days = 30) {
  return useQuery({ queryKey: ["docs-health", days], queryFn: () => apiGet<DocsHealth>("/knowledge/docs", { days: String(days) }) });
}

export function useEvalRuns() {
  return useQuery({ queryKey: ["eval-runs"], queryFn: () => apiGet<EvalRun[]>("/evaluation/runs") });
}

export function useEvalRun(runId: string | null) {
  return useQuery({
    queryKey: ["eval-run", runId],
    queryFn: () => apiGet<EvalRunDetail>(`/evaluation/runs/${runId}`),
    enabled: !!runId,
  });
}

export function useStartEval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<EvalRun>("/evaluation/run", {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["eval-runs"] });
      qc.invalidateQueries({ queryKey: ["weekly-metrics"] });
    },
  });
}

export function useApplyGolden() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiPost<GoldenEntry & { doc_path: string; index_chunks: number }>(`/golden-dataset/${id}/apply`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["golden"] });
      qc.invalidateQueries({ queryKey: ["weekly-metrics"] });
    },
  });
}

// --- Tool 실행 (executed from the Chat ToolComposer) --------------------

export function useLotIds() {
  return useQuery({ queryKey: ["lot-ids"], queryFn: () => apiGet<string[]>("/tools/lot-ids") });
}

export function useAnalyzeCsv() {
  return useMutation({
    mutationFn: ({ file, threadId }: { file: File; threadId: string }) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("thread_id", threadId);
      return apiPostForm<DataAnalyzeResponse>("/data/analyze", fd);
    },
  });
}


// ---------------- Knowledge drafts ----------------

export function useKnowledgeOptions() {
  return useQuery({ queryKey: ["knowledge-options"], queryFn: () => apiGet<KnowledgeOptions>("/knowledge/options") });
}

export function useKnowledgeGraph() {
  return useQuery({ queryKey: ["knowledge-graph"], queryFn: () => apiGet<KnowledgeGraph>("/knowledge/graph") });
}

export function useDrafts(status?: DraftStatus) {
  return useQuery({
    queryKey: ["knowledge-drafts", status ?? "all"],
    queryFn: () => apiGet<KnowledgeDraft[]>("/knowledge/drafts", { status }),
  });
}

export function useDraft(id: string | null) {
  return useQuery({
    queryKey: ["knowledge-draft", id],
    queryFn: () => apiGet<KnowledgeDraft>(`/knowledge/drafts/${id}`),
    enabled: !!id,
  });
}

/** 초안이 바뀌면 목록·상세·(승인 시) 문서 현황과 지식 맵이 함께 낡는다. */
function useDraftMutation<TVars, TData>(fn: (vars: TVars) => Promise<TData>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["knowledge-drafts"] });
      qc.invalidateQueries({ queryKey: ["knowledge-draft"] });
      qc.invalidateQueries({ queryKey: ["knowledge-graph"] });
      qc.invalidateQueries({ queryKey: ["docs-health"] });
    },
  });
}

export function useCreateDraft() {
  return useDraftMutation((input: DraftInput) => apiPost<KnowledgeDraft>("/knowledge/drafts", input));
}

export function useCreateDraftFromMessage() {
  return useDraftMutation(({ messageId, input }: { messageId: string; input: DraftInput }) =>
    apiPost<KnowledgeDraft>(`/knowledge/drafts/from-message/${messageId}`, input));
}

export function useUpdateDraft() {
  return useDraftMutation(({ id, input }: { id: string; input: DraftInput }) =>
    apiPut<KnowledgeDraft>(`/knowledge/drafts/${id}`, input));
}

export function useSubmitDraft() {
  return useDraftMutation((id: string) => apiPost<KnowledgeDraft>(`/knowledge/drafts/${id}/submit`));
}

export function useApproveDraft() {
  return useDraftMutation(({ id, reviewer }: { id: string; reviewer: string }) =>
    apiPost<KnowledgeDraft & { doc_path: string; index_chunks: number }>(
      `/knowledge/drafts/${id}/approve`, { reviewer }));
}

export function useRejectDraft() {
  return useDraftMutation(({ id, reviewer, note }: { id: string; reviewer: string; note: string }) =>
    apiPost<KnowledgeDraft>(`/knowledge/drafts/${id}/reject`, { reviewer, note }));
}


/** 지식 테이블과 지식 맵이 같은 이 문서를 열어 본다. */
export function useWikiDocument(path: string | null) {
  return useQuery({
    queryKey: ["wiki-document", path],
    queryFn: () => apiGet<WikiDocument>(`/knowledge/documents/${path}`),
    enabled: !!path,
  });
}

export function useDeleteDraft() {
  return useDraftMutation((id: string) => apiDelete<{ id: string; deleted: boolean }>(`/knowledge/drafts/${id}`));
}


// ---------------- MCP Package 제출/검증 (docs/mcp/PACKAGE_SUBMISSION.md) ----------------

function invalidateMcpPackages(qc: ReturnType<typeof useQueryClient>, packageId?: string) {
  qc.invalidateQueries({ queryKey: ["mcp-packages"] });
  if (packageId) qc.invalidateQueries({ queryKey: ["mcp-package", packageId] });
}

export function useMcpPackages(serverId?: string) {
  return useQuery({
    queryKey: ["mcp-packages", serverId ?? "all"],
    queryFn: () => apiGet<McpPackage[]>("/mcp/packages", { server_id: serverId }),
    refetchInterval: 10000,
  });
}

export function useMcpPackage(packageId: string | null) {
  return useQuery({
    queryKey: ["mcp-package", packageId],
    queryFn: () => apiGet<McpPackage>(`/mcp/packages/${packageId}`),
    enabled: !!packageId,
  });
}

/** Tool Contract 어휘(표준 파라미터·카테고리·출력 형식). 서버가 단일 원천이라 프론트에 복제하지 않는다. */
export function useMcpContract() {
  return useQuery({
    queryKey: ["mcp-contract"],
    queryFn: () => apiGet<McpContract>("/mcp/packages/contract"),
    staleTime: Infinity,
  });
}

/** 폼 선언 → 규약을 따르는 server.py 스캐폴드. 잘못된 선언은 400(ValueError)으로 돌아온다. */
export function useScaffoldMcpPackage() {
  return useMutation({
    mutationFn: (body: McpScaffoldInput) => apiPost<{ source_code: string }>("/mcp/packages/scaffold", body),
  });
}

/** 제출은 동기 검증이라, 응답 자체가 이미 검증 결과(status + validation_log)다 — 별도 폴링 없음. */
export function useSubmitMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: McpPackageSubmitInput) => apiPost<McpPackage>("/mcp/packages/submit", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["mcp-packages"] }),
  });
}

export function useRevalidateMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (packageId: string) => apiPost<McpPackage>(`/mcp/packages/${packageId}/revalidate`),
    onSuccess: (_data, packageId) => invalidateMcpPackages(qc, packageId),
  });
}

export function useApproveMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ packageId, approvedBy }: { packageId: string; approvedBy: string }) =>
      apiPost<McpPackage>(`/mcp/packages/${packageId}/approve`, { approved_by: approvedBy }),
    onSuccess: (_data, { packageId }) => invalidateMcpPackages(qc, packageId),
  });
}

export function useRejectMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ packageId, reason }: { packageId: string; reason: string }) =>
      apiPost<McpPackage>(`/mcp/packages/${packageId}/reject`, { reason }),
    onSuccess: (_data, { packageId }) => invalidateMcpPackages(qc, packageId),
  });
}

export function useEnableMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (packageId: string) => apiPost<McpPackage>(`/mcp/packages/${packageId}/enable`),
    onSuccess: (_data, packageId) => invalidateMcpPackages(qc, packageId),
  });
}

/** 선언으로 .zip 개발 키트를 받는다(docs/mcp/TOOL_KIT.md) — CLAUDE.md/AGENTS.md, 검증기, mock Hub,
 * fixtures, 테스트가 들어있는 로컬 개발 봉투. 브라우저에 파일로 내려준다(다운로드 트리거는 호출부 책임). */
export function useDownloadMcpKit() {
  return useMutation({
    mutationFn: (body: McpKitInput) => apiPostBlob("/mcp/packages/kit", body),
  });
}

/** 키트 zip을 그대로 업로드해 제출 — 결과 모양은 useSubmitMcpPackage와 동일. */
export function useSubmitMcpKit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return apiPostForm<McpPackage>("/mcp/packages/submit-kit", fd);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["mcp-packages"] }),
  });
}

export function useDisableMcpPackage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (packageId: string) => apiPost<McpPackage>(`/mcp/packages/${packageId}/disable`),
    onSuccess: (_data, packageId) => invalidateMcpPackages(qc, packageId),
  });
}
