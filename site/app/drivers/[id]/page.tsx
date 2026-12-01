import { NEUTRAL, teamName, teamTheme, themeVars } from "@f1/ui";
import { notFound } from "next/navigation";
import { bySeason, Entries, summary } from "../../../components/Entries";
import { Awaits } from "../../../components/Sheet";
import { Shelf } from "../../../components/Shelf";
import { Actions, Button, FoldHead, Meta, Plate, Plates, Score, Tape, Title } from "../../../components/Tape";
import { TeamStripe } from "../../../components/Tracklist";
import { ids, params, read, shortName, type Entry } from "../../../lib/data";
import { fmt, plural, scoreOf } from "../../../lib/format";
import s from "./person.module.css";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("drivers"));
type DriverDoc = { driver: string; name: string; entries: Entry[] };

export async function generateMetadata({ params: p }: { params: Promise<{ id: string }> }) {
  return { title: `${read<DriverDoc>(`drivers/${(await p).id}.json`)?.name ?? "Driver"} · F1 Analysis` };
}

export default async function DriverPage({ params: p }: { params: Promise<{ id: string }> }) {
  const d = read<DriverDoc>(`drivers/${(await p).id}.json`);
  if (!d) notFound();
  const seasons = bySeason(d.entries);
  const latest = seasons.at(-1)?.[1].at(-1);
  const teams = [...new Set(d.entries.map((e) => e.team).filter((t): t is string => !!t))];
  const { median, best } = summary(d.entries);
  const hits = d.entries.filter((e) => scoreOf(e) !== null).sort((a, b) => scoreOf(b)! - scoreOf(a)!).slice(0, 3);
  const span = seasons.length ? `${seasons[0][0]}${seasons.length > 1 ? ` – ${seasons.at(-1)![0]}` : ""}` : "";
  return (
    <main className={s.page} style={themeVars(teamTheme(latest?.team) ?? NEUTRAL)}>
      <Tape
        label={d.name}
        spine={[d.name, span]}
        front={<>
          <Title>{d.name}</Title>
          <Meta>
            {plural(d.entries.length, "weekend")} analysed across {plural(seasons.length, "season")}
            {teams.length > 0 && <> · {teams.map((t, i) => <span key={t}>{i > 0 && ", "}<a href={`/teams/${t}`}>{teamName(t)}</a></span>)}</>}
          </Meta>
          <Plates>
            <Plate tone="hl" label="Median weekend" value={fmt(median)} />
            <Plate label="Best" value={fmt(best)} />
          </Plates>
          {teams.length > 0 && <div className={s.stripes} aria-hidden="true">{teams.map((t) => <TeamStripe key={t} team={t} />)}</div>}
          <p className={s.lede}>Rated weekend by weekend against the same framework as everyone else: median and best weekends, never one combined number.</p>
          {hits.length > 0 && (
            <section className={s.hits} aria-labelledby="hits">
              <h2 id="hits">Greatest hits so far</h2>
              <ol>
                {hits.map((e) => (
                  <li key={`${e.season}-${e.round}`}>
                    <a href={`/rounds/${e.season}-${e.round}`}><span>{shortName(e.race)}<small>{e.season}{e.team ? ` · ${teamName(e.team)}` : ""}</small></span><Score score={scoreOf(e)} /></a>
                  </li>
                ))}
              </ol>
            </section>
          )}
          <Actions>
            {latest && <Button href={`/rounds/${latest.season}-${latest.round}`}>Latest analysed weekend</Button>}
            <Button ghost href="#career">Season by season</Button>
          </Actions>
        </>}
        fold={<>
          <FoldHead title="Analysed weekends" note="Each side is a season" />
          <Entries entries={d.entries} withTeam />
        </>}
      />
      {seasons.length > 0 ? (
        <Shelf id="career" title="Career, one tape per season" note="Spine colour = his team that season"
          volumes={seasons.map(([y, es]) => {
            const team = es.at(-1)?.team;
            return { href: `/seasons/${y}`, title: String(y), sub: <>{team ? teamName(team) : ""}<br />{plural(es.length, "analysed", "analysed")}</>,
              on: y === latest?.season, vars: themeVars(teamTheme(team) ?? NEUTRAL) };
          })} />
      ) : <Awaits>No seasons yet.</Awaits>}
    </main>
  );
}
