import { read } from "../lib/data";

export default function Home() {
  const index = read<{ seasons: { season: number; published: number }[] }>("index.json");
  return (
    <main>
      <h1>F1 Retrospective Ratings</h1>
      {!index?.seasons.length ? <p>Nothing published yet.</p> : (
        <ul>
          {index.seasons.map((s) => (
            <li key={s.season}><a href={`/seasons/${s.season}`}>{s.season}</a> · {s.published} round{s.published === 1 ? "" : "s"} analysed</li>
          ))}
        </ul>
      )}
    </main>
  );
}
