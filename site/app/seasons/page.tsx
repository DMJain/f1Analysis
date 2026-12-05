import { PageHead } from "../../components/PageHead";
import { Awaits, Sheet, Sheets } from "../../components/Sheet";
import { Shelf } from "../../components/Shelf";
import { Side, Sides, Track } from "../../components/Tracklist";
import { readSeason, seasonsIndex, type Season } from "../../lib/data";
import { longDate, plural, unscored } from "../../lib/format";

export const metadata = { title: "Seasons · F1 Analysis" };

// Seasons and their races in one place: the shelf to pick a season, then every analysed race, newest first.
export default function Seasons() {
  const seasons = seasonsIndex().map((x) => readSeason(x.season)).filter((x): x is Season => !!x);
  const done = (x: Season) => x.rounds.filter((r) => r.published);
  const withRaces = seasons.filter((x) => done(x).length).reverse();
  const total = seasons.reduce((n, x) => n + done(x).length, 0);
  return (
    <main>
      <PageHead title="Seasons" meta={`${plural(total, "race")} analysed across ${plural(withRaces.length, "season")}. Open a race below, or pick a season for its calendar and season view.`} />
      {seasons.length ? (
        <Shelf id="seasons" title="On the shelf" note="Races analysed / races in the calendar"
          volumes={seasons.map((x) => ({ href: `/seasons/${x.season}`, title: String(x.season), sub: `${done(x).length}/${x.rounds.length}`, empty: !done(x).length }))} />
      ) : <Awaits>No seasons published yet.</Awaits>}
      {withRaces.length > 0 && (
        <Sheets cols={2}>
          {withRaces.map((x) => (
            <Sheet key={x.season} title={String(x.season)} note={<a href={`/seasons/${x.season}`}>{done(x).length} of {x.rounds.length} analysed · full calendar</a>}>
              <Sides single>
                <Side label={`${x.season} analysed races`}>
                  {done(x).map(({ published: p, ...r }) => <Track key={r.round} href={`/rounds/${x.season}-${r.round}`} num={`R${r.round}`} title={r.name}
                    note={p!.headline} sub={longDate(r.date)} score={unscored(p!.race_status, p!.race_score) ? undefined : p!.race_score} />)}
                </Side>
              </Sides>
            </Sheet>
          ))}
        </Sheets>
      )}
    </main>
  );
}
