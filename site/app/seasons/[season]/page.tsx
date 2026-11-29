import { notFound } from "next/navigation";
import { SeasonView } from "@f1/ui";
import { ids, params, read, type Season } from "../../../lib/data";

export const dynamicParams = false;
export const generateStaticParams = () => params("season", ids("seasons"));

export default async function SeasonPage({ params: p }: { params: Promise<{ season: string }> }) {
  const season = read<Season>(`seasons/${(await p).season}.json`);
  if (!season) notFound();
  return (
    <main>
      <h1>{season.season} season</h1>
      <table>
        <thead><tr><th>Round</th><th>Grand Prix</th><th>Date</th><th>Circuit</th><th>Race score</th></tr></thead>
        <tbody>
          {season.rounds.map((r) => (
            <tr key={r.round}>
              <td>{r.round}</td>
              <td>{r.published ? <a href={`/rounds/${season.season}-${r.round}`}>{r.name}</a> : r.name}</td>
              <td>{r.date}</td>
              <td>{r.circuit}, {r.country}</td>
              <td>{r.published ? r.published.race_score ?? "NR" : <em>not analysed yet</em>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <SeasonView view={season.view} />
    </main>
  );
}
