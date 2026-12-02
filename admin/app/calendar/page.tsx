import { pipeline } from "../../lib/pipeline";
import Link from "next/link";
import { SeasonView, countryTheme, themeVars, type SeasonViewData } from "@f1/ui";
import { queueRounds, rebuildSeasonDossier, saveObservations } from "../runs/actions";
import { Monitor } from "../runs/monitor";
import { Chip } from "../ui/chip";
import { places } from "../ui/places";
import type { Snapshot } from "../ui/runs";
import { RunSelected } from "./run-selected";
import css from "./page.module.css";

type Round = {
  season: number;
  round: number;
  name: string;
  date: string;
  circuit_name: string;
  country: string | null;
  sprint: "sprint_qualifying" | "sprint_shootout" | null;
  selectable: boolean;
  run: { id: number; version: number; status: string; audit_open: number } | null;
  observations: string;
};

const SPRINT = { sprint_qualifying: "Sprint (sprint qualifying)", sprint_shootout: "Sprint (shootout)" };
const COUNT_ORDER = ["published", "needs_review", "failed", "paused_offline", "paused_limit", "running", "queued", "cancelled", "superseded", "none"];
const COUNT_LABEL: Record<string, string> = {
  published: "published", needs_review: "need review", failed: "failed", paused_offline: "paused offline", paused_limit: "paused at the usage limit",
  running: "running", queued: "queued", cancelled: "cancelled", superseded: "superseded", none: "not run",
};
const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

type Dossier = { status: "none" | "building" | "ready" | "failed"; error: string | null; built_at: string | null; claims: unknown[]; dropped: unknown[] };

// One line on the season's dossier: built once per season before its first run, rebuilt on demand.
function dossierLine(d: Dossier) {
  const built = d.built_at ? `${d.claims.length} claims (${d.dropped.length} dropped by the source rules), built ${DATE.format(new Date(d.built_at))}` : "not built yet: the first run builds it";
  return `Season dossier: ${d.status === "building" ? "rebuilding… " : ""}${built}${d.status === "failed" ? ` · last rebuild failed: ${d.error}` : ""}`;
}

export default async function Calendar({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const thisYear = new Date().getUTCFullYear();
  const season = Number((await searchParams).season ?? thisYear);
  const seasons = Array.from({ length: thisYear - 2010 + 1 }, (_, i) => thisYear - i);
  const { rounds } = await pipeline<{ rounds: Round[] }>(`/calendar/${season}`);
  const view = await pipeline<SeasonViewData>(`/seasons/${season}/view`);
  const dossier = await pipeline<Dossier>(`/seasons/${season}/dossier`);
  const snap = await pipeline<Snapshot>("/queue");
  const names = { ...(await places([...snap.queue, ...snap.stopped].map((r) => r.season).filter((s) => s !== season))),
    ...Object.fromEntries(rounds.map((r) => [`${r.season}-${r.round}`, { name: r.name, country: r.country }])) };
  const counts = rounds.reduce<Record<string, number>>((c, r) => ({ ...c, [r.run?.status ?? "none"]: (c[r.run?.status ?? "none"] ?? 0) + 1 }), {});

  return (
    <main className={css.page}>
      <Monitor places={names} />

      <div className={css.wallhead}>
        <h1 className={css.h}>{season} season</h1>
        <form className={css.season}>
          <label className="visually-hidden" htmlFor="season">Season</label>
          <select id="season" name="season" defaultValue={season}>
            {seasons.map((s) => <option key={s}>{s}</option>)}
          </select>
          <button type="submit">Show</button>
        </form>
        <p className={css.counts}>
          {COUNT_ORDER.filter((k) => counts[k]).map((k) => `${counts[k]} ${COUNT_LABEL[k]}`).join(" · ")}
        </p>
        <p className={css.counts}>{dossierLine(dossier)}</p>
        <div className={css.actions}>
          <form action={rebuildSeasonDossier.bind(null, season)}>
            <button type="submit">Rebuild season dossier</button>
          </form>
          <RunSelected form="queue-form" />
          <button type="submit" form="queue-form" name="all" value="1">Run every round</button>
        </div>
      </div>

      <form id="queue-form" action={queueRounds}>
        {rounds.length === 0 ? (
          <p className={css.empty}>No rounds on the {season} calendar yet. The schedule appears here once it is published.</p>
        ) : (
          <ol className={css.wall}>
            {rounds.map((r) => (
              <li key={r.round} className={css.tile} data-off={!r.selectable || undefined}>
                <label className={css.head}>
                  <span className={css.num} style={themeVars(countryTheme(r.country))}>R{r.round}</span>
                  <input type="checkbox" name="round" value={`${r.season}-${r.round}`} disabled={!r.selectable} aria-label={`Select ${r.name}`} />
                  <span className={css.name} title={r.name}>{r.name.replace(/ Grand Prix$/, "")}</span>
                </label>
                <div className={css.meta}>
                  {r.run ? (
                    <Link href={`/runs/${r.run.id}`} className={css.runlink}>
                      <Chip status={r.run.status} /> v{r.run.version}
                    </Link>
                  ) : r.selectable ? <Chip status="none" /> : <Chip tone="muted">upcoming</Chip>}
                  {r.run && r.run.audit_open > 0 && <Chip tone="audit">{r.run.audit_open} open</Chip>}
                  <span className={css.date}>{DATE.format(new Date(r.date))}</span>
                </div>
                <p className={css.where}>
                  {r.circuit_name}{r.country && `, ${r.country}`}{r.sprint && ` · ${SPRINT[r.sprint]}`}
                </p>
                {r.selectable && <input type="hidden" name="selectable" value={`${r.season}-${r.round}`} />}
                <details className={css.notes}>
                  <summary>Notes{r.observations && " (1)"}</summary>
                  <textarea name={`obs-${r.season}-${r.round}`} defaultValue={r.observations} rows={3} aria-label={`Observations for ${r.name}`}
                    placeholder="Optional notes: hints for research" />
                  <button type="submit" formAction={saveObservations.bind(null, `${r.season}-${r.round}`)}>Save notes</button>
                </details>
              </li>
            ))}
          </ol>
        )}
      </form>

      <div className={css.seasonView}>
        <SeasonView view={view} />
      </div>
    </main>
  );
}
