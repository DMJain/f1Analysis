import { PageHead } from "../../components/PageHead";
import { Awaits, Sheet, Sheets } from "../../components/Sheet";
import { Side, Sides, Track } from "../../components/Tracklist";
import { readSeason, seasonsIndex, type Season } from "../../lib/data";
import { longDate, plural, unscored } from "../../lib/format";

export const metadata = { title: "Races · F1 Analysis" };

export default function Races() {
  const seasons = seasonsIndex().map((x) => readSeason(x.season)).filter((x): x is Season => !!x && x.rounds.some((r) => r.published)).reverse();
  const total = seasons.reduce((n, x) => n + x.rounds.filter((r) => r.published).length, 0);
  return (
    <main>
      <PageHead title="Races" meta={`${plural(total, "race")} analysed so far, newest season first. Each one opens to its story and every driver's score.`} />
      {seasons.length ? (
        <Sheets cols={2}>
          {seasons.map((x) => {
            const done = x.rounds.filter((r) => r.published);
            return (
              <Sheet key={x.season} title={String(x.season)} note={<a href={`/seasons/${x.season}`}>{done.length} of {x.rounds.length} analysed · full calendar</a>}>
                <Sides single>
                  <Side label={`${x.season} analysed races`}>
                    {done.map(({ published: p, ...r }) => <Track key={r.round} href={`/rounds/${x.season}-${r.round}`} num={`R${r.round}`} title={r.name}
                      note={p!.headline} sub={longDate(r.date)} score={unscored(p!.race_status, p!.race_score) ? undefined : p!.race_score} />)}
                  </Side>
                </Sides>
              </Sheet>
            );
          })}
        </Sheets>
      ) : <Awaits>No races published yet.</Awaits>}
    </main>
  );
}
