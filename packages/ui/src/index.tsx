// Shared UI components for admin and site. Raw TSX: each Next app lists @f1/ui in transpilePackages.

const COLORS = { pass: "#1a7f37", warn: "#9a6700", fail: "#cf222e" } as const;

export function StatusBadge({ status }: { status: keyof typeof COLORS }) {
  return <strong style={{ color: COLORS[status] }}>{status}</strong>;
}

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

// Any JSON value, readable: lists of records as tables, records as definition lists.
export function Value({ value }: { value: Json }) {
  if (value === null || value === undefined) return <em>unknown</em>;
  if (Array.isArray(value)) {
    if (!value.length) return <>none</>;
    if (value.every((v) => v !== null && typeof v === "object" && !Array.isArray(v))) {
      const rows = value as { [key: string]: Json }[];
      const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      return (
        <table>
          <thead>
            <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>{cols.map((c) => <td key={c}><Value value={r[c] ?? null} /></td>)}</tr>
            ))}
          </tbody>
        </table>
      );
    }
    return <>{value.map((v, i) => <span key={i}>{i > 0 && ", "}<Value value={v} /></span>)}</>;
  }
  if (typeof value === "object") {
    return (
      <dl>
        {Object.entries(value).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd><Value value={v} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <>{String(value)}</>;
}
