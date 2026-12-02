import { shortName, type Season } from "../lib/data";
import { unscored } from "../lib/format";
import { Awaits } from "./Sheet";
import { Pending, Side, Sides, Track } from "./Tracklist";

const pad = (n: number) => String(n).padStart(2, "0");

// A season's calendar as a tape's tracklist: analysed rounds open, the rest pencilled in.
export function Calendar({ season, short = false }: { season: Season; short?: boolean }) {
  const name = (n: string) => (short ? shortName(n) : n);
  const half = Math.ceil(season.rounds.length / 2);
  const side = (label: string, rounds: Season["rounds"]) => (
    <Side label={label}>
      {rounds.map((r) => r.published
        ? <Track key={r.round} href={`/rounds/${season.season}-${r.round}`} num={pad(r.round)} title={name(r.name)} note={r.published.headline}
            score={unscored(r.published.race_status, r.published.race_score) ? undefined : r.published.race_score} />
        : <Pending key={r.round} num={pad(r.round)} title={name(r.name)} />)}
    </Side>
  );
  if (!season.rounds.length) return <Awaits>No calendar in this export yet.</Awaits>;
  return (
    <Sides>
      {side(`Side A · rounds 1–${half}`, season.rounds.slice(0, half))}
      {season.rounds.length > half && side(`Side B · rounds ${half + 1}–${season.rounds.length}`, season.rounds.slice(half))}
    </Sides>
  );
}
