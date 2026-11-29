import { pipeline } from "../../../lib/pipeline";

export const dynamic = "force-dynamic";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Run = { id: number; season: number; round: number; version: number; status: string; data_confidence: string | null };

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

type Rating = { status: string; score: number | null; breakdown: Json; notes: Json; one_liner: string | null };
type DriverRow = {
  driver: string;
  name: string;
  team: string | null;
  confidence: string | null;
  one_liner: string | null;
  teammate_strength: Json;
  sessions: Record<string, Rating>;
};
const SESSIONS = ["qualifying", "sprint", "race", "weekend"];

// Round review: the Drivers tab, then the Data panel (every number the compute step produced).
export default async function RoundReview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const run = await pipeline<Run>(`/runs/${id}`);
  const data = await pipeline<Record<string, Json>>(`/runs/${id}/data`).catch(() => null);
  const { drivers } = await pipeline<{ drivers: DriverRow[] }>(`/runs/${id}/drivers`);
  return (
    <main>
      <h1>
        {run.season} round {run.round} · v{run.version} · {run.status}
      </h1>
      <p>Data confidence: {run.data_confidence ?? "unknown"} · <a href={`/runs/${id}/sources`}>Sources</a></p>
      <h2>Drivers</h2>
      {drivers.length === 0 ? <p>No driver ratings yet.</p> : <Drivers rows={drivers} />}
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
  return r.status === "rated" ? String(r.score) : r.status;
}

function Drivers({ rows }: { rows: DriverRow[] }) {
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
                    <Value value={{ breakdown: r.sessions[c].breakdown, notes: r.sessions[c].notes }} />
                  </section>
                ))}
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
