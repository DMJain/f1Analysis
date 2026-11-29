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

// Round review. Only the Data panel so far: every number the compute step produced.
export default async function RoundReview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const run = await pipeline<Run>(`/runs/${id}`);
  const data = await pipeline<Record<string, Json>>(`/runs/${id}/data`).catch(() => null);
  return (
    <main>
      <h1>
        {run.season} round {run.round} · v{run.version} · {run.status}
      </h1>
      <p>Data confidence: {run.data_confidence ?? "unknown"} · <a href={`/runs/${id}/sources`}>Sources</a></p>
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
