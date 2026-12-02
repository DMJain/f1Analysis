import { humanise } from "./breakdown";
import css from "./page.module.css";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Fact = { id: string; kind: string; session: string | null; subject: string; value: Json; source: string; urls?: string[]; note?: string };
export type DataSheet = { season: number; round: number; lap_convention: string; drivers: Record<string, { name: string; team: string }>; facts: Fact[] };

const SESSIONS: [string | null, string][] = [
  ["qualifying", "Qualifying"], ["sprint_qualifying", "Sprint qualifying"], ["sprint", "Sprint"], ["race", "Race"], [null, "Weekend"],
];

// One line per value: scalars as they are, objects as "key value" pairs, lists by count (laps) or joined.
function brief(v: Json): string {
  if (v === null) return "—";
  if (typeof v !== "object") return String(v);
  if (Array.isArray(v)) return v.length > 6 ? `${v.length} rows` : v.map(brief).join("; ");
  return Object.entries(v).filter(([, x]) => x !== null).map(([k, x]) => `${humanise(k)} ${brief(x)}`).join(" · ");
}

// The data sheet as a readable table grouped by session, then driver (or team, or the race). The full review UI is ticket 12.
export function DataSheetTable({ sheet }: { sheet: DataSheet }) {
  const who = (s: string) => sheet.drivers[s]?.name ?? humanise(s);
  return (
    <div className={css.stack}>
      <p className={css.hint}>Laps are counted as the {sheet.lap_convention}.</p>
      {SESSIONS.map(([session, title]) => {
        const facts = sheet.facts.filter((f) => f.session === session)
          .sort((a, b) => (a.subject === b.subject ? 0 : a.subject === "race" ? -1 : b.subject === "race" ? 1 : who(a.subject).localeCompare(who(b.subject))));
        if (facts.length === 0) return null;
        return (
          <details key={title} open={session === "race"}>
            <summary>{title} ({facts.length} facts)</summary>
            <table>
              <thead><tr><th scope="col">ID</th><th scope="col">Who</th><th scope="col">Fact</th><th scope="col">Value</th><th scope="col">Source</th></tr></thead>
              <tbody>
                {facts.map((f) => (
                  <tr key={f.id}>
                    <td className={css.num}>{f.id}</td>
                    <td>{who(f.subject)}</td>
                    <td>{humanise(f.kind)}</td>
                    <td>{f.source === "missing" ? <span className={css.hint}>missing: {f.note}</span> : brief(f.value)}</td>
                    <td>{f.source === "research" ? (f.urls ?? []).map((u) => <a key={u} href={u}>research</a>) : f.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        );
      })}
    </div>
  );
}
