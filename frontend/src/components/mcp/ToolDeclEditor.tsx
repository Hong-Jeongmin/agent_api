import type { McpContract, McpToolDecl, McpToolParamDecl } from "../../api/types";

const inputClass = "w-full rounded-md border border-slate-300 px-2 py-1 text-xs";

export function emptyTool(category: string): McpToolDecl {
  return { name: "", description: "", params: [{ name: "lot_id", type: "string", required: true }], category, finding_key: "" };
}

/** 공통 폼 ② — Tool 선언. 표준 파라미터는 체크박스(이름/타입이 규약에 고정), 그 외는 스칼라 타입만 추가 가능. */
export default function ToolDeclEditor({
  contract,
  category,
  tools,
  onChange,
}: {
  contract: McpContract;
  category: string;
  tools: McpToolDecl[];
  onChange: (tools: McpToolDecl[]) => void;
}) {
  const standardNames = new Set(contract.params.map((p) => p.name));

  const update = (i: number, patch: Partial<McpToolDecl>) =>
    onChange(tools.map((t, idx) => (idx === i ? { ...t, ...patch } : t)));

  const toggleStandard = (i: number, name: string, type: string) => {
    const t = tools[i];
    const has = t.params.some((p) => p.name === name);
    const params = has
      ? t.params.filter((p) => p.name !== name)
      : [...t.params, { name, type, required: true }];
    update(i, { params });
  };

  const setParam = (i: number, pi: number, patch: Partial<McpToolParamDecl>) =>
    update(i, { params: tools[i].params.map((p, idx) => (idx === pi ? { ...p, ...patch } : p)) });

  return (
    <div className="space-y-3">
      {tools.map((t, i) => {
        const extras = t.params.map((p, pi) => ({ p, pi })).filter(({ p }) => !standardNames.has(p.name));
        return (
          <div key={i} className="rounded-lg border border-slate-200 p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-600">Tool {i + 1}</span>
              {tools.length > 1 && (
                <button
                  type="button"
                  onClick={() => onChange(tools.filter((_, idx) => idx !== i))}
                  className="text-xs text-slate-400 hover:text-rose-600"
                >
                  삭제
                </button>
              )}
            </div>

            <div className="mt-2 grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium text-slate-500">tool 이름 * (소문자/숫자/밑줄)</label>
                <input className={inputClass} value={t.name} onChange={(e) => update(i, { name: e.target.value })} placeholder="edge_ring_ratio" />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-slate-500">finding_key (리포트 섹션 키, 비우면 자동)</label>
                <input className={inputClass} value={t.finding_key ?? ""} onChange={(e) => update(i, { finding_key: e.target.value })} placeholder={`${category || "custom"}_${t.name || "tool"}`} />
              </div>
            </div>
            <div className="mt-2">
              <label className="mb-1 block text-[11px] font-medium text-slate-500">
                설명 * — LLM이 이 문장을 보고 tool을 고릅니다. "무엇을 계산하고 언제 쓰는지" 한국어 한 문장
              </label>
              <input
                className={inputClass}
                value={t.description}
                onChange={(e) => update(i, { description: e.target.value })}
                placeholder="wafer edge ring(반경 r_min 이상) 불량률을 중심부와 비교. edge 집중 불량 가설 검증용."
              />
            </div>

            <div className="mt-3">
              <p className="mb-1 text-[11px] font-medium text-slate-500">
                표준 파라미터 — 기존 action(wafer_spatial_stats, site_correlation…)과 같은 이름이라 LLM이 값을 이어서 넘길 수 있습니다
              </p>
              <div className="grid grid-cols-2 gap-1 sm:grid-cols-3">
                {contract.params.map((sp) => {
                  const checked = t.params.some((p) => p.name === sp.name);
                  return (
                    <label key={sp.name} className="flex items-start gap-1.5 rounded px-1 py-0.5 text-[11px] hover:bg-slate-50" title={sp.description}>
                      <input type="checkbox" className="mt-0.5" checked={checked} onChange={() => toggleStandard(i, sp.name, sp.type)} />
                      <span>
                        <code className="font-mono text-slate-800">{sp.name}</code>
                        <span className="text-slate-400"> {sp.type} · 예 {String(sp.example)}</span>
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="mt-3">
              <div className="flex items-center justify-between">
                <p className="text-[11px] font-medium text-slate-500">추가 파라미터 (스칼라만 — DataFrame/객체 금지)</p>
                <button
                  type="button"
                  onClick={() => update(i, { params: [...t.params, { name: "", type: "number", required: false }] })}
                  className="text-[11px] font-medium text-blue-600 hover:underline"
                >
                  + 추가
                </button>
              </div>
              {extras.length > 0 && (
                <div className="mt-1 space-y-1">
                  {extras.map(({ p, pi }) => (
                    <div key={pi} className="flex items-center gap-2">
                      <input className={inputClass} value={p.name} onChange={(e) => setParam(i, pi, { name: e.target.value })} placeholder="r_min" />
                      <select className="rounded-md border border-slate-300 px-2 py-1 text-xs" value={p.type} onChange={(e) => setParam(i, pi, { type: e.target.value })}>
                        {contract.scalar_types.map((st) => <option key={st} value={st}>{st}</option>)}
                      </select>
                      <label className="flex shrink-0 items-center gap-1 text-[11px] text-slate-500">
                        <input type="checkbox" checked={p.required} onChange={(e) => setParam(i, pi, { required: e.target.checked })} /> 필수
                      </label>
                      <button type="button" onClick={() => update(i, { params: t.params.filter((_, idx) => idx !== pi) })} className="text-xs text-slate-400 hover:text-rose-600">✕</button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        );
      })}
      <button
        type="button"
        onClick={() => onChange([...tools, emptyTool(category)])}
        className="rounded-md border border-dashed border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
      >
        + Tool 추가
      </button>
    </div>
  );
}
