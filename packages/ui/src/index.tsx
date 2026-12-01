// Shared UI components for admin and site. Raw TSX: each Next app lists @f1/ui in transpilePackages.
import s from "./ui.module.css";

const COLORS = { pass: "#1a7f37", warn: "#9a6700", fail: "#cf222e" } as const;

export function StatusBadge({ status }: { status: keyof typeof COLORS }) {
  return <strong style={{ color: COLORS[status] }}>{status}</strong>;
}

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

// Any JSON value, readable: lists of records as tables, records as definition lists.
export function Value({ value }: { value: Json }) {
  if (value === null || value === undefined) return <em className={s.unknown}>unknown</em>;
  if (Array.isArray(value)) {
    if (!value.length) return <span className={s.none}>none</span>;
    if (value.every((v) => v !== null && typeof v === "object" && !Array.isArray(v))) {
      const rows = value as { [key: string]: Json }[];
      const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      return (
        <div className={s.scroll}><table className={s.table}>
          <thead>
            <tr>{cols.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>{cols.map((c) => <td key={c}><Value value={r[c] ?? null} /></td>)}</tr>
            ))}
          </tbody>
        </table></div>
      );
    }
    return <>{value.map((v, i) => <span key={i}>{i > 0 && ", "}<Value value={v} /></span>)}</>;
  }
  if (typeof value === "object") {
    return (
      <dl className={s.dl}>
        {Object.entries(value).map(([k, v]) => (
          <div key={k} className={s.row}>
            <dt className={s.dt}>{k}</dt>
            <dd className={s.dd}><Value value={v} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <>{String(value)}</>;
}

// The season view (pipeline season.view): per driver median, best 3, consistency (IQR) and pattern flags; NR apart. No combined number.
export type SeasonDriver = {
  driver: string; name: string; median: number | null; consistency: number | null; nr: number[];
  rounds: { round: number; team: string | null; status: string; score: number | null }[];
  best: { round: number; score: number }[];
  patterns: { mistake: string; count: number; rounds: number[] }[];
};
export type SeasonViewData = { season: number; published: number; note: string | null; drivers: SeasonDriver[] };

export function SeasonView({ view }: { view: SeasonViewData }) {
  return (
    <section className={s.season}>
      <h2 className={s.title}>Season view</h2>
      <p className={s.lede}>From {view.published} published round(s). Median, best 3 and consistency (interquartile range; lower is steadier), never one combined number.</p>
      {view.note && <p role="note" className={s.note}>{view.note}</p>}
      {view.drivers.length > 0 && (
        <div className={s.scroll}><table className={s.table}>
          <thead><tr><th>Driver</th><th>Median</th><th>Best 3</th><th>Consistency</th><th>Patterns</th><th>NR weekends</th><th>Team by round</th></tr></thead>
          <tbody>
            {view.drivers.map((d) => (
              <tr key={d.driver}>
                <td>{d.name}</td>
                <td className={s.num}>{d.median ?? "none"}</td>
                <td>{d.best.map((b) => `R${b.round} ${b.score}`).join(", ")}</td>
                <td className={d.consistency === null ? s.pencil : s.num}>{d.consistency ?? "too few rounds"}</td>
                <td>{d.patterns.map((p) => `${p.mistake} ×${p.count} (R${p.rounds.join(", R")})`).join("; ") || "none"}</td>
                <td>{d.nr.length ? d.nr.map((r) => `R${r}`).join(", ") : "none"}</td>
                <td>{d.rounds.map((r) => `R${r.round} ${r.team ?? "?"}`).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

export * from "./palette";
export * as Icons from "./icons";
