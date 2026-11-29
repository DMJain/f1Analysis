import { pipeline } from "../../../lib/pipeline";
import { exportScript, publishRun, rerun, reviewAction } from "../actions";
import { FeedbackForm } from "./feedback";

export const dynamic = "force-dynamic";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Run = {
  id: number; season: number; round: number; version: number; status: string; data_confidence: string | null;
  reason: string; parent_run_id: number | null; warning: string | null; steps: { step: string }[]; calibration_notes: number[];
};
type Feedback = { id: number; run_id: number; on_run_id: number; kind: string; subject: string; session: string; field: string; text: string; fact: boolean; calibration_note_id: number | null };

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

// Publish: one published run per round; an older version or open audit issues ask first. There is no unpublish.
function Publish({ run, confirm, published, backup, script }: { run: Run; confirm?: string; published?: string; backup?: string; script?: string }) {
  const form = (yes: boolean, label: string) => (
    <form action={publishRun}>
      <input type="hidden" name="run" value={run.id} />
      {yes && <input type="hidden" name="confirm" value="1" />}
      <button>{label}</button>
    </form>
  );
  return (
    <section>
      {published && <p role="status">Published. Rebuild the site with <code>{published}</code>, then deploy the <code>site/out</code> folder.</p>}
      {backup && <p role="alert">{backup}</p>}
      {confirm && <><p role="alert">{confirm}</p>{form(true, "Publish anyway")}</>}
      {!confirm && ["needs_review", "superseded"].includes(run.status) && form(false, "Publish")}
      {["needs_review", "published", "superseded"].includes(run.status) && (
        <form action={exportScript}><input type="hidden" name="run" value={run.id} /><button>Export script</button></form>
      )}
      {script && <p role="status">Script written to <code>{script}</code>.</p>}
      <p><small>Unpublishing isn&apos;t supported: publishing a newer version of this round is the only way to replace a published one.</small></p>
    </section>
  );
}

type Stewarding = { decisions: { [key: string]: Json }[]; bias_log: { rows: Json; counts: Record<string, Json>; note: string } };

// Round review: the Race tab, the Drivers and Teams tabs, Stewarding, Events, the Benchmark tab, then the Data panel (every number the compute step produced).
export default async function RoundReview({ params, searchParams }: {
  params: Promise<{ id: string }>; searchParams: Promise<{ confirm?: string; published?: string; backup?: string; script?: string }>;
}) {
  const { id } = await params;
  const { confirm, published, backup, script } = await searchParams;
  const run = await pipeline<Run>(`/runs/${id}`);
  const data = await pipeline<Record<string, Json>>(`/runs/${id}/data`).catch(() => null);
  const race = await pipeline<RaceRow>(`/runs/${id}/race`).catch(() => null);
  const { drivers } = await pipeline<{ drivers: DriverRow[] }>(`/runs/${id}/drivers`);
  const { teams } = await pipeline<{ teams: TeamRow[] }>(`/runs/${id}/teams`);
  const events = await pipeline<Record<string, Json>>(`/runs/${id}/events`).catch(() => null);
  const stewarding = await pipeline<Stewarding>(`/runs/${id}/stewarding`).catch(() => null);
  const { requests } = await pipeline<{ requests: Json[] }>(`/runs/${id}/research-requests`);
  const bench = await pipeline<Bench>(`/runs/${id}/benchmark`).catch(() => null);
  const audit = await pipeline<Audit>(`/runs/${id}/audit`);
  const { feedback } = await pipeline<{ feedback: Feedback[] }>(`/runs/${id}/feedback`);
  const own = feedback.filter((f) => f.run_id === run.id);
  return (
    <main>
      <h1>
        {run.season} round {run.round} · v{run.version} · {run.status}
      </h1>
      <p>Data confidence: {run.data_confidence ?? "unknown"} · {run.reason} run{run.parent_run_id ? ` from run ${run.parent_run_id}` : ""} · <a href={`/runs/${id}/sources`}>Sources</a></p>
      {run.warning && <p><strong>Warning:</strong> {run.warning}</p>}
      <Publish run={run} confirm={confirm} published={published} backup={backup} script={script} />
      {own.map((f) => <p key={f.id}><strong>Feedback</strong> on {f.kind} {f.subject} {f.session} ({f.field}{f.fact ? ", a fact: sent to research" : ""}): {f.text} · <a href={`/runs/compare?a=${f.on_run_id}&b=${run.id}`}>what changed</a></p>)}
      <p>Calibration notes used: {run.calibration_notes.length ? run.calibration_notes.map((n) => `#${n}`).join(", ") : "none"} · <a href="/settings">Settings</a></p>
      <form action={rerun}>
        <input type="hidden" name="run" value={run.id} />
        <input type="hidden" name="what" value="step" />
        <label>Re-run one step <select name="name">{[...new Set(run.steps.map((s) => s.step))].map((s) => <option key={s}>{s}</option>)}</select></label>
        <button>Re-run</button>
      </form>
      <form action="/runs/compare">
        <input type="hidden" name="a" value={run.id} />
        <label>Compare with run id <input name="b" type="number" defaultValue={run.parent_run_id ?? undefined} required /></label>
        <button>Compare versions</button>
      </form>
      <h2>Race</h2>
      {race === null ? <p>No race rating yet.</p> : <Race row={race} run={run.id} fb={feedback} />}
      <h2>Drivers</h2>
      {drivers.length === 0 ? <p>No driver ratings yet.</p> : <Drivers rows={drivers} run={run.id} fb={feedback} />}
      <h2>Teams</h2>
      {teams.length === 0 ? <p>No team ratings yet.</p> : <Teams rows={teams} run={run.id} fb={feedback} />}
      <h2>Stewarding</h2>
      {stewarding === null ? <p>No stewarding review yet.</p> : <StewardingTab review={stewarding} />}
      <h2>Events</h2>
      {events === null ? <p>No event log yet.</p> : (
        <>
          <details open><summary>Uncontrollable events</summary><Value value={events.events} /></details>
          <details><summary>Checked claims</summary><Value value={events.claims} /></details>
          <details><summary>Context from research</summary><Value value={events.context} /></details>
        </>
      )}
      <h2>Benchmark</h2>
      {bench === null ? <p>No Benchmark yet.</p> : (
        <>
          <Benchmark rows={bench.drivers} who="Driver" />
          <Benchmark rows={bench.teams} who="Team" />
          <details><summary>Decision points</summary><Value value={bench.decision_points} /></details>
        </>
      )}
      <details><summary>Research requests ({requests.length})</summary><Value value={requests} /></details>
      <h2>Audit</h2>
      <AuditTab audit={audit} />
      <h2>Data</h2>
      {data === null ? (
        <p>No computed data yet.</p>
      ) : (
        SECTIONS.map(([key, title]) => (
          <details key={key} open={key === "expected"}>
            <summary>{title}</summary>
            <Value value={data[key]} />
          </details>
        ))
      )}
    </main>
  );
}

