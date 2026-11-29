import type { Entry } from "./data";

// Scores across seasons, one row per published round.
export function History({ entries, team = false }: { entries: Entry[]; team?: boolean }) {
  return (
    <table>
      <thead><tr><th>Season</th><th>Round</th>{team && <th>Team</th>}<th>Score</th><th>One-liner</th></tr></thead>
      <tbody>
        {entries.map((e) => (
          <tr key={`${e.season}-${e.round}`}>
            <td><a href={`/seasons/${e.season}`}>{e.season}</a></td>
            <td><a href={`/rounds/${e.season}-${e.round}`}>{e.race}</a></td>
            {team && <td>{e.team && <a href={`/teams/${e.team}`}>{e.team}</a>}</td>}
            <td>{e.status === "rated" ? e.score : e.status}</td>
            <td>{e.one_liner}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
