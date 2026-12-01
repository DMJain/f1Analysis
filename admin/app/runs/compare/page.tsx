import Link from "next/link";
import { Icons } from "@f1/ui";
import { pipeline } from "../../../lib/pipeline";
import { Chip } from "../../ui/chip";
import css from "./page.module.css";

export const dynamic = "force-dynamic";

type Side = { status: string; score: number | null; one_liner: string | null; paragraph: string | null; review: unknown } | null;
type Row = { kind: string; subject: string; session: string; name: string | null; a: Side; b: Side; changed: string[] };
type Run = { id: number; season: number; round: number; version: number; status: string; reason: string };

// Two versions of a round side by side: scores and reasons, with the fields that differ highlighted.
export default async function Compare({ searchParams }: { searchParams: Promise<{ a?: string; b?: string }> }) {
  const { a, b } = await searchParams;
  if (!Number.isInteger(Number(a)) || !Number.isInteger(Number(b))) {
    return <main className={css.page}><p className={css.empty}>Pick two runs to compare: open a round and use Compare in its header.</p></main>;
  }
  const { a: ra, b: rb, rows } = await pipeline<{ a: Run; b: Run; rows: Row[] }>(`/runs/compare?a=${Number(a)}&b=${Number(b)}`);
  const head = (r: Run) => <Link href={`/runs/${r.id}`} className={css.side}>v{r.version} <span>({r.reason})</span> <Chip status={r.status} /></Link>;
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
        <table>
          <thead>
            <tr><th>Rating</th><th>Score A</th><th>Score B</th><th>Reason A</th><th>Reason B</th><th>Differs in</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={`${r.kind}-${r.subject}-${r.session}`}>
                <td className={css.who}>{r.kind} {r.name ?? r.subject} · {r.session}</td>
                {cell(r.a, r, "score")}{cell(r.b, r, "score")}{cell(r.a, r, "one_liner")}{cell(r.b, r, "one_liner")}
                <td>{r.changed.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
