import Link from "next/link";
import { Icons } from "@f1/ui";
import { pipeline } from "../../../../lib/pipeline";
import { Chip } from "../../../ui/chip";
import css from "./page.module.css";

type Source = { url: string; tier: number; outlet: string; outlet_country: string | null; quote: string; flags: string[]; counted: boolean; rejected: string | null };
type Finding = {
  id: string;
  origin: "research" | "owner";
  kind: "fact" | "claim";
  statement: string;
  question: string | null;
  tier: number | null;
  status: "verified" | "unverified";
  reasons: string[];
  sources: Source[];
  used_by: { step: string; subject: string }[];
};

// Sources tab: every finding of a run. Unverified findings are listed here but never used in scoring or published.
export default async function Sources({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  if (!Number.isInteger(id)) throw new Error("bad run id");
  const { findings } = await pipeline<{ findings: Finding[] }>(`/runs/${id}/findings`);
  const verified = findings.filter((f) => f.status === "verified").length;
  return (
    <main className={css.page}>
      <header className={css.head}>
        <Link href={`/runs/${id}`} className={css.back}><Icons.ArrowLeft size={16} /> Run {id}</Link>
        <h1 className={css.h}>Sources</h1>
        <p className={css.meta}>{findings.length} findings · {verified} verified · {findings.length - verified} unverified (never scored or published)</p>
      </header>
      <section className={css.panel}>
        {findings.length === 0 ? (
          <p className={css.empty}>No findings for this run yet: research hasn&apos;t run, or found nothing.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Id</th>
                <th>Finding</th>
                <th>Kind</th>
                <th>Tier</th>
                <th>Status</th>
                <th>Sources</th>
                <th>Used by</th>
              </tr>
            </thead>
            <tbody>
              {findings.map((f) => (
                <tr key={f.id} data-unverified={f.status !== "verified" || undefined}>
                  <td className={css.id}>{f.id}</td>
                  <td className={css.statement}>
                    {f.statement}
                    {f.origin === "owner" && <em> (owner observation)</em>}
                  </td>
                  <td>{f.kind}</td>
                  <td className={css.num}>{f.tier ?? "?"}</td>
                  <td>
                    <Chip tone={f.status === "verified" ? "published" : "paused"}>{f.status}</Chip>
                    {f.reasons.length > 0 && (
                      <ul className={css.reasons}>
                        {f.reasons.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    )}
                  </td>
                  <td>
                    <ul className={css.sources}>
                      {f.sources.map((s) => (
                        <li key={s.url} className={s.counted ? undefined : css.notCounted}>
                          <a href={s.url} rel="noreferrer">{s.outlet}</a> (Tier {s.tier}
                          {s.outlet_country && `, ${s.outlet_country}`}){s.flags.length > 0 && ` [${s.flags.join(", ")}]`}
                        </li>
                      ))}
                    </ul>
                  </td>
                  <td className={css.used}>{f.used_by.map((u) => `${u.step} ${u.subject}`).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
