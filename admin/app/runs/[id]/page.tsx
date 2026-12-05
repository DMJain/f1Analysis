import Link from "next/link";
import { Icons, countryTheme, teamName, teamStripe, themeVars } from "@f1/ui";
import { pipeline } from "../../../lib/pipeline";
import { Chip, Plate } from "../../ui/chip";
import { STATE_LABEL, stageLabel, type RunRow, type StageRow } from "../../ui/runs";
import { exportScript, publishRun, rerun, reviewAction } from "../actions";
import { Breakdown, humanise } from "./breakdown";
import { CalibrationReport, type Calibration } from "./calibration";
import { DataSheetTable, type DataSheet } from "./datasheet";
import { FeedbackForm } from "./feedback";
import { ScoreDetail, isCouncil, isSplit, lookup, packKey, type Lookup, type Research } from "./score";
import { BenchmarkVerdicts, ChecksTab, Dossiers, Ledgers, StewardingVerdicts, WritingTab, type Verdicts, type Writing } from "./tabs";
import css from "./page.module.css";

export const dynamic = "force-dynamic";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Run = {
  id: number; season: number; round: number; version: number; status: string; data_confidence: string | null; error: string | null;
  reason: string; parent_run_id: number | null; warning: string | null; steps: { step: string }[]; calibration_notes: number[];
  provider: string | null; model: string | null; doc_sha256: string; created_at: string; cost_usd?: number | null;
  headline?: string | null; integrity_flag?: string | null; roles?: Record<string, { preset: string; model: string; effort: string; command: string }>;
  stages?: StageRow[];
};
type Feedback = { id: number; run_id: number; on_run_id: number; kind: string; subject: string; session: string; field: string; text: string; fact: boolean; calibration_note_id: number | null };
type CalendarRound = { round: number; name: string; country: string | null; run: { id: number; version: number; status: string } | null };

const SECTIONS: [string, string][] = [
  ["context", "Context card"],
  ["pace", "Pace model"],
  ["expected", "Expected"],
  ["position_changes", "Position changes"],
  ["pit_stops", "Pit stops"],
  ["track_difficulty", "Track difficulty"],
  ["pre_race_expectation", "Pre-race expectation"],
  ["unknown", "Unknown"],
];

type Rating = { status: string; score: number | null; confidence: string | null; breakdown: Json; notes: Json; one_liner: string | null };
type DriverRow = {
  driver: string;
  name: string;
  team: string | null;
  confidence: string | null;
  one_liner: string | null;
  paragraph: string | null;
  teammate_strength: Json;
  sessions: Record<string, Rating>;
};
const SESSIONS = ["qualifying", "sprint", "race", "weekend"];
const SESSION_LABEL: Record<string, string> = { qualifying: "Quali", sprint: "Sprint", race: "Race", weekend: "Weekend" };
type Decision = { lap: number | null; area: string; ideal: string; real: string | null; cost_positions: number | null; cost_s: number | null; expected_value: string };
type BenchRow = { subject: string; ceiling: { range: [number, number]; lap: number; basis: string } | null; actual: Json; ideal: Decision[]; divergences: Decision[] };
type Bench = { decision_points: Json; drivers: BenchRow[]; teams: BenchRow[] };

type Category = { status: string; score: number | null; note?: string };
type TeamRow = {
  team: string;
  status: string;
  score: number | null;
  confidence: string | null;
  one_liner: string | null;
  paragraph: string | null;
  categories: Record<string, Category>;
  breakdown: Json;
  notes: Json;
};

type RaceCategory = { score: number; note: string; one_liner: string | null };
type RaceRow = {
  status: string;
  score: number | null;
  confidence: string | null;
  one_liner: string | null;
  story: string | null;
  categories: Record<string, RaceCategory>;
  breakdown: Json;
  notes: Json;
  stewarding: { [key: string]: Json }[] | null;
};

type Stewarding = { decisions: { [key: string]: Json }[]; bias_log: { rows: Json; counts: Record<string, Json>; note: string } };
type AuditIssue = { id: number; agent: string; subject: string; field: string; control: string; problem: string; cites: string[]; status: string; new: boolean };
type Audit = { open: number; issues: AuditIssue[]; low_confidence: { kind: string; subject: string; session: string; name: string | null; status: string; score: number | null }[] };

// What publishes first, then the workings behind it.
const PUBLISH = ["drivers", "teams", "race", "stewarding", "benchmark"] as const;
const BEHIND = ["events", "ledgers", "dossiers", "writing", "checks", "audit", "data", "calibration"] as const;
const TABS = [...PUBLISH, ...BEHIND];
type Tab = (typeof TABS)[number];
const TAB_LABEL: Record<Tab, string> = {
  drivers: "Drivers", teams: "Teams", race: "Race", stewarding: "Stewarding", events: "Events", benchmark: "Benchmark", ledgers: "Ledgers", dossiers: "Dossiers",
  writing: "Writing", checks: "Checks", audit: "Audit", data: "Data", calibration: "Calibration",
};

