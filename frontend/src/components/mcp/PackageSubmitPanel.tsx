import { useRef, useState } from "react";
import { useDownloadMcpKit, useMcpContract, useScaffoldMcpPackage, useSubmitMcpKit, useSubmitMcpPackage } from "../../api/hooks";
import type { McpContract, McpPackage, McpSmokeTest, McpToolDecl } from "../../api/types";
import Spinner from "../common/Spinner";
import ToolDeclEditor, { emptyTool } from "./ToolDeclEditor";

const inputClass = "w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm";
const labelClass = "mb-1 block text-xs font-medium text-slate-600";

function SectionTitle({ n, title, hint }: { n: number; title: string; hint?: string }) {
  return (
    <div className="mt-6 flex items-baseline gap-2">
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-slate-800 text-[11px] font-bold text-white">{n}</span>
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {hint && <span className="text-xs text-slate-400">{hint}</span>}
    </div>
  );
}

/** 첫 tool의 파라미터로 smoke 인자를 채운다 — 표준 파라미터는 규약의 예시값, 그 외는 타입별 기본값. */
function exampleArgs(tool: McpToolDecl | undefined, contract: McpContract): Record<string, unknown> {
  if (!tool) return {};
  const examples = new Map(contract.params.map((p) => [p.name, p.example]));
  const out: Record<string, unknown> = {};
  for (const p of tool.params) {
    if (!p.name) continue;
    if (examples.has(p.name)) out[p.name] = examples.get(p.name);
    else out[p.name] = p.type === "string" ? "sample" : p.type === "boolean" ? true : p.type === "integer" ? 1 : 1.0;
  }
  return out;
}

