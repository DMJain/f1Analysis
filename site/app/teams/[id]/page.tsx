import { NEUTRAL, teamName, teamTheme, themeVars } from "@f1/ui";
import { notFound } from "next/navigation";
import { bySeason, Entries, summary } from "../../../components/Entries";
import { Shelf } from "../../../components/Shelf";
import { Actions, Button, FoldHead, Meta, Plate, Plates, Tape, Title } from "../../../components/Tape";
import { ids, params, read, type Entry, type Link } from "../../../lib/data";
import { fmt, plural } from "../../../lib/format";
import s from "./team.module.css";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("teams"));
type TeamDoc = { team: string; entries: Entry[]; previous: Link[]; next: Link[] };

export async function generateMetadata({ params: p }: { params: Promise<{ id: string }> }) {
  return { title: `${teamName((await p).id)} · F1 Analysis` };
}

// A renamed team is its own page (keyed by constructor id), linked to the team before and after through the lineage map.
export default async function TeamPage({ params: p }: { params: Promise<{ id: string }> }) {
  const t = read<TeamDoc>(`teams/${(await p).id}.json`);
  if (!t) notFound();
  const published = new Set(ids("teams"));
  const seasons = bySeason(t.entries);
  const latest = seasons.at(-1)?.[1].at(-1);
  const { median, best } = summary(t.entries);
  const volume = (id: string, sub: string, on = false) => ({
    href: published.has(id) && !on ? `/teams/${id}` : undefined, title: teamName(id), on, empty: !published.has(id),
    sub: published.has(id) || on ? sub : `${sub} · not published yet`, vars: themeVars(teamTheme(id) ?? NEUTRAL),
  });
  const lineage = [
    ...t.previous.map((l) => volume(l.from, `before ${l.season}`)),
    volume(t.team, "this team", true),
    ...t.next.map((l) => volume(l.to, `from ${l.season}`)),
  ];
  return (
    <main className={s.page} style={themeVars(teamTheme(t.team) ?? NEUTRAL)}>
      <Tape
        label={teamName(t.team)}
        spine={[teamName(t.team), plural(t.entries.length, "race")]}
        front={<>
          <Title>{teamName(t.team)}</Title>
          <Meta>{plural(t.entries.length, "race")} analysed across {plural(seasons.length, "season")}</Meta>
          <Plates>
            <Plate tone="hl" label="Median race" value={fmt(median)} />
            <Plate label="Best" value={fmt(best)} />
          </Plates>
          {(t.previous.length > 0 || t.next.length > 0) && (
            <ul className={s.lineage}>
              {t.previous.map((l) => <li key={l.from}>Previously {published.has(l.from) ? <a href={`/teams/${l.from}`}>{teamName(l.from)}</a> : teamName(l.from)} (renamed {l.season}).</li>)}
              {t.next.map((l) => <li key={l.to}>Became {published.has(l.to) ? <a href={`/teams/${l.to}`}>{teamName(l.to)}</a> : teamName(l.to)} ({l.season}).</li>)}
            </ul>
          )}
          <Actions>
            {latest && <Button href={`/rounds/${latest.season}-${latest.round}`}>Latest analysed race</Button>}
            <Button ghost href="/teams">All teams</Button>
          </Actions>
        </>}
        fold={<>
          <FoldHead title="Analysed races" note="Team score per race; open a race for the breakdown" />
          <Entries entries={t.entries} />
        </>}
      />
      {lineage.length > 1 && <Shelf id="lineage" title="Lineage" note="The same outfit under each name" volumes={lineage} />}
    </main>
  );
}
