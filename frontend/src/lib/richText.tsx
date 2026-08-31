/**
 * Minimal markdown-lite renderer for chat answers — just **bold** and the
 * "_(...)_ " offline-fallback note line. Deliberately NOT a general inline
 * `_..._` italic regex: our text is full of underscored identifiers
 * (test_item_ontology, VTH_P1, 8D_bin7_probe_card_wear_2, ...) and a naive
 * `_(.+?)_` pattern would eat pieces of those. The note line is matched as a
 * whole line instead, which sidesteps that ambiguity entirely.
 */
export function renderRichText(text: string): React.ReactNode {
  const lines = text.split("\n");
  return lines.map((line, i) => {
    const trimmed = line.trim();
    const isNote = trimmed.startsWith("_(") && trimmed.endsWith(")_");
    const node = isNote ? (
      <span className="mt-1 block text-xs text-slate-400">{trimmed.slice(2, -2)}</span>
    ) : (
      <span>{renderInlineBold(line)}</span>
    );
    return (
      <span key={i}>
        {node}
        {i < lines.length - 1 ? "\n" : null}
      </span>
    );
  });
}

function renderInlineBold(line: string): React.ReactNode {
  const parts = line.split(/(\*\*.+?\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={i} className="font-semibold text-slate-900">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}
