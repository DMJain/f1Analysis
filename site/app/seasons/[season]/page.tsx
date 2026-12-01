import { SeasonView } from "@f1/ui";
import { notFound } from "next/navigation";
import { Calendar } from "../../../components/Calendar";
import { Shelf } from "../../../components/Shelf";
import { Awaits } from "../../../components/Sheet";
import { Actions, Button, FoldHead, Lede, Meta, Plate, Plates, Tape, Title } from "../../../components/Tape";
import { ids, params, readSeason, seasonsIndex, type Season } from "../../../lib/data";
import { fmt, longDate, median, plural } from "../../../lib/format";
import s from "./season.module.css";

export const dynamicParams = false;
export const generateStaticParams = () => params("season", ids("seasons"));

export async function generateMetadata({ params: p }: { params: Promise<{ season: string }> }) {
  return { title: `${(await p).season} season · F1 Analysis` };
}

export default async function SeasonPage({ params: p }: { params: Promise<{ season: string }> }) {
  const season = readSeason((await p).season);
  if (!season) notFound();
  const done = season.rounds.filter((r) => r.published);
  const scores = done.map((r) => r.published!.race_score).filter((x): x is number => x !== null);
  const latest = done.at(-1);
  const others = seasonsIndex().map((x) => readSeason(x.season)).filter((x): x is Season => !!x);
  const first = season.rounds[0], last = season.rounds.at(-1);
  return (
    <main className={s.page}>
      <Tape
        label={`${season.season} season`}
        spine={[`Season ${season.season}`, `${done.length} of ${season.rounds.length} analysed`]}
        front={<>
          <Title>{season.season} season</Title>
          <Meta>
            {plural(season.rounds.length, "round")}{first && last ? ` · ${longDate(first.date)} to ${longDate(last.date)}` : ""} · {done.length} analysed so far
          </Meta>
          <Plates>
            <Plate tone="hl" label="Analysed" value={`${done.length}/${season.rounds.length}`} />
            {scores.length > 0 && <Plate label="Median race" value={fmt(median(scores))} />}
          </Plates>
          <Lede>
            Each analysed round opens to its race story and every driver&rsquo;s score. The season view below sums drivers up without one combined number:
            median weekend, best three, consistency and repeated mistakes.
          </Lede>
          <Actions>
            {latest && <Button href={`/rounds/${season.season}-${latest.round}`}>Open the latest analysed race</Button>}
            <Button ghost href="#season-view">Season view</Button>
          </Actions>
        </>}
        fold={<>
          <FoldHead title={`${season.season} tracklist`} note={`${done.length} of ${season.rounds.length} analysed · grey rounds are coming`} />
          <Calendar season={season} />
        </>}
      />

      <section id="season-view" className={s.view}>
        {season.view.published ? <SeasonView view={season.view} /> : <Awaits>The season view appears once a round is analysed.</Awaits>}
      </section>

      {others.length > 1 && (
        <Shelf id="seasons" title="Other seasons" note="Races analysed / races in the calendar"
          volumes={others.map((x) => {
            const n = x.rounds.filter((r) => r.published).length;
            return { href: `/seasons/${x.season}`, title: String(x.season), sub: `${n}/${x.rounds.length}`, on: x.season === season.season, empty: !n };
          })} />
      )}
    </main>
  );
}
