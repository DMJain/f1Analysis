import Link from "next/link";
import { pipeline } from "../../lib/pipeline";
import { RunButton } from "../runs/monitor";
import { Chip } from "../ui/chip";
import { places } from "../ui/places";
import { current, type RunRow } from "../ui/runs";
import css from "./page.module.css";

export const dynamic = "force-dynamic";

const FILTERS = [
  { key: "review", label: "Needs review", statuses: ["needs_review"] },
  { key: "active", label: "In progress", statuses: ["queued", "running", "paused_offline", "paused_limit"] },
  { key: "stopped", label: "Stopped", statuses: ["failed", "cancelled"] },
  { key: "published", label: "Published", statuses: ["published"] },
  { key: "all", label: "All", statuses: null },
];
const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

// One row per round that has ever run, across every season: what it is now, and what to do with it.
export default async function Inbox({ searchParams }: { searchParams: Promise<{ show?: string }> }) {
  const { show } = await searchParams;
  const { runs } = await pipeline<{ runs: RunRow[] }>("/runs");
  const grouped = new Map<string, RunRow[]>();
  for (const r of runs) grouped.set(`${r.season}-${r.round}`, [...(grouped.get(`${r.season}-${r.round}`) ?? []), r]);
  const rounds = [...grouped].map(([key, versions]) => ({ key, versions, now: current(versions) }));
  const names = await places(runs.map((r) => r.season));
  const of = (statuses: string[] | null) => rounds.filter((r) => !statuses || statuses.includes(r.now.status));
  const filter = FILTERS.find((f) => f.key === show) ?? (of(["needs_review"]).length ? FILTERS[0] : FILTERS.at(-1)!);
  const shown = of(filter.statuses);
  const seasons = [...new Set(shown.map((r) => r.now.season))];

  return (
    <main className={css.page}>
      <h1 className={css.title}>Inbox</h1>
      <nav className={css.filters} aria-label="Filter rounds">
        {FILTERS.map((f) => (
          <Link key={f.key} href={`/inbox?show=${f.key}`} aria-current={f === filter ? "page" : undefined}>
            {f.label} <b>{of(f.statuses).length}</b>
          </Link>
        ))}
      </nav>
      {shown.length === 0 && (
        <p className={css.empty}>
          {rounds.length === 0 ? <>Nothing has run yet. Tick rounds on the <Link href="/calendar">Calendar</Link> and run them.</> : `No rounds under “${filter.label}”.`}
        </p>
      )}
      {seasons.map((season) => (
        <section key={season} className={css.season} aria-labelledby={`s${season}`}>
          <h2 id={`s${season}`}>{season} <Link href={`/calendar?season=${season}`}>calendar</Link></h2>
          <table>
            <thead><tr><th>Round</th><th>Grand Prix</th><th>Status</th><th>Latest version</th><th>Run on</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
            <tbody>
              {shown.filter((r) => r.now.season === season).map(({ key, versions, now }) => {
                const ready = ["failed", "cancelled"].includes(now.status) && versions.find((v) => ["needs_review", "published"].includes(v.status));
                return (
                  <tr key={key}>
                    <td className={css.num}>R{now.round}</td>
                    <td>
                      <Link href={`/runs/${now.id}`} className={css.name}>{names[key]?.name ?? `Round ${now.round}`}</Link>
                      {now.error && ["failed", "paused_offline", "paused_limit"].includes(now.status) && <span className={css.error} title={now.error}>{now.error}</span>}
                      {ready && <span className={css.note}><Link href={`/runs/${ready.id}`}>v{ready.version} has results</Link></span>}
                    </td>
                    <td><Chip status={now.status} /> {now.audit_open > 0 && <Chip tone="audit">{now.audit_open} open</Chip>}</td>
                    <td className={css.num}>v{now.version}{versions.length > 1 && <span className={css.of}> · {versions.length} versions</span>}</td>
                    <td className={css.num}>{DATE.format(new Date(now.created_at))}</td>
                    <td className={css.act}>
                      <RunButton run={now} />
                      <Link href={`/runs/${now.id}`}>{now.status === "needs_review" ? "Review" : "Open"}</Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ))}
    </main>
  );
}
