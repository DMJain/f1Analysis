import Link from "next/link";
import { Icons } from "@f1/ui";
import { pipeline } from "../../../lib/pipeline";
import { Chip } from "../../ui/chip";
import { CalibrationReport, type Calibration } from "../[id]/calibration";
import css from "./page.module.css";

export const dynamic = "force-dynamic";

type Side = { status: string; score: number | null; one_liner: string | null; paragraph: string | null; review: unknown } | null;
type Row = { kind: string; subject: string; session: string; name: string | null; a: Side; b: Side; changed: string[] };
type Run = { id: number; season: number; round: number; version: number; status: string; reason: string; model: string | null; roles?: Record<string, { model: string; preset: string }> };

const diff = (a: Side, b: Side) => {
  if (a?.score == null || b?.score == null) return "";
  const d = Math.round((b.score - a.score) * 10) / 10;
  return d > 0 ? `+${d.toFixed(1)}` : d < 0 ? `−${(-d).toFixed(1)}` : "0";
};

// Two versions of a round side by side: who judged (council and Chair models), scores with their difference and reasons, the
// fields that differ highlighted, and each run's calibration report when the round is a calibration race.
export default async function Compare({ searchParams }: { searchParams: Promise<{ a?: string; b?: string }> }) {
  const { a, b } = await searchParams;
  if (!Number.isInteger(Number(a)) || !Number.isInteger(Number(b))) {
    return <main className={css.page}><p className={css.empty}>Pick two runs to compare: open a round and use Compare in its header.</p></main>;
  }
  const { a: ra, b: rb, rows } = await pipeline<{ a: Run; b: Run; rows: Row[] }>(`/runs/compare?a=${Number(a)}&b=${Number(b)}`);
  const calibration = await Promise.all([ra, rb].map((r) => pipeline<Calibration>(`/runs/${r.id}/calibration`).catch(() => null))); // 404: not a calibration round
  const models = (r: Run) => r.roles?.chair ? `council ${r.roles.council_member?.model ?? r.model ?? "?"} · Chair ${r.roles.chair.model}` : `model ${r.model ?? "default"}`;
  const head = (r: Run) => (
    <span className={css.side}>
      <Link href={`/runs/${r.id}`}>v{r.version} <span>({r.reason})</span></Link> <Chip status={r.status} /> <span className={css.models}>{models(r)}</span>
    </span>
  );
  const cell = (s: Side, row: Row, f: "score" | "one_liner") => {
    const text = s === null ? "missing" : f === "score" ? (s.status === "rated" ? String(s.score) : s.status) : s.one_liner ?? "";
    const review = s?.review ? " (owner action)" : "";
    return <td className={`${f === "score" ? css.num : css.liner} ${row.changed.length ? css.changed : ""}`}>{text}{f === "score" ? review : ""}</td>;
  };
  const differ = rows.filter((r) => r.changed.length).length;
  return (
    <main className={css.page}>
      <header className={css.head}>
        <h1 className={css.h}>{ra.season} round {ra.round}</h1>
        {head(ra)} <Icons.ArrowRight size={16} /> {head(rb)}
        <p className={css.meta}>{differ} of {rows.length} ratings differ (highlighted)</p>
      </header>
      <section className={css.panel}>
        <table aria-label={`Scores, run ${ra.id} against run ${rb.id}`}>
          <thead>
            <tr><th scope="col">Rating</th><th scope="col">Score A</th><th scope="col">Score B</th><th scope="col">Difference</th><th scope="col">Reason A</th><th scope="col">Reason B</th><th scope="col">Differs in</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={`${r.kind}-${r.subject}-${r.session}`}>
                <th scope="row" className={css.who}>{r.kind} {r.name ?? r.subject} · {r.session}</th>
                {cell(r.a, r, "score")}{cell(r.b, r, "score")}
                <td className={`${css.num} ${r.changed.includes("score") ? css.changed : ""}`}>{diff(r.a, r.b)}</td>
                {cell(r.a, r, "one_liner")}{cell(r.b, r, "one_liner")}
                <td>{r.changed.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <div className={css.pair}>
        {[ra, rb].map((r, i) => (
          <section key={r.id} className={css.panel} aria-labelledby={`cal-${r.id}`}>
            <h2 id={`cal-${r.id}`} className={css.h2}>Calibration, run {r.id}</h2>
            {calibration[i] ? <CalibrationReport report={calibration[i]!} /> : <p className={css.empty}>Not a calibration round: no calibration files for it.</p>}
          </section>
        ))}
      </div>
    </main>
  );
}
