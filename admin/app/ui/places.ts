import { pipeline } from "../../lib/pipeline";

type CalendarRound = { season: number; round: number; name: string; country: string | null };

// Round names and countries for the given seasons, keyed "season-round", so runs can be titled and coloured.
export async function places(seasons: number[]) {
  const out: Record<string, { name: string; country: string | null }> = {};
  for (const season of new Set(seasons)) {
    const cal = await pipeline<{ rounds: CalendarRound[] }>(`/calendar/${season}`).catch(() => null);
    for (const r of cal?.rounds ?? []) out[`${r.season}-${r.round}`] = { name: r.name, country: r.country };
  }
  return out;
}
