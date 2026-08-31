import type { ReactNode } from "react";

/**
 * 위키 문서 본문 렌더러. 목표는 하나 — `[[링크]]`를 눌러 문서 사이를 이동하는 것.
 * 그래서 제목·목록·표·굵게·인라인 코드까지만 다루고 이탤릭은 뺐다. 이 위키의 본문은
 * 밑줄 붙은 식별자(test_item_ontology, VTH_P1, 8D_bin7_...)로 가득해서 `_..._` 패턴이
 * 그것들을 잘라먹는다 (lib/richText.tsx가 같은 이유로 이탤릭을 피한다).
 */
export default function WikiBody({ markdown, onOpen }: { markdown: string; onOpen: (slug: string) => void }) {
  // 마크다운은 빈 줄까지를 한 단락으로 본다. 줄 단위로 처리하면 줄바꿈을 넘어가는
  // **굵게**가 짝을 못 찾아 `**`가 그대로 노출되므로, 이어지는 줄을 먼저 합친다.
  const lines = markdown.split("\n");
  const out: ReactNode[] = [];
  let table: string[][] | null = null;
  let list: ReactNode[] | null = null;
  let para: string[] | null = null;
  let quote: string[] | null = null;

  const flushTable = () => {
    if (!table) return;
    const [head, ...rows] = table;
    out.push(
      <div key={`t${out.length}`} className="my-3 overflow-x-auto">
        <table className="w-full min-w-[420px] text-xs">
          <thead className="border-b border-slate-200 text-left text-slate-500">
            <tr>{head.map((c, i) => <th key={i} className="py-1.5 pr-3 font-medium">{inline(c, onOpen)}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-b border-slate-100">
                {r.map((c, j) => <td key={j} className="py-1.5 pr-3 align-top text-slate-700">{inline(c, onOpen)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>,
    );
    table = null;
  };
  const flushList = () => {
    if (!list) return;
    out.push(<ul key={`l${out.length}`} className="my-2 list-disc space-y-1 pl-5 text-sm text-slate-700">{list}</ul>);
    list = null;
  };
  const flushPara = () => {
    if (!para) return;
    out.push(<p key={`p${out.length}`} className="my-2 text-sm leading-relaxed text-slate-700">{inline(para.join(" "), onOpen)}</p>);
    para = null;
  };
  const flushQuote = () => {
    if (!quote) return;
    out.push(
      <blockquote key={`q${out.length}`} className="my-2 border-l-2 border-slate-300 bg-slate-50 py-1.5 pl-3 text-xs text-slate-600">
        {inline(quote.join(" "), onOpen)}
      </blockquote>,
    );
    quote = null;
  };
  const flushAll = () => { flushTable(); flushList(); flushPara(); flushQuote(); };

  lines.forEach((raw, i) => {
    const t = raw.trim();

    if (t.startsWith("|") && t.endsWith("|")) {
      flushList(); flushPara(); flushQuote();
      const cells = t.slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^-+$/.test(c.replace(/:/g, "")))) return;   // 구분선
      (table ??= []).push(cells);
      return;
    }
    flushTable();

    if (t.startsWith("> ")) { flushList(); flushPara(); (quote ??= []).push(t.slice(2)); return; }
    flushQuote();

    if (t.startsWith("- ")) {
      flushPara();
      (list ??= []).push(<li key={i}>{inline(t.slice(2), onOpen)}</li>);
      return;
    }
    flushList();

    if (!t) { flushPara(); return; }

    const heading = /^(#{1,3})\s+(.*)$/.exec(t);
    if (heading) {
      flushPara();
      const [, hashes, text] = heading;
      const cls = hashes.length === 1
        ? "text-base font-semibold text-slate-900"
        : hashes.length === 2
          ? "mt-5 border-b border-slate-100 pb-1 text-sm font-semibold text-slate-900"
          : "mt-4 text-sm font-semibold text-slate-800";
      out.push(<p key={i} className={cls}>{inline(text, onOpen)}</p>);
      return;
    }
    if (/^\d+\.\s/.test(t)) {
      flushPara();
      out.push(<p key={i} className="pl-4 text-sm text-slate-700">{inline(t, onOpen)}</p>);
      return;
    }
    (para ??= []).push(t);
  });
  flushAll();
  return <div>{out}</div>;
}

/** `[[링크]]` `[[링크|표시]]` `**굵게**` `` `코드` `` 만 처리한다. */
function inline(text: string, onOpen: (slug: string) => void): ReactNode {
  const parts: ReactNode[] = [];
  const re = /\[\[([^\]|]+)(?:\|([^\]]*))?\]\]|\*\*([^*]+)\*\*|`([^`]+)`/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    if (m[1] !== undefined) {
      const slug = m[1].trim();
      parts.push(
        <button key={k++} onClick={() => onOpen(slug)}
                className="rounded bg-blue-50 px-1 text-blue-700 underline decoration-blue-300 hover:bg-blue-100">
          {m[2]?.trim() || slug.split("/").pop()}
        </button>,
      );
    } else if (m[3] !== undefined) {
      parts.push(<b key={k++} className="font-semibold text-slate-900">{m[3]}</b>);
    } else if (m[4] !== undefined) {
      parts.push(<code key={k++} className="rounded bg-slate-100 px-1 text-[0.85em] text-slate-700">{m[4]}</code>);
    }
    last = re.lastIndex;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}