export default function PackageSubmitPanel({ onSubmitted }: { onSubmitted: (pkg: McpPackage) => void }) {
  const { data: contract, isLoading: contractLoading } = useMcpContract();
  const scaffold = useScaffoldMcpPackage();
  const submit = useSubmitMcpPackage();
  const downloadKit = useDownloadMcpKit();
  const submitKit = useSubmitMcpKit();
  const kitFileInput = useRef<HTMLInputElement>(null);

  // ① 메타 — server_id/version은 기본값을 채워 둬서 아무것도 입력하지 않아도 바로 키트를 받을 수 있게 한다.
  const [serverId, setServerId] = useState("my_tool");
  const [version, setVersion] = useState("1.0.0");
  const [owner, setOwner] = useState("");
  const [namespace, setNamespace] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  // ② Tool 선언
  const [tools, setTools] = useState<McpToolDecl[]>([emptyTool("")]);
  // ③ 코드
  const [sourceCode, setSourceCode] = useState("");
  // ④ smoke
  const [smokeEnabled, setSmokeEnabled] = useState(true);
  const [smokeTool, setSmokeTool] = useState("");
  const [smokeArgsText, setSmokeArgsText] = useState("{}");
  const [smokeExpect, setSmokeExpect] = useState("summary");
  const [smokeArgsError, setSmokeArgsError] = useState("");

  const [result, setResult] = useState<McpPackage | null>(null);
  const [showWebMode, setShowWebMode] = useState(false);

  if (contractLoading || !contract) return <div className="flex flex-1 justify-center py-10"><Spinner /></div>;

  const generate = () => {
    if (sourceCode && !window.confirm("생성된 코드를 다시 만들면 현재 편집 내용이 사라집니다. 계속할까요?")) return;
    scaffold.mutate(
      { server_id: serverId, version, description, domain_category: category, tools },
      {
        onSuccess: ({ source_code }) => {
          setSourceCode(source_code);
          const first = tools[0];
          setSmokeTool(first?.name ?? "");
          setSmokeArgsText(JSON.stringify(exampleArgs(first, contract), null, 2));
        },
      },
    );
  };

  const handleSubmit = () => {
    let smoke: McpSmokeTest | undefined;
    if (smokeEnabled) {
      let args: Record<string, unknown> = {};
      try {
        args = smokeArgsText.trim() ? JSON.parse(smokeArgsText) : {};
      } catch {
        setSmokeArgsError("arguments는 올바른 JSON이어야 합니다.");
        return;
      }
      setSmokeArgsError("");
      smoke = { tool: smokeTool, arguments: args, expect_contains: smokeExpect || undefined };
    }
    submit.mutate(
      {
        server_id: serverId, version, owner, namespace: namespace || null, permission_class: "read_only",
        description, source_code: sourceCode, smoke, domain_category: category, tools,
      },
      { onSuccess: (pkg) => setResult(pkg) },
    );
  };

  const downloadKitZip = () => {
    downloadKit.mutate(
      { server_id: serverId, version, owner, namespace: namespace || null, description, domain_category: category, tools },
      {
        onSuccess: ({ blob, filename }) => {
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = filename ?? `wati-tool-kit-${serverId}-${version}.zip`;
          a.click();
          URL.revokeObjectURL(url);
        },
      },
    );
  };

  const handleKitFile = (file: File | undefined) => {
    if (!file) return;
    submitKit.mutate(file, { onSuccess: (pkg) => setResult(pkg) });
  };

  const canGenerate = !!serverId && !!version && tools.every((t) => t.name && t.description);
  const canDownloadKit = !!serverId && !!version;

  return (
    <div className="flex-1 overflow-auto p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 className="text-lg font-semibold text-slate-900">새 MCP Package 제출 — 공통 폼 (Tool Contract {contract.version})</h2>
        <div className="flex shrink-0 flex-col items-end gap-1">
          <button
            type="button"
            onClick={downloadKitZip}
            disabled={!canDownloadKit || downloadKit.isPending}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            title="CLAUDE.md/AGENTS.md, 검증기, mock Hub, fixtures, 테스트가 들어있는 로컬 개발 키트(.zip)"
          >
            {downloadKit.isPending ? "생성 중…" : "📦 키트 다운로드(.zip)"}
          </button>
          {!canDownloadKit && <span className="text-[11px] text-slate-500">server_id, version을 채우면 받을 수 있습니다.</span>}
          {downloadKit.isError && <span className="text-xs text-rose-600">{(downloadKit.error as Error).message}</span>}
        </div>
      </div>
      <p className="mt-1 max-w-3xl text-sm text-slate-500">
        Wafer Test 도메인의 Tool은 전부 같은 규약을 따릅니다: <strong>같은 입력 이름</strong>(LLM이 기존 분석 action과 값을 이어서 넘김),
        <strong> 같은 출력 형식</strong>(<code>summary</code>+<code>data</code>, 리포트에 합쳐짐), <strong>같은 데이터 접근</strong>
        (Hub 읽기 API를 부르는 <code>wati_*</code> 헬퍼). 읽기 전용 tool만 제출할 수 있습니다.
      </p>
      <p className="mt-2 max-w-3xl text-sm text-slate-500">
        권장 순서: <strong>① 아래 메타(+필요하면 Tool 선언) 입력 → ② 키트(.zip) 다운로드 → ③ 로컬에서 Claude Code 등 LLM으로
        개발 → ④ 완성된 zip을 다시 업로드해 제출.</strong> Tool 선언은 비워도 키트를 받을 수 있습니다(예시 tool이 들어갑니다).
        이 화면에서 코드를 직접 쓰고 싶다면 맨 아래 "고급" 섹션을 펼치세요.
      </p>

      <SectionTitle n={1} title="패키지 메타" />
      <div className="mt-2 grid grid-cols-2 gap-4">
        <div>
          <label className={labelClass}>server_id *</label>
          <input className={inputClass} value={serverId} onChange={(e) => setServerId(e.target.value)} placeholder="edge_ring" />
          <p className="mt-1 text-[11px] text-slate-400">소문자/숫자/밑줄, 32자 이하. 버전은 불변 — 재제출하려면 version을 올리세요.</p>
        </div>
        <div>
          <label className={labelClass}>version *</label>
          <input className={inputClass} value={version} onChange={(e) => setVersion(e.target.value)} placeholder="1.0.0" />
        </div>
        <div>
          <label className={labelClass}>분석 카테고리</label>
          <select className={inputClass} value={category} onChange={(e) => { setCategory(e.target.value); setTools(tools.map((t) => ({ ...t, category: e.target.value }))); }}>
            <option value="">(선택)</option>
            {contract.categories.map((c) => <option key={c.key} value={c.key}>{c.label} ({c.key})</option>)}
          </select>
        </div>
        <div>
          <label className={labelClass}>제출자(owner)</label>
          <input className={inputClass} value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="본인 이름/아이디" />
        </div>
        <div>
          <label className={labelClass}>namespace (비우면 server_id와 동일)</label>
          <input className={inputClass} value={namespace} onChange={(e) => setNamespace(e.target.value)} placeholder={serverId || "server_id"} />
        </div>
        <div>
          <label className={labelClass}>패키지 설명</label>
          <input className={inputClass} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="이 패키지가 하는 일" />
        </div>
      </div>

      <SectionTitle n={2} title="Tool 선언 (선택)" hint="비워도 키트를 받을 수 있습니다 — 예시 tool이 들어갑니다" />
      <div className="mt-2">
        <ToolDeclEditor contract={contract} category={category} tools={tools} onChange={setTools} />
      </div>

      <SectionTitle n={3} title="로컬 개발 → 제출" hint="키트 다운로드 버튼은 화면 상단에 있습니다" />
      <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
        <p><strong>키트 안의 server.py 규약 요약</strong></p>
        <ul className="ml-4 list-disc space-y-0.5">
          <li>반환은 항상 <code>wati_result(summary, data, table=…)</code> — <code>summary</code>는 한국어 1~2문장, 수치는 <code>data</code>에서만. <code>table</code>은 최대 {contract.output.max_table_rows}행.</li>
          <li>데이터는 {contract.helpers.map((h) => <code key={h.name} className="mr-1">{h.name}</code>)}로만 읽습니다(Hub <code>/data</code> 읽기 API). 파일·DB를 직접 열지 않습니다.</li>
          <li>헬퍼와 <code>wati_result</code>는 수정하지 마세요 — 제출 시 입력 타입·출력 형식을 검증기가 확인하고 위반 시 <code>contract_violation</code>으로 반려됩니다.</li>
        </ul>
      </div>

      <div className="mt-3 rounded-lg border border-blue-200 bg-blue-50 p-4">
        <ol className="list-decimal space-y-1 pl-5 text-xs text-slate-700">
          <li>화면 상단 "📦 키트 다운로드(.zip)" 버튼으로 받기</li>
          <li>압축을 풀고 <code>pip install -r requirements.txt</code></li>
          <li><code>python -m wati_kit validate</code> — 수정 전 스캐폴드 상태에서도 통과해야 정상입니다</li>
          <li>Claude Code 등 LLM에게 폴더를 열게 하고 "CLAUDE.md를 읽고 Tool을 구현해" 지시 — <code>server.py</code>의 TODO만 채워집니다</li>
          <li><code>python -m wati_kit validate</code> → <code>python -m wati_kit test</code>로 확인</li>
          <li>완성되면 아래에 그 폴더를 다시 zip으로 압축해 업로드 (또는 <code>python -m wati_kit submit --hub ...</code>)</li>
        </ol>
      </div>

      <div
        className="mt-3 rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center hover:border-blue-400"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); handleKitFile(e.dataTransfer.files[0]); }}
      >
        <p className="text-sm text-slate-500">완성한 키트 zip을 여기로 드래그하거나</p>
        <button
          type="button"
          onClick={() => kitFileInput.current?.click()}
          className="mt-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          파일 선택
        </button>
        <input
          ref={kitFileInput}
          type="file"
          accept=".zip"
          className="hidden"
          onChange={(e) => handleKitFile(e.target.files?.[0])}
        />
        <p className="mt-2 text-[11px] text-slate-400">zip 안의 manifest.json + server.py만 읽습니다 — 위 ①②와 무관하게 아무 키트나 제출할 수 있습니다.</p>
        {submitKit.isPending && <p className="mt-2 text-xs text-slate-500">업로드 및 검증 중…</p>}
        {submitKit.isError && <p className="mt-2 text-xs text-rose-600">{(submitKit.error as Error).message}</p>}
      </div>

      <div className="mt-6 border-t border-slate-200 pt-4">
        <button
          type="button"
          onClick={() => setShowWebMode((v) => !v)}
          className="flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-700"
        >
          <span className="text-[10px]">{showWebMode ? "▾" : "▸"}</span>
          또는: 이 화면에서 직접 작성 (고급)
        </button>

        {showWebMode && (
          <div className="mt-3">
            <SectionTitle n={4} title="코드 (server.py)" hint="생성 후 TODO 부분만 채우세요" />
            <div className="mt-2 flex items-center gap-3">
              <button
                type="button"
                onClick={generate}
                disabled={!canGenerate || scaffold.isPending}
                className="rounded-md bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-900 disabled:opacity-50"
              >
                {scaffold.isPending ? "생성 중…" : sourceCode ? "스캐폴드 다시 생성" : "스캐폴드 생성"}
              </button>
              {!canGenerate && <span className="text-[11px] text-slate-400">server_id, version, 각 tool의 이름·설명을 채우면 생성할 수 있습니다.</span>}
              {scaffold.isError && <span className="text-xs text-rose-600">{(scaffold.error as Error).message}</span>}
            </div>
            <textarea
              className="mt-2 h-96 w-full rounded-md border border-slate-300 p-3 font-mono text-xs"
              value={sourceCode}
              onChange={(e) => setSourceCode(e.target.value)}
              placeholder="'스캐폴드 생성'을 누르면 규약을 따르는 server.py가 여기에 채워집니다."
              spellCheck={false}
            />

            <SectionTitle n={5} title="Smoke Test" hint="제출 시 실제로 한 번 호출해 출력 형식까지 확인" />
            <div className="mt-2 rounded-lg border border-slate-200 p-3">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                <input type="checkbox" checked={smokeEnabled} onChange={(e) => setSmokeEnabled(e.target.checked)} />
                Smoke Test 실행 (권장 — 꺼도 입력 스키마 규약은 검증됩니다)
              </label>
              {smokeEnabled && (
                <div className="mt-3 grid grid-cols-2 gap-3">
                  <div>
                    <label className={labelClass}>tool 이름</label>
                    <select className={inputClass} value={smokeTool} onChange={(e) => setSmokeTool(e.target.value)}>
                      <option value="">(선택)</option>
                      {tools.filter((t) => t.name).map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className={labelClass}>기대 결과에 포함될 문자열</label>
                    <input className={inputClass} value={smokeExpect} onChange={(e) => setSmokeExpect(e.target.value)} />
                  </div>
                  <div className="col-span-2">
                    <label className={labelClass}>arguments (JSON) — 시뮬레이션 Lot <code>ABC123</code> 등 규약 예시값으로 자동 채움</label>
                    <textarea
                      className="h-24 w-full rounded-md border border-slate-300 p-2 font-mono text-xs"
                      value={smokeArgsText}
                      onChange={(e) => setSmokeArgsText(e.target.value)}
                      spellCheck={false}
                    />
                    {smokeArgsError && <p className="mt-1 text-xs text-rose-600">{smokeArgsError}</p>}
                  </div>
                </div>
              )}
            </div>

            <div className="mt-5 flex items-center gap-3">
              <button
                onClick={handleSubmit}
                disabled={submit.isPending || !serverId || !version || !sourceCode.trim()}
                className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {submit.isPending ? "검증 중…" : "제출 및 검증 (이 화면의 코드로)"}
              </button>
              {submit.isError && <span className="text-xs text-rose-600">{(submit.error as Error).message}</span>}
            </div>
          </div>
        )}
      </div>

      {result && (
        <div className="mt-6 rounded-lg border border-slate-200 p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-800">검증 결과: {result.status}</span>
            <button
              onClick={() => onSubmitted(result)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              상세 화면에서 보기 →
            </button>
          </div>
          {result.status === "validated" && result.discovered_tools.length > 0 && (
            <p className="mt-1 text-xs text-emerald-700">발견된 tool: {result.discovered_tools.map((t) => t.name).join(", ")}</p>
          )}
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded bg-slate-900 p-3 text-xs text-slate-100">{result.validation_log}</pre>
        </div>
      )}
    </div>
  );
}