function score(r: Rating | undefined) {
  if (!r) return "";
  const text = r.status === "rated" ? String(r.score) : r.status;
  return r.confidence === "low" ? `${text} (low confidence)` : text; // still short of evidence after the research cap
}

// Per rating: override (score + reason), eye test (±0.5 / ±1 + reason, rated scores only) or a text edit. Every action is kept.
function ReviewForm({ run, kind, subject, session, fb }: { run: number; kind: string; subject: string; session: string; fb: Feedback[] }) {
  const history = fb.filter((f) => f.kind === kind && f.subject === subject && f.session === session);
  return (
    <>
    {history.length > 0 && (
      <ul aria-label="Feedback history">
        {history.map((f) => <li key={f.id}>run {f.run_id}:{f.field}{f.fact ? " (fact)" : ""}: {f.text}{f.calibration_note_id ? ` · note #${f.calibration_note_id}` : ""}</li>)}
      </ul>
    )}
    <FeedbackForm run={run} kind={kind} subject={subject} session={session} />
    <form action={reviewAction}>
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
      <input name="value" aria-label="New score, eye test or text" required />
      <input name="reason" aria-label="Reason" placeholder="reason (override, eye test)" />
      <button>Save</button>
    </form>
    </>
  );
}

function Rerun({ run, what, name }: { run: number; what: "driver" | "team"; name: string }) {
  return (
    <form action={rerun}>
      <input type="hidden" name="run" value={run} />
      <input type="hidden" name="what" value={what} />
      <input type="hidden" name="name" value={name} />
      <button>Re-run this {what}</button>
    </form>
  );
}

