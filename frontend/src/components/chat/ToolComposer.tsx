import { useState } from "react";
import { useLotIds } from "../../api/hooks";
import { TOOL_BY_KEY, type ToolKey } from "../../lib/tools";

const FIELD = "rounded-md border border-slate-300 px-2 py-1.5 text-sm";
const LABEL = "mb-1 block text-xs text-slate-500";
const RUN_BTN = "rounded-lg bg-blue-600 px-3 py-1.5 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-slate-300";

function LotSelect({ value, onChange, label = "LOT ID" }: { value: string; onChange: (v: string) => void; label?: string }) {
  const { data: lotIds } = useLotIds();
  return (
    <label className="text-sm">
      <span className={LABEL}>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={FIELD}>
        <option value="">선택하세요</option>
        {lotIds?.map((id) => <option key={id} value={id}>{id}</option>)}
      </select>
    </label>
  );
}

function ModeToggle<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { key: T; label: string }[] }) {
  return (
    <div className="flex gap-1.5 text-xs">
      {options.map((o) => (
        <button
          key={o.key}
          onClick={() => onChange(o.key)}
          className={`rounded-md px-2.5 py-1 font-medium ${value === o.key ? "bg-slate-800 text-white" : "border border-slate-300 text-slate-600"}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

interface Props {
  tool: ToolKey;
  disabled: boolean;
  onSend: (command: string) => void;
  onUploadCsv: (file: File) => void;
  onDismiss: () => void;
}

/** Structured parameter form for the selected tool. Builds the exact natural-
 *  language command the planner recognizes and hands it to the normal chat
 *  send path — so the user sees the command as their own message and the
 *  turn streams Run cards + artifacts like any typed request. */
export default function ToolComposer({ tool, disabled, onSend, onUploadCsv, onDismiss }: Props) {
  const def = TOOL_BY_KEY[tool];
  const [lot, setLot] = useState("");
  const [lotB, setLotB] = useState("");
  const [gatherMode, setGatherMode] = useState<"lot" | "date">("lot");
  const [analyzeMode, setAnalyzeMode] = useState<"lot" | "csv">("lot");
  const [dateFrom, setDateFrom] = useState("2026-07-01");
  const [dateTo, setDateTo] = useState("2026-07-31");
  const [file, setFile] = useState<File | null>(null);
  const [waferNo, setWaferNo] = useState("1");
  const [dieX, setDieX] = useState("0");
  const [dieY, setDieY] = useState("0");

  const chipId = lot ? `${lot}_W${waferNo.padStart(2, "0")}_D${dieX}_${dieY}` : "";

  let body: React.ReactNode;
  switch (tool) {
    case "gather":
      body = (
        <div className="space-y-2">
          <ModeToggle value={gatherMode} onChange={setGatherMode} options={[{ key: "lot", label: "특정 LOT" }, { key: "date", label: "날짜 범위" }]} />
          <div className="flex flex-wrap items-end gap-2">
            {gatherMode === "lot" ? (
              <>
                <LotSelect value={lot} onChange={setLot} />
                <button disabled={disabled || !lot} onClick={() => onSend(`LOT ${lot} 데이터 수집해줘`)} className={RUN_BTN}>수집 실행</button>
              </>
            ) : (
              <>
                <label className="text-sm"><span className={LABEL}>시작일</span><input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className={FIELD} /></label>
                <label className="text-sm"><span className={LABEL}>종료일</span><input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className={FIELD} /></label>
                <button disabled={disabled || !dateFrom || !dateTo} onClick={() => onSend(`${dateFrom} ~ ${dateTo} 기간 LOT 목록 수집해줘`)} className={RUN_BTN}>조회 실행</button>
              </>
            )}
          </div>
        </div>
      );
      break;
    case "analyze":
      body = (
        <div className="space-y-2">
          <ModeToggle value={analyzeMode} onChange={setAnalyzeMode} options={[{ key: "lot", label: "기존 LOT" }, { key: "csv", label: "CSV 업로드" }]} />
          <div className="flex flex-wrap items-end gap-2">
            {analyzeMode === "lot" ? (
              <>
                <LotSelect value={lot} onChange={setLot} />
                <button disabled={disabled || !lot} onClick={() => onSend(`LOT ${lot} 데이터 분석해줘`)} className={RUN_BTN}>분석 실행</button>
              </>
            ) : (
              <>
                <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
                <button disabled={disabled || !file} onClick={() => file && onUploadCsv(file)} className={RUN_BTN}>분석 실행</button>
              </>
            )}
          </div>
        </div>
      );
      break;
    case "report":
      body = (
        <div className="flex flex-wrap items-end gap-2">
          <LotSelect value={lot} onChange={setLot} />
          <button disabled={disabled || !lot} onClick={() => onSend(`LOT ${lot} 리포트 만들어줘`)} className={RUN_BTN}>리포트 생성</button>
        </div>
      );
      break;
    case "chip":
      body = (
        <div className="space-y-1">
          <div className="flex flex-wrap items-end gap-2">
            <LotSelect value={lot} onChange={setLot} />
            <label className="text-sm"><span className={LABEL}>Wafer No (1~25)</span><input type="number" min={1} max={25} value={waferNo} onChange={(e) => setWaferNo(e.target.value)} className={`${FIELD} w-24`} /></label>
            <label className="text-sm"><span className={LABEL}>Die X</span><input type="number" value={dieX} onChange={(e) => setDieX(e.target.value)} className={`${FIELD} w-20`} /></label>
            <label className="text-sm"><span className={LABEL}>Die Y</span><input type="number" value={dieY} onChange={(e) => setDieY(e.target.value)} className={`${FIELD} w-20`} /></label>
            <button disabled={disabled || !chipId} onClick={() => onSend(`chip ${chipId} 불량 분석하고 리포트 만들어줘`)} className={RUN_BTN}>분석 실행</button>
          </div>
          {chipId && <p className="text-xs text-slate-400">chip_id: {chipId}</p>}
        </div>
      );
      break;
    case "compare":
      body = (
        <div className="flex flex-wrap items-end gap-2">
          <LotSelect value={lot} onChange={setLot} label="LOT A" />
          <LotSelect value={lotB} onChange={setLotB} label="LOT B" />
          <button disabled={disabled || !lot || !lotB || lot === lotB} onClick={() => onSend(`LOT ${lot} vs LOT ${lotB} 비교해줘`)} className={RUN_BTN}>비교 실행</button>
        </div>
      );
      break;
  }

  return (
    <div className="border-t border-blue-200 bg-blue-50/60 px-4 py-3">
      <div className="mb-2 flex items-center gap-2">
        <span className="text-lg">{def.icon}</span>
        <span className="text-sm font-semibold text-slate-800">{def.title}</span>
        <span className="text-xs text-slate-500">— {def.description}</span>
        <button onClick={onDismiss} className="ml-auto rounded px-2 py-0.5 text-xs text-slate-500 hover:bg-slate-200">✕ 해제</button>
      </div>
      {body}
    </div>
  );
}
