import { Chip, Plate } from "../../ui/chip";
import { orDash, signed } from "../../ui/numbers";
import css from "./page.module.css";

type Score = number | "NR" | null;
type Verdict = [number, number] | "NR" | null;
export type CalibrationRow = {
  kind: "driver" | "team" | "race"; subject: string; name: string; run: Score; median: number | null; low: number | null; high: number | null;
  models: number; nr: number; verdict: Verdict; offset: number | null; within: boolean | null; within_verdict: boolean | null;
};
export type Calibration = {
  season: number; round: number; run_id: number; models: string[]; rows: CalibrationRow[];
  within: { count: number; of: number; share: number | null }; mean_offset: number | null; misses: CalibrationRow[];
  teams_within?: { count: number; of: number }; verdict_misses?: CalibrationRow[];
};

const KINDS: [CalibrationRow["kind"], string][] = [["driver", "Drivers (weekend)"], ["team", "Teams"], ["race", "The race"]];
const verdictText = (v: Verdict) => (v === null ? "—" : v === "NR" ? "NR" : v[0] === v[1] ? `about ${v[0]}` : `${v[0]} to ${v[1]}`);
const runPlate = (s: Score) => (s === null ? <span className={css.hint}>not rated</span> : <Plate score={s === "NR" ? null : s} />);
const within = (w: boolean | null) => (w === null ? <span className={css.hint}>—</span> : w ? <Chip tone="published">within</Chip> : <Chip tone="failed">outside</Chip>);

// The run against the six chat models' calibration tables and verdicts.md (spec: Calibration comparison).
// Within = run score within one point (inclusive) of the six-model median; an NR against a number is a miss unless the verdict says NR.
export function CalibrationReport({ report }: { report: Calibration }) {
  const { within: w } = report;
  return (
    <div className={css.stack}>
      <p>
        <b>{w.count} of {w.of}</b> drivers within one point of the six-model median
        {w.share !== null && <> ({Math.round(w.share * 100)}%)</>}
        {report.mean_offset !== null && <>; mean offset {signed(report.mean_offset)}</>}.
      </p>
      {report.teams_within && <p><b>{report.teams_within.count} of {report.teams_within.of}</b> teams within one point of the six-model median.</p>}
      {report.verdict_misses && (
        <p>
          Verdicts missed: {report.verdict_misses.length === 0 ? "none" : report.verdict_misses.map((m) => `${m.name} ${m.run}`).join(", ")}.
        </p>
      )}
      {report.misses.length > 0 && (
        <p>Biggest misses: {report.misses.map((m) => `${m.name} ${m.offset === null ? String(m.run) : signed(m.offset)}`).join(", ")}.</p>
      )}
      {KINDS.map(([kind, title]) => {
        const rows = report.rows.filter((r) => r.kind === kind);
        if (rows.length === 0) return null;
        return (
          <details key={kind} open={kind === "driver"}>
            <summary>{title} ({rows.length})</summary>
            <table>
              <thead>
                <tr>
                  <th scope="col">Who</th><th scope="col">Run</th><th scope="col">Median</th><th scope="col">Range</th>
                  <th scope="col">Off by</th><th scope="col">Verdict</th><th scope="col">Median check</th><th scope="col">Verdict check</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.subject}>
                    <td>{r.name}</td>
                    <td>{runPlate(r.run)}</td>
                    <td className={css.num}>{orDash(r.median)}</td>
                    <td className={css.num}>{orDash(r.low)}–{orDash(r.high)}{r.nr > 0 && <span className={css.hint}> ({r.nr} NR)</span>}</td>
                    <td className={css.num}>{r.offset === null ? "—" : signed(r.offset)}</td>
                    <td>{verdictText(r.verdict)}</td>
                    <td>{within(r.within)}</td>
                    <td>{within(r.within_verdict)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        );
      })}
      <p className={css.hint}>Models: {report.models.join(", ")}.</p>
    </div>
  );
}
