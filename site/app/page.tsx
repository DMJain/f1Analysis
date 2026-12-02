import { countryTheme, themeVars } from "@f1/ui";
import { Shelf } from "../components/Shelf";
import { Awaits, Sheet, Sheets } from "../components/Sheet";
import { Actions, Button, FoldHead, Lede, Meta, Plate, Plates, Score, Tape, Title } from "../components/Tape";
import { Calendar } from "../components/Calendar";
import { read, readSeason, seasonsIndex, shortName, type Round, type Season } from "../lib/data";
import { longDate, opening, plural, raceText } from "../lib/format";
import s from "./home.module.css";

export default function Home() {
  const index = seasonsIndex();
  const seasons = index.map((x) => readSeason(x.season)).filter((x): x is Season => !!x);
  const total = index.reduce((n, x) => n + x.published, 0);
  const withRaces = index.filter((x) => x.published > 0).length;
  // The latest analysed race: the last published round of the latest season that has one.
  const latestSeason = [...seasons].reverse().find((x) => x.rounds.some((r) => r.published));
  const latestRound = latestSeason && [...latestSeason.rounds].reverse().find((r) => r.published);
  const race = latestRound ? read<Round>(`rounds/${latestSeason.season}-${latestRound.round}.json`) : null;
  const best = seasons.flatMap((x) => x.rounds.filter((r) => r.published?.race_score != null).map((r) => ({ ...r, season: x.season, score: r.published!.race_score! })))
    .sort((a, b) => b.score - a.score).slice(0, 5);

  return (
    <main className={s.page} style={race ? themeVars(countryTheme(race.country)) : undefined}>
      <p className={s.count}>{total ? `${plural(total, "race")} analysed across ${plural(withRaces, "season")} so far. More are added as they are rated.` : "No races published yet."}</p>
      <Tape
        label={race ? `Latest analysed race: ${race.season} ${race.name}` : "F1 Analysis"}
        spine={race ? [shortName(race.name), `Season ${race.season}`] : ["F1 Analysis", "Since 2010"]}
        front={race ? <>
          {race.headline ? <Title long={race.headline.length > 32}>{race.headline}</Title> : <Title>{race.name}</Title>}
          <Meta>The latest analysed race{race.headline && `: ${race.name}`} · Round {race.round} · {longDate(race.date)} · {race.circuit}</Meta>
          <Plates>
            <Plate tone="hl" label="Race" value={raceText(race.race)} />
            <Plate label="Drivers rated" value={race.drivers.length} />
            <Plate tone="plain" label="Data" value={race.data_confidence ?? "unknown"} />
          </Plates>
          {(opening(race.race.story) ?? race.race.one_liner) && <Lede>{opening(race.race.story) ?? race.race.one_liner}</Lede>}
          <Actions>
            <Button href={`/rounds/${race.season}-${race.round}`}>Read the full race</Button>
            <Button ghost href={`/rounds/${race.season}-${race.round}#drivers`}>Driver ratings</Button>
          </Actions>
        </> : <>
          <Title>F1 Analysis</Title>
          <Meta>Every Formula 1 race since 2010, rated driver by driver.</Meta>
          <Awaits>The first analysed races will appear here as soon as they are published.</Awaits>
          <Actions><Button href="/methodology">How we rate</Button></Actions>
        </>}
        fold={latestSeason ? <>
          <FoldHead title={`${latestSeason.season} tracklist`}
            note={`${latestSeason.rounds.filter((r) => r.published).length} of ${latestSeason.rounds.length} analysed · open a highlighted round`} />
          <Calendar short season={latestSeason} />
        </> : <>
          <FoldHead title="Tracklist" />
          <Awaits>Seasons appear here once their first race is analysed.</Awaits>
        </>}
      />

      {seasons.length > 0 && (
        <Shelf id="seasons" title="Choose a season" note="Races analysed / races in the calendar"
          volumes={seasons.map((x) => {
            const n = x.rounds.filter((r) => r.published).length;
            return { href: `/seasons/${x.season}`, title: String(x.season), sub: `${n}/${x.rounds.length}`, on: x.season === latestSeason?.season, empty: !n };
          })} />
      )}

      <Sheets cols={2}>
        <Sheet title="How we rate, in 30 seconds">
          <ol className={s.steps}>
            <li><b>1</b>Every driver is judged on what they did with the car they had. Luck is taken out both ways.</li>
            <li><b>2</b>Five AI reviewers score each drive on their own, and the Chair sets the final score inside their range. When they disagree a lot, it says so.</li>
            <li><b>3</b>Every score opens up to show its reason, its working and its sources. Owner overrides are shown with their reasons.</li>
          </ol>
          <Actions><Button ghost href="/methodology">Read the method</Button></Actions>
        </Sheet>
        <Sheet title="Highest-rated races so far" note={best.length ? "Grows as more races are analysed" : undefined}>
          {best.length ? (
            <ol className={s.best}>
              {best.map((r) => (
                <li key={`${r.season}-${r.round}`}>
                  <a href={`/rounds/${r.season}-${r.round}`}>{shortName(r.name)} {r.season}</a>
                  <Score score={r.score} />
                </li>
              ))}
            </ol>
          ) : <Awaits>Waiting for the first rated race.</Awaits>}
        </Sheet>
      </Sheets>
    </main>
  );
}
