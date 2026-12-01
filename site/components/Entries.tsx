import { teamName } from "@f1/ui";
import type { Entry } from "../lib/data";
import { median, scoreOf } from "../lib/format";
import { Awaits } from "./Sheet";
import { Side, Sides, Track } from "./Tracklist";

export const bySeason = (entries: Entry[]) => {
  const m = new Map<number, Entry[]>();
  for (const e of [...entries].sort((a, b) => a.season - b.season || a.round - b.round)) m.set(e.season, [...(m.get(e.season) ?? []), e]);
  return [...m];
};
export const rated = (entries: Entry[]) => entries.map(scoreOf).filter((x): x is number => x !== null);
export const summary = (entries: Entry[]) => ({ median: median(rated(entries)), best: rated(entries).length ? Math.max(...rated(entries)) : null });

// Analysed weekends as a tracklist, one side per season; every row opens its race.
export function Entries({ entries, withTeam = false }: { entries: Entry[]; withTeam?: boolean }) {
  if (!entries.length) return <Awaits>No analysed weekends yet. They appear here as their races are published.</Awaits>;
  return (
    <Sides single>
      {bySeason(entries).map(([season, es]) => (
        <Side key={season} label={`${season}${withTeam ? ` · ${[...new Set(es.map((e) => teamName(e.team)).filter(Boolean))].join(", ")}` : ""}`}>
          {es.map((e) => (
            <Track key={`${e.season}-${e.round}`} href={`/rounds/${e.season}-${e.round}`} num={`R${e.round}`} title={e.race} note={e.one_liner}
              sub={withTeam && e.team ? teamName(e.team) : undefined} score={scoreOf(e)} />
          ))}
        </Side>
      ))}
    </Sides>
  );
}
