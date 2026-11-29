import { Value } from "@f1/ui";
import { notFound } from "next/navigation";
import { ids, params, read, type Rating, type Review, type Round } from "../../../lib/data";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("rounds"));

const score = (r: { status: string | null; score: number | null }) => (r.status === "rated" ? r.score : r.status);

// The owner's changes, always shown with the reason.
function Owner({ review }: { review?: Review }) {
  if (!review || (!review.override && !review.eye_test)) return null;
  return (
    <ul>
      {review.override && <li>Owner override: {review.override.score} (computed {review.computed?.score ?? review.computed?.status}). Why: {review.override.reason}</li>}
      {review.eye_test && <li>Eye test: {review.eye_test.value > 0 ? "+" : ""}{review.eye_test.value}. Why: {review.eye_test.reason}</li>}
    </ul>
  );
}

function Breakdown({ rating }: { rating: Rating }) {
  const { review, ...rest } = rating.breakdown;
  return (
    <details>
      <summary>Breakdown</summary>
      <p>Data confidence: {rating.confidence ?? "unknown"}</p>
      <Owner review={review} />
      <Value value={rest} />
    </details>
  );
}

export default async function RoundPage({ params: p }: { params: Promise<{ id: string }> }) {
  const r = read<Round>(`rounds/${(await p).id}.json`);
  if (!r) notFound();
  return (
    <main>
      <h1>{r.season} {r.name}</h1>
      <p>{r.circuit}, {r.country} · {r.date} · Data confidence: {r.data_confidence ?? "unknown"} · <a href={`/seasons/${r.season}`}>{r.season} calendar</a></p>

      <h2>Race story</h2>
      <p>{r.race.story}</p>
      <p><strong>Race score: {score(r.race)}</strong> {r.race.one_liner}</p>
      <ul>
        {Object.entries(r.race.categories ?? {}).map(([c, v]) => <li key={c}>{c}: {v.score} {v.one_liner}</li>)}
      </ul>

      <h2>Drivers</h2>
      <table>
        <thead><tr><th>Driver</th><th>Team</th><th>Weekend</th><th>Sessions</th></tr></thead>
        <tbody>
          {r.drivers.map((d) => (
            <tr key={d.driver}>
              <td><a href={`/drivers/${d.driver}`}>{d.name}</a></td>
              <td>{d.team && <a href={`/teams/${d.team}`}>{d.team}</a>}</td>
              <td><strong>{d.sessions.weekend ? score(d.sessions.weekend) : "N/A"}</strong> {d.one_liner}</td>
              <td>
                {Object.entries(d.sessions).map(([s, rating]) => (
                  <div key={s}>
                    {s}: {score(rating)}
                    <Owner review={rating.breakdown.review} />
                    <Breakdown rating={rating} />
                  </div>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Teams</h2>
      <table>
        <thead><tr><th>Team</th><th>Score</th><th>Breakdown</th></tr></thead>
        <tbody>
          {r.teams.map((t) => (
            <tr key={t.team}>
              <td><a href={`/teams/${t.team}`}>{t.team}</a></td>
              <td><strong>{score(t)}</strong> {t.one_liner}<Owner review={t.breakdown.review} /></td>
              <td><Breakdown rating={{ ...t, breakdown: { ...t.breakdown, categories: t.categories } }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Stewarding review</h2>
      {r.stewarding.length ? <Value value={r.stewarding} /> : <p>No decisions reviewed.</p>}

      <h2>Benchmark</h2>
      <Value value={r.benchmark} />

      <h2>Sources</h2>
      <ul>
        {r.sources.map((s) => (
          <li key={s.id}>
            {s.id} (Tier {s.tier} {s.kind}): {s.statement}{" "}
            {s.sources.map((src) => <a key={src.url} href={src.url}>{src.outlet ?? src.url}</a>)}
          </li>
        ))}
      </ul>
      <p><small>Version {r.version} · framework {r.framework.doc_sha256.slice(0, 12)} · numbers {r.framework.numbers_sha256.slice(0, 12)}</small></p>
    </main>
  );
}
