import { pipeline } from "../../lib/pipeline";
import Link from "next/link";
import { SeasonView, type SeasonViewData } from "@f1/ui";
import { queueRounds, saveObservations } from "../runs/actions";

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

export default async function Calendar({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const thisYear = new Date().getUTCFullYear();
  const season = Number((await searchParams).season ?? thisYear);
  const seasons = Array.from({ length: thisYear - 2010 + 1 }, (_, i) => thisYear - i);
  const { rounds } = await pipeline<{ rounds: Round[] }>(`/calendar/${season}`);
  const view = await pipeline<SeasonViewData>(`/seasons/${season}/view`);
  return (
    <main>
      <h1>Calendar</h1>
      <form>
        <label>
          Season{" "}
          <select name="season" defaultValue={season}>
            {seasons.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>{" "}
        <button type="submit">Show</button>
      </form>
      <form action={queueRounds}>
      <table>
        <thead>
          <tr>
            <th></th>
            <th>Round</th>
            <th>Name</th>
            <th>Date</th>
            <th>Circuit</th>
            <th>Sprint</th>
            <th>Last run</th>
            <th>Observations</th>
          </tr>
        </thead>
        <tbody>
          {rounds.map((r) => (
            <tr key={r.round} style={r.selectable ? undefined : { opacity: 0.5 }}>
              <td>
                <input type="checkbox" name="round" value={`${r.season}-${r.round}`} disabled={!r.selectable} aria-label={`Select ${r.name}`} />
              </td>
              <td>{r.round}</td>
              <td>{r.name}</td>
              <td>{r.date}</td>
              <td>
                {r.circuit_name}
                {r.country && `, ${r.country}`}
              </td>
              <td>{r.sprint ? SPRINT[r.sprint] : ""}</td>
              <td>
                {r.run && (
                  <Link href={`/runs/${r.run.id}`} style={{ border: "1px solid", borderRadius: 8, padding: "0 6px" }}>
                    v{r.run.version} {r.run.status}
                    {r.run.status === "needs_review" && ` · ${r.run.audit_open} open`}
                  </Link>
                )}
                {r.selectable && <input type="hidden" name="selectable" value={`${r.season}-${r.round}`} />}
              </td>
              <td>
                <textarea name={`obs-${r.season}-${r.round}`} defaultValue={r.observations} rows={2} aria-label={`Observations for ${r.name}`}
                  placeholder="Optional notes: hints for research" />{" "}
                <button type="submit" formAction={saveObservations} name="obs_round" value={`${r.season}-${r.round}`}>Save notes</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
        <button type="submit">Run ticked</button>{" "}
        <button type="submit" name="all" value="1">Run all (select all)</button>
      </form>
      <SeasonView view={view} />
    </main>
  );
}
