import { useMemo, useState } from "react";
import { useDocsHealth } from "../../api/hooks";
import type { Confidence } from "../../api/types";
import Spinner from "../common/Spinner";
import ConfidenceChip from "./ConfidenceChip";

const FLAG_LABEL: Record<string, { label: string; style: string }> = {
  unused: { label: "미검색", style: "bg-slate-100 text-slate-600" },
  stale: { label: "오래됨", style: "bg-amber-100 text-amber-700" },
  high_down_rate: { label: "👎 다발", style: "bg-rose-100 text-rose-700" },
  no_owner: { label: "담당자 없음", style: "bg-violet-100 text-violet-700" },
  no_frontmatter: { label: "형식 미비", style: "bg-orange-100 text-orange-700" },
};

// 생성기·런타임이 소유하는 디렉토리 — 손으로 고쳐도 재생성 시 사라진다
const GENERATED = new Set(["bin_definitions", "test_program_specs", "test_item_ontology",
  "equipment_manuals", "system_errors", "issue_reports", "glossary", "golden"]);

type SortKey = "source" | "retrievals" | "revised_at";

/** 위키에 실제로 들어 있는 문서 전체 — 등급·담당자·검색 실적을 한 표에서. */
export default function KnowledgeTable({ onOpen, activePath }: { onOpen: (path: string) => void; activePath: string | null }) {
  const { data, isLoading } = useDocsHealth(30);
  const [q, setQ] = useState("");
  const [conf, setConf] = useState<Confidence | "">("");
  const [sort, setSort] = useState<SortKey>("retrievals");

  const rows = useMemo(() => {
    let r = data?.docs ?? [];
    if (q.trim()) {
      const needle = q.trim().toLowerCase();
      r = r.filter((d) => d.source.toLowerCase().includes(needle) || (d.category ?? "").toLowerCase().includes(needle));
    }
    if (conf) r = r.filter((d) => d.confidence === conf);
    return [...r].sort((a, b) =>
      sort === "retrievals" ? b.retrievals - a.retrievals
        : sort === "revised_at" ? (b.revised_at ?? "").localeCompare(a.revised_at ?? "")
        : a.source.localeCompare(b.source));
  }, [data, q, conf, sort]);

  if (isLoading) return <div className="flex justify-center py-10"><Spinner /></div>;
  if (!data) return null;

  const counted = (c: Confidence) => data.docs.filter((d) => d.confidence === c).length;

  return (
    <div className="space-y-4 p-6">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-2">문서 <b>{data.doc_count}</b>건</div>
        {(["high", "medium", "low"] as Confidence[]).map((c) => (
          <button key={c} onClick={() => setConf(conf === c ? "" : c)}
                  className={`rounded-xl border px-3 py-2 ${conf === c ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-white"}`}>
            <ConfidenceChip value={c} /> <b className="ml-1">{counted(c)}</b>
          </button>
        ))}
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="경로·분류 검색"
               className="ml-auto w-56 rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-400" />
        <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)}
                className="rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-400">
          <option value="retrievals">검색 횟수순</option>
          <option value="revised_at">개정일순</option>
          <option value="source">경로순</option>
        </select>
      </div>

      <p className="text-xs text-slate-400">
        최근 30일 검색 실적 기준. <b>미검색</b>은 한 번도 답변 근거가 되지 않은 문서, <b>오래됨</b>은 개정일이 지난 문서입니다.
        생성물로 표시된 문서는 생성기가 만들므로 직접 수정하면 다음 재생성 때 사라집니다.
        <b className="ml-1 text-slate-500">행을 클릭하면 문서 본문과 링크가 열립니다.</b>
      </p>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[880px] text-sm">
          <thead className="border-b border-slate-200 text-left text-xs text-slate-400">
            <tr>
              <th className="py-2 pr-3">문서</th><th className="pr-3">종류</th><th className="pr-3">신뢰도</th>
              <th className="pr-3">담당자</th><th className="pr-3">개정일</th>
              <th className="pr-3 text-right">검색</th><th className="pr-3 text-right">👎</th><th>상태</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => {
              const generated = GENERATED.has(d.category);
              return (
                <tr key={d.source}
                    onClick={() => onOpen(d.source)}
                    className={`cursor-pointer border-b border-slate-100 align-top ${activePath === d.source ? "bg-blue-50" : "hover:bg-slate-50"}`}>
                  <td className="py-2 pr-3">
                    <div className="font-medium text-slate-800">{d.source}</div>
                    <div className="text-xs text-slate-400">
                      {d.category}
                      {generated && <span className="ml-1 rounded bg-slate-100 px-1 text-[10px] text-slate-500">생성물</span>}
                    </div>
                  </td>
                  <td className="pr-3 text-xs text-slate-500">{d.doc_type || "–"}</td>
                  <td className="pr-3">{d.confidence ? <ConfidenceChip value={d.confidence} compact /> : "–"}</td>
                  <td className="pr-3 text-xs text-slate-500">{d.owner || "–"}</td>
                  <td className="pr-3 whitespace-nowrap text-xs text-slate-500">{d.revised_at}</td>
                  <td className="pr-3 text-right tabular-nums">{d.retrievals}</td>
                  <td className="pr-3 text-right tabular-nums text-rose-600">{d.down_turns || ""}</td>
                  <td>
                    <div className="flex flex-wrap gap-1">
                      {d.flags.map((f) => (
                        <span key={f} className={`rounded-full px-2 py-0.5 text-xs ${FLAG_LABEL[f]?.style ?? "bg-slate-100 text-slate-600"}`}>
                          {FLAG_LABEL[f]?.label ?? f}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {rows.length === 0 && <p className="py-8 text-center text-sm text-slate-400">조건에 맞는 문서가 없습니다.</p>}
      </div>
      <p className="text-xs text-slate-400">최근 검색 {rows.reduce((n, d) => n + d.retrievals, 0)}회 · 표시 {rows.length}건</p>
    </div>
  );
}