function Drivers({ rows, run, fb }: { rows: DriverRow[]; run: number; fb: Feedback[] }) {
  const cols = SESSIONS.filter((s) => rows.some((r) => r.sessions[s]));
  return (
    <table>
      <thead>
        <tr>
          <th>Driver</th>
          <th>Team</th>
          {cols.map((c) => <th key={c}>{c}</th>)}
          <th>Data confidence</th>
          <th>One-liner</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.driver}>
            <td>{r.name}</td>
            <td>{r.team ?? "unknown"}</td>
            {cols.map((c) => <td key={c}>{score(r.sessions[c])}</td>)}
            <td>{r.confidence ?? "unknown"}</td>
            <td>
              {r.one_liner ?? ""}
              <details>
                <summary>Breakdown</summary>
                {cols.filter((c) => r.sessions[c]).map((c) => (
                  <section key={c}>
                    <h4>{c}: {score(r.sessions[c])}</h4>
                    <p>{r.sessions[c].one_liner ?? ""}</p>
                    <ReviewForm run={run} kind="driver" subject={r.driver} session={c} fb={fb} />
                    <Value value={{ breakdown: r.sessions[c].breakdown, notes: r.sessions[c].notes }} />
                  </section>
                ))}
                <Rerun run={run} what="driver" name={r.driver} />
                <p>{r.paragraph ?? ""}</p>
                <p>Teammate strength (provisional):</p>
                <Value value={r.teammate_strength} />
              </details>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// Category scores and their one-liners, the race score and the story; the stewarding review sits beside it and never changes it.
function Race({ row, run, fb }: { row: RaceRow; run: number; fb: Feedback[] }) {
  const verdicts = (row.stewarding ?? []).map((d) => String(d.verdict));
  return (
    <>
      <table>
        <thead>
          <tr><th>Category</th><th>Score</th><th>One-liner</th></tr>
        </thead>
        <tbody>
          {Object.entries(row.categories).map(([c, v]) => (
            <tr key={c}><td>{c}</td><td title={v.note}>{v.score}</td><td>{v.one_liner ?? ""}</td></tr>
          ))}
          <tr><th>Race score</th><th>{score(row)}</th><th>{row.one_liner ?? ""}</th></tr>
        </tbody>
      </table>
      <p>Data confidence: {row.confidence ?? "unknown"} · Stewarding (beside the score, not in it): {verdicts.length ? verdicts.join(", ") : "no decisions"}</p>
      <h3>Story of the race</h3>
      <p>{row.story ?? ""}</p>
      <ReviewForm run={run} kind="race" subject="race" session="race" fb={fb} />
      <details><summary>Breakdown</summary><Value value={{ breakdown: row.breakdown, notes: row.notes }} /></details>
    </>
  );
}

function cost(d: Decision) {
  return [d.cost_positions !== null && `${d.cost_positions} positions`, d.cost_s !== null && `${d.cost_s} s`].filter(Boolean).join(", ") || "cost unknown";
}

// Ceiling against the actual result, the ideal decisions, and where the real driver or team diverged and what it cost.
function Benchmark({ rows, who }: { rows: BenchRow[]; who: string }) {
  return (
    <table>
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

function Teams({ rows, run, fb }: { rows: TeamRow[]; run: number; fb: Feedback[] }) {
  const cols = Object.keys(rows[0].categories);
  const cell = (c: Category) => (c.status === "rated" ? String(c.score) : c.status);
  return (
    <table>
      <thead>
        <tr>
          <th>Team</th>
          {cols.map((c) => <th key={c}>{c}</th>)}
          <th>Team score</th>
          <th>Data confidence</th>
          <th>One-liner</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.team}>
            <td>{r.team}</td>
            {cols.map((c) => <td key={c}>{cell(r.categories[c])}</td>)}
            <td>{score(r)}</td>
            <td>{r.confidence ?? "unknown"}</td>
            <td>
              {r.one_liner ?? ""}
              <details>
                <summary>Breakdown</summary>
                <p>{r.paragraph ?? ""}</p>
                <ReviewForm run={run} kind="team" subject={r.team} session="race" fb={fb} />
                <Rerun run={run} what="team" name={r.team} />
                <Value value={{ breakdown: r.breakdown, notes: r.notes }} />
              </details>
            </td>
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
    <>
      {decisions.length === 0 ? <p>No decisions that changed a result.</p> : decisions.map((d) => (
        <details key={String(d.id)} open>
          <summary>
            {String(d.id)} · {String(d.description)} · <strong>{String(d.verdict)}</strong>{d.flagged ? " · flagged" : ""}
          </summary>
          <Value value={{ decision: d.decision, overturned: d.overturned, panel: d.panel, precedents: d.precedents, rules: d.rules,
            procedure: d.procedure, effects: d.effects, bias: d.bias, cites: d.cites }} />
        </details>
      ))}
      <h3>Bias log</h3>
      <p>{bias_log.note}</p>
      <details><summary>This round&apos;s rows</summary><Value value={bias_log.rows} /></details>
      {Object.entries(bias_log.counts).map(([by, rows]) => (
        <details key={by}><summary>Counts by {by}</summary><Value value={rows} /></details>
      ))}
    </>
  );
}

type AuditIssue = { id: number; agent: string; subject: string; field: string; control: string; problem: string; cites: string[]; status: string; new: boolean };
type Audit = { open: number; issues: AuditIssue[]; low_confidence: { kind: string; subject: string; session: string; name: string | null; status: string; score: number | null }[] };

// Every Auditor issue (open first, then those the fix pass resolved) and every low-confidence rating: nothing is hidden.
function AuditTab({ audit }: { audit: Audit }) {
  const issues = [...audit.issues].sort((a, b) => Number(a.status !== "open") - Number(b.status !== "open"));
  return (
    <>
      <p>{audit.open} open · {audit.issues.length - audit.open} resolved by the fix pass</p>
      {issues.length === 0 ? <p>The Auditor found no issues.</p> : (
        <table>
          <thead>
            <tr><th>Status</th><th>Agent</th><th>Subject</th><th>Field</th><th>Control</th><th>Problem</th><th>Cites</th></tr>
          </thead>
          <tbody>
            {issues.map((i) => (
              <tr key={i.id}>
                <td>{i.status}{i.new ? " (found on the re-check)" : ""}</td>
                <td>{i.agent}</td><td>{i.subject}</td><td>{i.field}</td><td>{i.control}</td><td>{i.problem}</td><td>{i.cites.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h3>Low confidence</h3>
      {audit.low_confidence.length === 0 ? <p>None.</p> : <Value value={audit.low_confidence} />}
    </>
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