// Round review as a proof sheet: left, the round as it will publish (spine, story, tabs); right, the inspector for the selected score.
export default async function RoundReview({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ confirm?: string; published?: string; backup?: string; script?: string; tab?: string; sel?: string }>;
}) {
  const { id } = await params;
  const { confirm, published, backup, script, tab: tabParam, sel } = await searchParams;
  const tab: Tab = TABS.includes(tabParam as Tab) ? (tabParam as Tab) : "drivers";
  const run = await pipeline<Run>(`/runs/${id}`);
  const data = await pipeline<Record<string, Json>>(`/runs/${id}/data`).catch(() => null);
  const sheet = await pipeline<DataSheet>(`/runs/${id}/data-sheet`).catch(() => null);
  const calibration = await pipeline<Calibration>(`/runs/${id}/calibration`).catch(() => null); // 404: not a calibration round
  const race = await pipeline<RaceRow>(`/runs/${id}/race`).catch(() => null);
  const research = await pipeline<Research>(`/runs/${id}/research`).catch(() => null); // 404: older runs
  const verdicts = await pipeline<Verdicts>(`/runs/${id}/verdicts`).catch(() => null);
  const writing = await pipeline<Writing>(`/runs/${id}/writing`).catch(() => null);
  const { drivers } = await pipeline<{ drivers: DriverRow[] }>(`/runs/${id}/drivers`);
  const { teams } = await pipeline<{ teams: TeamRow[] }>(`/runs/${id}/teams`);
  const events = await pipeline<Record<string, Json>>(`/runs/${id}/events`).catch(() => null);
  const stewarding = await pipeline<Stewarding>(`/runs/${id}/stewarding`).catch(() => null);
  const { requests } = await pipeline<{ requests: Json[] }>(`/runs/${id}/research-requests`);
  const bench = await pipeline<Bench>(`/runs/${id}/benchmark`).catch(() => null);
  const audit = await pipeline<Audit>(`/runs/${id}/audit`);
  const { feedback } = await pipeline<{ feedback: Feedback[] }>(`/runs/${id}/feedback`);
  const cal = await pipeline<{ rounds: CalendarRound[] }>(`/calendar/${run.season}`).catch(() => null);
  const place = cal?.rounds.find((r) => r.round === run.round);
  const name = place?.name ?? `Round ${run.round}`;
  const own = feedback.filter((f) => f.run_id === run.id);
  const all = await pipeline<{ runs: RunRow[] }>("/runs").catch(() => null);
  const versions = all?.runs.filter((r) => r.season === run.season && r.round === run.round) ?? [];
  const ran = cal?.rounds.filter((r) => r.run) ?? [];
  const prev = ran.filter((r) => r.round < run.round).at(-1);
  const next = ran.find((r) => r.round > run.round);

  const href = (t: Tab, s?: string) => `?${new URLSearchParams(s ? { tab: t, sel: s } : { tab: t })}`;
  const ctx: Ctx = { run: run.id, fb: feedback, audit, tab, sel, href, research, ids: lookup(sheet?.facts ?? [], research) };
  const picked = pick(sel, drivers, teams, race);
  // A tab shows when this run has its data: council-review runs have no Auditor or event log, older runs no ledgers or Writer.
  const council = research !== null || verdicts !== null || writing !== null;
  const has: Record<Tab, boolean> = {
    drivers: true, teams: true, race: true, stewarding: true, benchmark: true, data: true, events: events !== null, audit: !council || audit.issues.length > 0,
    ledgers: research?.weekend != null, dossiers: research !== null, writing: writing !== null, checks: writing !== null, calibration: calibration !== null,
  };

  const tabLink = (t: Tab) => (
    <Link key={t} href={href(t)} aria-current={t === tab ? "page" : undefined}>
      {TAB_LABEL[t]}{t === "audit" && audit.open > 0 && <b className={css.badge}>{audit.open}</b>}
    </Link>
  );

  return (
    <main className={css.page}>
      <nav className={css.trail} aria-label="Rounds">
        <Link href="/inbox"><Icons.ArrowLeft size={14} /> Inbox</Link>
        <Link href={`/calendar?season=${run.season}`}>{run.season} calendar</Link>
        <span className={css.steps}>
          {prev && <Link href={`/runs/${prev.run!.id}`}><Icons.ArrowLeft size={14} /> R{prev.round} {prev.name.replace(/ Grand Prix$/, "")}</Link>}
          {next && <Link href={`/runs/${next.run!.id}`}>R{next.round} {next.name.replace(/ Grand Prix$/, "")} <Icons.ArrowRight size={14} /></Link>}
        </span>
      </nav>
      <header className={css.sub}>
        <h1 className={css.h}>{name.replace(/ Grand Prix$/, "")} {run.season} · R{run.round}</h1>
        <Chip status={run.status} />
        {audit.open > 0 && <Link href={href("audit")}><Chip tone="audit">{audit.open} audit open</Chip></Link>}
        <span className={css.version}>
          v{run.version} · {run.reason} run
          {run.parent_run_id && <> from <Link href={`/runs/${run.parent_run_id}`}>run {run.parent_run_id}</Link></>}
          {place?.run && place.run.id !== run.id && <> · latest is <Link href={`/runs/${place.run.id}`}>v{place.run.version}</Link></>}
        </span>
        {versions.length > 1 && (
          <details className={css.versions}>
            <summary>History · {versions.length} versions</summary>
            <ul>
              {versions.map((v) => (
                <li key={v.id}>
                  <Link href={`/runs/${v.id}`} aria-current={v.id === run.id ? "page" : undefined}>v{v.version}</Link>
                  <Chip status={v.status} />
                  <span>{v.reason} run · {v.created_at.slice(0, 10)}</span>
                  {v.id !== run.id && <Link href={`/runs/compare?a=${run.id}&b=${v.id}`} aria-label={`Compare with ${v.version}, ${STATE_LABEL[v.status] ?? v.status}`}>Compare</Link>}
                </li>
              ))}
            </ul>
          </details>
        )}
        <span className={css.meta}>{run.provider ?? "provider ?"} · {run.model ?? "default model"} · framework {run.doc_sha256.slice(0, 4)}</span>
        <Publish run={run} confirm={confirm} />
      </header>

      <Notices run={run} confirm={confirm} published={published} backup={backup} script={script} />

      <div className={css.main}>
        <section className={css.proof} style={themeVars(countryTheme(place?.country))} aria-labelledby="proof-title">
          <div className={css.spine}>As it will publish · {name} {run.season}</div>
          <div className={css.sheet}>
            <header className={css.ptop}>
              <h2 id="proof-title" className={css.ptitle}>{name}</h2>
              <span className={css.pscore}>
                {race && <Link href={href("race", "race:race:race")} className={css.raceScore}>Race {race.score?.toFixed(1) ?? race.status}</Link>}
                <span className={css.label}>data: {run.data_confidence ?? "unknown"}</span>
              </span>
            </header>
            <Headline run={run} />
            {race?.story && <p className={css.story}>{race.story}</p>}
            <nav className={css.tabs} aria-label="Round tabs">
              <span className={css.group}>
                <span className={css.label}>Publishes</span>
                {PUBLISH.filter((t) => has[t]).map(tabLink)}
                <Link href={`/runs/${id}/sources`}>Sources <Icons.ArrowRight size={14} /></Link>
              </span>
              <span className={css.group}>
                <span className={css.label}>Behind the scores</span>
                {BEHIND.filter((t) => has[t]).map(tabLink)}
              </span>
            </nav>
            <div className={css.tabBody}>
              {tab === "drivers" && (drivers.length === 0 ? <Empty>No driver ratings yet.</Empty> : <Drivers rows={drivers} ctx={ctx} />)}
              {tab === "teams" && (teams.length === 0 ? <Empty>No team ratings: not in this run.</Empty> : <Teams rows={teams} ctx={ctx} />)}
              {tab === "race" && (race === null ? <Empty>No race rating: not in this run.</Empty> : <Race row={race} ctx={ctx} />)}
              {tab === "stewarding" && (verdicts ? <div className={css.stack}><StewardingVerdicts verdicts={verdicts} /></div>
                : stewarding === null ? <Empty>No stewarding review: not in this run.</Empty> : <StewardingTab review={stewarding} />)}
              {tab === "ledgers" && research?.weekend && <Ledgers weekend={research.weekend} />}
              {tab === "dossiers" && research && <Dossiers research={research} />}
              {tab === "writing" && writing && <WritingTab run={run.id} writing={writing} />}
              {tab === "checks" && writing && <ChecksTab writing={writing} />}
              {tab === "events" && (events === null ? <Empty>No event log: not in this run.</Empty> : (
                <div className={css.stack}>
                  <details open><summary>Uncontrollable events</summary><Value value={events.events} /></details>
                  <details><summary>Checked claims</summary><Value value={events.claims} /></details>
                  <details><summary>Context from research</summary><Value value={events.context} /></details>
                </div>
              ))}
              {tab === "benchmark" && verdicts && <BenchmarkVerdicts verdicts={verdicts} ids={ctx.ids} />}
              {tab === "benchmark" && !verdicts && (
                <div className={css.stack}>
                  {bench === null ? <Empty>No Benchmark: not in this run.</Empty> : (
                    <>
                      <Benchmark rows={bench.drivers} who="Driver" />
                      <Benchmark rows={bench.teams} who="Team" />
                      <details><summary>Decision points</summary><Value value={bench.decision_points} /></details>
                    </>
                  )}
                  <details><summary>Research requests ({requests.length})</summary><Value value={requests} /></details>
                </div>
              )}
              {tab === "audit" && <AuditTab audit={audit} />}
              {tab === "calibration" && calibration !== null && <CalibrationReport report={calibration} />}
              {tab === "data" && (sheet === null ? <Empty>No data sheet in this run.</Empty> : <DataSheetTable sheet={sheet} />)}
              {tab === "data" && (data === null ? <Empty>No computed data in this run.</Empty> : (
                <div className={css.stack}>
                  {SECTIONS.map(([key, title]) => (
                    <details key={key} open={key === "expected"}>
                      <summary>{title}</summary>
                      <Value value={data[key]} />
                    </details>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </section>

        <aside className={css.inspector} aria-labelledby="insp-title">
          {picked ? <Inspector item={picked} ctx={ctx} /> : <RoundPanel run={run} own={own} id={id} />}
        </aside>
      </div>
    </main>
  );
}

type Ctx = { run: number; fb: Feedback[]; audit: Audit; tab: Tab; sel?: string; href: (t: Tab, s?: string) => string; research: Research | null; ids: Lookup };
type Picked = {
  kind: "driver" | "team" | "race"; subject: string; session: string; label: string; rating: Rating;
  paragraph: string | null; extra?: Json; categories?: Record<string, RaceCategory>;
};

function pick(sel: string | undefined, drivers: DriverRow[], teams: TeamRow[], race: RaceRow | null): Picked | null {
  const [kind, subject, session] = (sel ?? "").split(":");
  if (kind === "driver") {
    const d = drivers.find((r) => r.driver === subject);
    const rating = d?.sessions[session];
    return d && rating ? { kind, subject, session, label: d.name, rating, paragraph: d.paragraph, extra: d.teammate_strength } : null;
  }
  if (kind === "team") {
    const t = teams.find((r) => r.team === subject);
    return t ? { kind, subject, session: "race", label: teamName(t.team), rating: t, paragraph: t.paragraph } : null;
  }
  if (kind === "race" && race) return { kind, subject: "race", session: "race", label: "The race", rating: race, paragraph: race.story, categories: race.categories };
  return null;
}

// The round's headline (the Chair's, or the owner's edit kept beside it) and the race's integrity flag. Older runs have neither.
function Headline({ run }: { run: Run }) {
  if (!run.headline && !run.integrity_flag) return null;
  return (
    <div className={css.headline}>
      {run.headline && (
        <>
          <h3 className={css.hline}>{run.headline}</h3>
          <details>
            <summary>Edit headline</summary>
            <form action={reviewAction} className={css.row}>
              <input type="hidden" name="run" value={run.id} />
              <input type="hidden" name="kind" value="race" />
              <input type="hidden" name="subject" value="race" />
              <input type="hidden" name="session" value="race" />
              <input type="hidden" name="action" value="edit:headline" />
              <input name="value" aria-label="Headline" defaultValue={run.headline} required className={css.grow} />
              <button>Save headline</button>
            </form>
          </details>
        </>
      )}
      {run.integrity_flag && (
        <p role="note" className={css.integrity}><Icons.Flag size={16} /> <span><strong>Integrity flag:</strong> {run.integrity_flag}</span></p>
      )}
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className={css.empty}>{children}</p>;
}

// Header actions. Publish: one published run per round; an older version or open audit issues ask first. There is no unpublish.
function Publish({ run, confirm }: { run: Run; confirm?: string }) {
  return (
    <div className={css.actions}>
      {["needs_review", "published", "superseded"].includes(run.status) && (
        <form action={exportScript}><input type="hidden" name="run" value={run.id} /><button>Export script</button></form>
      )}
      {!confirm && ["needs_review", "superseded"].includes(run.status) && (
        <form action={publishRun}><input type="hidden" name="run" value={run.id} /><button data-publish>Publish v{run.version}</button></form>
      )}
    </div>
  );
}

function Notices({ run, confirm, published, backup, script }: { run: Run; confirm?: string; published?: string; backup?: string; script?: string }) {
  if (!(published || backup || confirm || script || run.warning || run.error)) return null;
  return (
    <div className={css.notices}>
      {published && <p className={css.ok} role="status"><Icons.Check size={16} /> Published. Rebuild the site with <code>{published}</code>, then deploy the <code>site/out</code> folder.</p>}
      {backup && <p className={css.warn} role="alert"><Icons.Warning size={16} /> {backup}</p>}
      {confirm && (
        <form action={publishRun} className={css.warn} role="alert">
          <Icons.Warning size={16} /> <span>{confirm}</span>
          <input type="hidden" name="run" value={run.id} />
          <input type="hidden" name="confirm" value="1" />
          <button data-publish>Publish anyway</button>
        </form>
      )}
      {script && <p className={css.ok} role="status"><Icons.Check size={16} /> Script written to <code>{script}</code>.</p>}
      {run.warning && <p className={css.warn}><Icons.Warning size={16} /> <span><strong>Warning:</strong> {run.warning}</span></p>}
      {run.error && <p className={css.fail} role="alert"><Icons.Warning size={16} /> <span><strong>Run {run.status}:</strong> {run.error}</span></p>}
    </div>
  );
}

// Nothing selected: the round itself — confidence, provenance, calibration notes, feedback on this version, and re-running one step.
function RoundPanel({ run, own, id }: { run: Run; own: Feedback[]; id: string }) {
  const staged = (run.stages ?? []).some((s) => s.status !== "pending"); // older runs never ran the stages
  return (
    <div className={css.insp}>
      <h2 id="insp-title" className={css.h}>This version</h2>
      <p className={css.hint}>Pick a score in the table to inspect it: its breakdown, feedback, override, eye test and text edits.</p>
      <dl className={css.facts}>
        <dt>Data confidence</dt><dd>{run.data_confidence ?? "unknown"}</dd>
        <dt>Run</dt><dd>{run.id} · {run.reason}{run.parent_run_id ? ` from run ${run.parent_run_id}` : ""}</dd>
        <dt>Started</dt><dd>{run.created_at.slice(0, 16).replace("T", " ")}</dd>
        {run.cost_usd != null && (
          <>
            <dt>AI cost at API prices</dt>
            <dd>
              ${run.cost_usd.toFixed(2)}
              {run.stages.filter((s) => s.cost_usd != null).map((s) => ` · ${stageLabel(s.name)} $${s.cost_usd!.toFixed(2)}`).join("")}
            </dd>
          </>
        )}
        <dt>Calibration notes</dt>
        <dd>{run.calibration_notes.length ? run.calibration_notes.map((n) => `#${n}`).join(", ") : "none"} · <Link href="/settings">Settings</Link></dd>
        <dt>Sources</dt><dd><Link href={`/runs/${id}/sources`}>Every finding and its sources</Link></dd>
      </dl>
      {own.length > 0 && (
        <section className={css.block}>
          <h3 className={css.h3}>Feedback behind this version</h3>
          <ul className={css.history}>
            {own.map((f) => (
              <li key={f.id}>
                {f.kind} {f.subject} {f.session} ({f.field}{f.fact ? ", a fact: sent to research" : ""}): {f.text} ·{" "}
                <Link href={`/runs/compare?a=${f.on_run_id}&b=${run.id}`}>what changed</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      {run.roles && Object.keys(run.roles).length > 0 && (
        <section className={css.block} aria-labelledby="roles-title">
          <h3 id="roles-title" className={css.h3}>AI roles in this run</h3>
          <table className={css.mini} aria-labelledby="roles-title">
            <thead><tr><th scope="col">Role</th><th scope="col">CLI</th><th scope="col">Model</th><th scope="col">Effort</th></tr></thead>
            <tbody>
              {Object.entries(run.roles).map(([name, r]) => (
                <tr key={name}><th scope="row">{stageLabel(name)}</th><td>{r.preset}</td><td>{r.model}</td><td>{r.effort}</td></tr>
              ))}
            </tbody>
          </table>
          <details>
            <summary>Command lines</summary>
            <dl className={css.commands}>
              {Object.entries(run.roles).map(([name, r]) => <div key={name}><dt>{stageLabel(name)}</dt><dd><code>{r.command}</code></dd></div>)}
            </dl>
          </details>
        </section>
      )}
      <form action={rerun} className={css.row}>
        <input type="hidden" name="run" value={run.id} />
        <input type="hidden" name="what" value="step" />
        {staged ? (
          <label>Re-run one stage <select name="name">{run.stages.map((s) => <option key={s.name} value={s.name}>{stageLabel(s.name)}</option>)}</select></label>
        ) : (
          <label>Re-run one step <select name="name">{[...new Set(run.steps.map((s) => s.step))].map((s) => <option key={s}>{s}</option>)}</select></label>
        )}
        <button><Icons.Retry size={14} /> Re-run</button>
      </form>
      <p className={css.small}>Unpublishing isn&apos;t supported: publishing a newer version of this round is the only way to replace a published one.</p>
    </div>
  );
}

function reviewOf(bd: Json) {
  const r = bd && typeof bd === "object" && !Array.isArray(bd) ? bd.review : null;
  return r && typeof r === "object" && !Array.isArray(r) ? { override: Boolean(r.override), eye: Boolean(r.eye_test) } : { override: false, eye: false };
}

function Flags({ ratings, subject, audit }: { ratings: Rating[]; subject: string; audit: Audit }) {
  const open = audit.issues.filter((i) => i.status === "open" && (i.subject === subject || i.subject.startsWith(`${subject}:`) || i.subject.endsWith(`:${subject}`))).length;
  const low = ratings.some((r) => r.confidence === "low"); // still short of evidence after the research cap
  const override = ratings.some((r) => reviewOf(r.breakdown).override);
  const eye = ratings.some((r) => reviewOf(r.breakdown).eye);
  return (
    <span className={css.flags}>
      {open > 0 && <Chip tone="audit">audit open</Chip>}
      {low && <Chip tone="paused">low confidence</Chip>}
      {override && <Chip tone="flag">overridden</Chip>}
      {eye && <Chip tone="flag">eye test</Chip>}
    </span>
  );
}

function Swatch({ team }: { team: string | null }) {
  const stripe = [teamStripe(team)].flat();
  const stops = stripe.map((c, i) => `${c} ${(i * 100) / stripe.length}% ${((i + 1) * 100) / stripe.length}%`).join(", ");
  return <i className={css.swatch} style={{ "--team": `linear-gradient(90deg, ${stops})` } as React.CSSProperties} aria-hidden />;
}

function Drivers({ rows, ctx }: { rows: DriverRow[]; ctx: Ctx }) {
  const cols = SESSIONS.filter((s) => rows.some((r) => r.sessions[s]));
  const [, selSubject, selSession] = (ctx.sel ?? "").split(":");
  return (
    <table className={css.ratings}>
      <thead>
        <tr>
          <th>#</th>
          <th>Driver</th>
          {cols.map((c) => <th key={c}>{SESSION_LABEL[c] ?? c}</th>)}
          <th>Data</th>
          <th>One-liner</th>
          <th><span className="visually-hidden">Flags</span></th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={r.driver} data-selected={selSubject === r.driver || undefined}>
            <td className={css.pos}>{i + 1}</td>
            <td className={css.who}><Swatch team={r.team} />{r.name}<span className={css.team}>{r.team ? teamName(r.team) : "unknown"}</span></td>
            {cols.map((c) => (
              <td key={c}>
                {r.sessions[c] && (
                  <Link href={ctx.href("drivers", `driver:${r.driver}:${c}`)} className={css.pick} aria-current={selSubject === r.driver && selSession === c ? "true" : undefined}
                    aria-label={`${r.name} ${c}${isSplit(r.sessions[c].breakdown) ? ", council split" : ""}`}>
                    <Plate score={r.sessions[c].score} status={r.sessions[c].status} />
                    {isSplit(r.sessions[c].breakdown) && <span className={css.split} aria-hidden>split</span>}
                  </Link>
                )}
              </td>
            ))}
            <td>{r.confidence ?? "unknown"}</td>
            <td className={css.liner}>{r.one_liner ?? ""}</td>
            <td><Flags ratings={Object.values(r.sessions)} subject={r.driver} audit={ctx.audit} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Teams({ rows, ctx }: { rows: TeamRow[]; ctx: Ctx }) {
  const cols = Object.keys(rows[0].categories);
  const [, selSubject] = (ctx.sel ?? "").split(":");
  return (
    <table className={css.ratings}>
      <thead>
        <tr>
          <th>Team</th>
          {cols.map((c) => <th key={c}>{c.replace(/_/g, " ")}</th>)}
          <th>Team score</th>
          <th>Data</th>
          <th><span className="visually-hidden">Flags</span></th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.team} data-selected={selSubject === r.team || undefined}>
            <td className={css.who}><Swatch team={r.team} />{teamName(r.team)}</td>
            {cols.map((c) => <td key={c} className={css.num} title={r.categories[c].note}>{r.categories[c].status === "rated" ? r.categories[c].score : r.categories[c].status}</td>)}
            <td>
              <Link href={ctx.href("teams", `team:${r.team}:race`)} className={css.pick} aria-current={selSubject === r.team ? "true" : undefined} aria-label={`${teamName(r.team)} team score${isSplit(r.breakdown) ? ", council split" : ""}`}>
                <Plate score={r.score} status={r.status} />
                {isSplit(r.breakdown) && <span className={css.split} aria-hidden>split</span>}
              </Link>
            </td>
            <td>{r.confidence ?? "unknown"}</td>
            <td><Flags ratings={[r]} subject={r.team} audit={ctx.audit} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// Category scores and their one-liners, the race score and the story; the stewarding review sits beside it and never changes it.
function Race({ row, ctx }: { row: RaceRow; ctx: Ctx }) {
  const verdicts = (row.stewarding ?? []).map((d) => String(d.verdict));
  return (
    <div className={css.stack}>
      <table className={css.ratings}>
        <thead>
          <tr><th>Category</th><th>Score</th><th>One-liner</th></tr>
        </thead>
        <tbody>
          {Object.entries(row.categories).map(([c, v]) => (
            <tr key={c}><td>{c.replace(/_/g, " ")}</td><td title={v.note}><Plate score={v.score} /></td><td className={css.liner}>{v.one_liner ?? ""}</td></tr>
          ))}
          <tr className={css.total}>
            <th scope="row">Race score</th>
            <td><Link href={ctx.href("race", "race:race:race")} className={css.pick} aria-label="Race score"><Plate score={row.score} status={row.status} /></Link></td>
            <td className={css.liner}>{row.one_liner ?? ""}</td>
          </tr>
        </tbody>
      </table>
      <p className={css.note}>
        Data confidence: {row.confidence ?? "unknown"}{row.confidence === "low" && " (low confidence)"} · Stewarding (beside the score, not in it):{" "}
        {verdicts.length ? verdicts.join(", ") : "no decisions"}
      </p>
      <section>
        <h3 className={css.h3}>Story of the race</h3>
        <p className={css.storyFull}>{row.story ?? ""}</p>
      </section>
    </div>
  );
}

// The selected score: how it adds up, then feedback (with remember), re-run, override, eye test and text edits.
function Inspector({ item, ctx }: { item: Picked; ctx: Ctx }) {
  const { rating } = item;
  return (
    <div className={css.insp}>
      <div className={css.ihead}>
        <Plate score={rating.score} status={rating.status} big />
        <div>
          <h2 id="insp-title" className={css.h}>{item.label}</h2>
          <p className={css.hint}>{item.kind} · {item.session}{rating.confidence ? ` · confidence ${rating.confidence}` : ""}</p>
        </div>
        <Link href={ctx.href(ctx.tab)} className={css.close} aria-label="Close the inspector"><Icons.Close size={16} /></Link>
      </div>
      <Flags ratings={[rating]} subject={item.subject} audit={ctx.audit} />
      {isCouncil(rating.breakdown) ? (
        <>
          <section className={css.block} aria-labelledby="why-title">
            <h3 id="why-title" className={css.h3}>Why</h3>
            <p className={css.oneLiner}>{rating.one_liner ?? "No reason given."}</p>
          </section>
          <ScoreDetail b={rating.breakdown} score={rating.score} pack={ctx.research?.evidence?.packs[packKey(item.kind, item.subject)] ?? null} ids={ctx.ids} members={ctx.research?.members} />
          {item.paragraph && <details><summary>{item.kind === "race" ? "Race story" : "Paragraph"}</summary><p className={css.para}>{item.paragraph}</p></details>}
        </>
      ) : <OldDetail item={item} />}
      <ReviewForm run={ctx.run} kind={item.kind} subject={item.subject} session={item.session} fb={ctx.fb} />
      {item.kind !== "race" && <Rerun run={ctx.run} what={item.kind} name={item.subject} />}
    </div>
  );
}

// An older run's score (removed pipeline): its one-liner, categories and the old breakdown, as before.
function OldDetail({ item }: { item: Picked }) {
  const { rating } = item;
  return (
    <>
      {rating.one_liner && <p className={css.oneLiner}>{rating.one_liner}</p>}
      {item.categories && (
        <table className={css.mini}>
          <thead><tr><th>Category</th><th>Score</th><th>Why</th></tr></thead>
          <tbody>{Object.entries(item.categories).map(([c, v]) => <tr key={c}><td>{c.replace(/_/g, " ")}</td><td>{v.score}</td><td>{v.note}</td></tr>)}</tbody>
        </table>
      )}
      <section className={css.block}>
        <h3 className={css.h3}>How it adds up</h3>
        <div className={css.breakdown}><Breakdown value={rating.breakdown} score={rating.score} fallback={<Value value={rating.breakdown} />} /></div>
        {rating.notes !== null && <details><summary>Judge&apos;s notes</summary><div className={css.breakdown}><Value value={rating.notes} /></div></details>}
        {item.paragraph && <details><summary>{item.kind === "race" ? "Race story" : "Paragraph"}</summary><p className={css.para}>{item.paragraph}</p></details>}
        {item.extra !== undefined && <details><summary>Teammate strength (provisional)</summary><div className={css.breakdown}><Value value={item.extra} /></div></details>}
      </section>
    </>
  );
}

// Per rating: feedback, then override (score + reason), eye test (±0.5 / ±1 + reason, rated scores only) or a text edit. Every action is kept.
function ReviewForm({ run, kind, subject, session, fb }: { run: number; kind: string; subject: string; session: string; fb: Feedback[] }) {
  const history = fb.filter((f) => f.kind === kind && f.subject === subject && f.session === session);
  return (
    <>
      <section className={css.block}>
        <h3 className={css.h3}>Feedback</h3>
        {history.length > 0 && (
          <ul aria-label="Feedback history" className={css.history}>
            {history.map((f) => <li key={f.id}>run {f.run_id}: {f.field}{f.fact ? " (fact)" : ""}: {f.text}{f.calibration_note_id ? ` · note #${f.calibration_note_id}` : ""}</li>)}
          </ul>
        )}
        <FeedbackForm run={run} kind={kind} subject={subject} session={session} />
      </section>
      <section className={css.block}>
        <h3 className={css.h3}>Your call</h3>
        <form action={reviewAction} className={css.action}>
          <input type="hidden" name="run" value={run} />
          <input type="hidden" name="kind" value={kind} />
          <input type="hidden" name="subject" value={subject} />
          <input type="hidden" name="session" value={session} />
          <select name="action" aria-label="Review action">
            <option value="override">Override score</option>
            <option value="eye_test">Eye test (±0.5 or ±1)</option>
            <option value="edit:one_liner">Edit one-liner</option>
            <option value="edit:paragraph">Edit paragraph</option>
          </select>
          <input name="value" aria-label="New score, eye test or text" placeholder="score, ±0.5 / ±1, or new text" required />
          <input name="reason" aria-label="Reason" placeholder="reason (override, eye test)" />
          <button>Save</button>
        </form>
      </section>
    </>
  );
}

function Rerun({ run, what, name }: { run: number; what: "driver" | "team"; name: string }) {
  return (
    <form action={rerun}>
      <input type="hidden" name="run" value={run} />
      <input type="hidden" name="what" value={what} />
      <input type="hidden" name="name" value={name} />
      <button><Icons.Retry size={14} /> Re-run this {what}</button>
    </form>
  );
}

function cost(d: Decision) {
  return [d.cost_positions !== null && `${d.cost_positions} positions`, d.cost_s !== null && `${d.cost_s} s`].filter(Boolean).join(", ") || "cost unknown";
}

// Ceiling against the actual result, the ideal decisions, and where the real driver or team diverged and what it cost.
function Benchmark({ rows, who }: { rows: BenchRow[]; who: string }) {
  return (
    <table className={css.ratings}>
      <thead>
        <tr><th>{who}</th><th>Ceiling</th><th>Actual</th><th>Ideal decisions</th><th>Divergences</th></tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.subject}>
            <td>{r.subject}</td>
            <td>{r.ceiling ? <span title={r.ceiling.basis}>P{r.ceiling.range[0]}–P{r.ceiling.range[1]} (from lap {r.ceiling.lap})</span> : <em>unknown</em>}</td>
            <td><Value value={r.actual} /></td>
            <td><ul>{r.ideal.map((d, i) => <li key={i}>lap {d.lap ?? "?"} · {d.area}: {d.ideal}</li>)}</ul></td>
            <td><ul>{r.divergences.map((d, i) => <li key={i} title={d.expected_value}>lap {d.lap ?? "?"}: {d.real ?? "unknown"} instead of {d.ideal} ({cost(d)})</li>)}</ul></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// Shown beside the race score, never part of it; its effects reach only the drivers' controlled results.
function StewardingTab({ review }: { review: Stewarding }) {
  const { decisions, bias_log } = review;
  return (
    <div className={css.stack}>
      {decisions.length === 0 ? <Empty>No decisions that changed a result.</Empty> : decisions.map((d) => (
        <details key={String(d.id)} open className={css.decision}>
          <summary>
            {String(d.id)} · {String(d.description)} · <strong>{String(d.verdict)}</strong>{d.flagged ? " · flagged" : ""}
          </summary>
          <Value value={{ decision: d.decision, overturned: d.overturned, panel: d.panel, precedents: d.precedents, rules: d.rules,
            procedure: d.procedure, effects: d.effects, bias: d.bias, cites: d.cites }} />
        </details>
      ))}
      <section>
        <h3 className={css.h3}>Bias log</h3>
        <p className={css.note}>{bias_log.note}</p>
      </section>
      <details><summary>This round&apos;s rows</summary><Value value={bias_log.rows} /></details>
      {Object.entries(bias_log.counts).map(([by, rows]) => (
        <details key={by}><summary>Counts by {by}</summary><Value value={rows} /></details>
      ))}
    </div>
  );
}

// Every Auditor issue (open first, then those the fix pass resolved) and every low-confidence rating: nothing is hidden.
function AuditTab({ audit }: { audit: Audit }) {
  const issues = [...audit.issues].sort((a, b) => Number(a.status !== "open") - Number(b.status !== "open"));
  return (
    <div className={css.stack}>
      <p className={css.note}>{audit.open} open · {audit.issues.length - audit.open} resolved by the fix pass</p>
      {issues.length === 0 ? <Empty>The Auditor found no issues.</Empty> : (
        <table className={css.ratings}>
          <thead>
            <tr><th>Status</th><th>Agent</th><th>Subject</th><th>Field</th><th>Control</th><th>Problem</th><th>Cites</th></tr>
          </thead>
          <tbody>
            {issues.map((i) => (
              <tr key={i.id}>
                <td><Chip tone={i.status === "open" ? "audit" : "muted"}>{i.status}</Chip>{i.new ? " (found on the re-check)" : ""}</td>
                <td>{i.agent}</td><td>{i.subject}</td><td>{i.field}</td><td>{i.control}</td><td className={css.liner}>{i.problem}</td><td>{i.cites.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <section>
        <h3 className={css.h3}>Low confidence</h3>
        {audit.low_confidence.length === 0 ? <Empty>None.</Empty> : <Value value={audit.low_confidence} />}
      </section>
    </div>
  );
}

function Value({ value }: { value: Json }) {
  if (value === null) return <em>unknown</em>;
  if (Array.isArray(value)) {
    if (!value.length) return <>none</>;
    if (value.every((v) => v !== null && typeof v === "object" && !Array.isArray(v))) {
      const rows = value as { [key: string]: Json }[];
      const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      return (
        <table>
          <thead>
            <tr>{cols.map((c) => <th key={c}>{humanise(c)}</th>)}</tr>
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
      <dl className={css.dl}>
        {Object.entries(value).map(([k, v]) => (
          <div key={k}>
            <dt>{humanise(k)}</dt>
            <dd><Value value={v} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <>{String(value)}</>;
}
