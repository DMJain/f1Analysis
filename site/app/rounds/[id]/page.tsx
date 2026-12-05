import { countryTheme, Icons, teamName, themeVars, Value, type Json } from "@f1/ui";
import { Benchmark, namer, Stewarding } from "../../../components/Findings";
import { notFound } from "next/navigation";
import { Shelf } from "../../../components/Shelf";
import { Awaits, Sheet, Sheets } from "../../../components/Sheet";
import { Actions, Button, FoldHead, Lede, Meta, Plate, Plates, Score, Tape, Title } from "../../../components/Tape";
import { Owner, RatedRow, SplitNote, Working } from "../../../components/Working";
import { ids, params, read, readSeason, shortName, type Driver, type Round } from "../../../lib/data";
import { fmt, longDate, paragraphs, plural, raceText, scoreOf, unscored } from "../../../lib/format";
import s from "./round.module.css";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("rounds"));

const ORDER = ["weekend", "race", "sprint", "sprint_qualifying", "qualifying"];
const sessions = (d: Driver) => Object.entries(d.sessions).sort(([a], [b]) => (ORDER.indexOf(a) + 99) % 99 - (ORDER.indexOf(b) + 99) % 99);
const title = (k: string) => k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const headline = (d: Driver) => d.sessions.weekend ?? d.sessions.race ?? Object.values(d.sessions)[0];

export async function generateMetadata({ params: p }: { params: Promise<{ id: string }> }) {
  const r = read<Round>(`rounds/${(await p).id}.json`);
  return { title: r ? `${r.season} ${r.name} · F1 Analysis` : "F1 Analysis" };
}

export default async function RoundPage({ params: p }: { params: Promise<{ id: string }> }) {
  const r = read<Round>(`rounds/${(await p).id}.json`);
  if (!r) notFound();
  const season = readSeason(r.season);
  const race = scoreOf(r.race);
  const story = paragraphs(r.race.story);
  const name = namer(r.drivers);
  const analysed = season?.rounds.filter((x) => x.published) ?? [];
  const prev = analysed.filter((x) => x.round < r.round).at(-1);
  const next = analysed.find((x) => x.round > r.round);
  return (
    <main className={s.page} style={themeVars(countryTheme(r.country))}>
      <nav className={s.menu} aria-label="On this page">
        <ul>
          {[["story", "Story"], ["drivers", "Drivers"], ["teams", "Teams"], ["stewarding", "Stewarding"], ["benchmark", "Benchmark"], ["sources", "Sources"]].map(([id, label]) => (
            <li key={id}><a href={`#${id}`}>{label}</a></li>
          ))}
        </ul>
        <span className={s.hop}>
          {prev && <a href={`/rounds/${r.season}-${prev.round}`}><Icons.ArrowLeft size={14} /> R{prev.round} {shortName(prev.name)}</a>}
          {next && <a href={`/rounds/${r.season}-${next.round}`}>R{next.round} {shortName(next.name)} <Icons.ArrowRight size={14} /></a>}
        </span>
      </nav>
      <Tape
        label={`${r.season} ${r.name}`}
        spine={[shortName(r.name), `${r.season} · R${r.round}`]}
        front={<>
          {/* the headline leads; older exports have none and keep the race name as the title */}
          {r.headline ? <Title long={r.headline.length > 32}>{r.headline}</Title> : <Title>{r.name}</Title>}
          <Meta>
            {r.headline && `${r.name} · `}Round {r.round} · {longDate(r.date)} · {r.circuit}{r.locality ? `, ${r.locality}` : ""}, {r.country} · Data confidence: {r.data_confidence ?? "unknown"}
          </Meta>
          <Plates>
            <Plate tone="hl" label="Race" value={raceText(r.race)} />
            <Plate label="Drivers rated" value={r.drivers.length} />
            <Plate tone="plain" label="Version" value={r.version} />
          </Plates>
          {/* the whole story lives on the front flap, beside the tracklist, as on a real inlay card */}
          <section id="story" aria-label="Race story" className={s.story}>
            {story.length ? story.map((t, i) => (i === 0 ? <Lede key={i}>{t}</Lede> : <p key={i}>{t}</p>)) : <Awaits>The race story is still being written.</Awaits>}
          </section>
          {r.race.one_liner && <p className={s.oneLiner}>{r.race.one_liner}</p>}
          <Actions>
            <Button href="#drivers">See the driver ratings</Button>
            <Button ghost href="#stewarding">Stewarding · {plural(r.stewarding.length, "decision")}</Button>
          </Actions>
          <section id="race" className={s.scored} aria-labelledby="race-h">
            <h2 id="race-h">The race, scored{r.race.confidence && <small>Data confidence: {r.race.confidence}</small>}</h2>
            <ul className={s.cats}>
              <li className={s.cat}>
                <span className={s.catName}>Race</span>{unscored(r.race.status, r.race.score) ? <span className={s.unscored}>not scored</span> : <Score score={race} />}
                {r.race.one_liner && <span className={s.catLine}>{r.race.one_liner}</span>}
                {r.race.split?.big && <span className={s.catLine}><SplitNote split={r.race.split} explain /></span>}
              </li>
              {Object.entries(r.race.categories ?? {}).map(([c, v]) => (
                <li key={c} className={s.cat}>
                  <span className={s.catName}>{title(c)}</span><Score score={v.score} />
                  {(v.one_liner || v.note) && <span className={s.catLine}>{v.one_liner ?? v.note}</span>}
                </li>
              ))}
            </ul>
            <details className={s.more}>
              <summary>Every figure behind it <Icons.ChevronDown size={16} /></summary>
              <Value value={r.race.breakdown} />
            </details>
          </section>
        </>}
        fold={<>
          <FoldHead id="drivers" title="Driver ratings" note="Open any score to see how it adds up" />
          <ol className={s.rows}>
            {r.drivers.map((d, i) => {
              const h = headline(d);
              return (
                <RatedRow key={d.driver} team={d.team} name={d.name} href={`/drivers/${d.driver}`} teamHref={d.team ? `/teams/${d.team}` : undefined}
                  teamLabel={d.team ? teamName(d.team) : undefined} open={i === 0} score={h ? scoreOf(h) : null} oneLiner={d.one_liner} split={h?.split}
                  owner={sessions(d).map(([k, v]) => <Owner key={k} review={v.breakdown.review} session={k} />)}>
                  {sessions(d).map(([k, v]) => <Working key={k} title={title(k)} rating={v} />)}
                </RatedRow>
              );
            })}
          </ol>
          {!r.drivers.length && <Awaits>Driver ratings are not in this export yet.</Awaits>}
        </>}
      />

      <Sheets>
        <Sheet id="teams" title="Teams" note={plural(r.teams.length, "team")}>
          {r.teams.length ? (
            <ol className={s.rows}>
              {r.teams.map((t) => (
                <RatedRow key={t.team} team={t.team} name={teamName(t.team)} href={`/teams/${t.team}`} score={scoreOf(t)} oneLiner={t.one_liner} split={t.split}
                  owner={<Owner review={t.breakdown.review} />}>
                  <Working title="Team" rating={t} extra={{ categories: t.categories as Json }} />
                </RatedRow>
              ))}
            </ol>
          ) : <Awaits>Team ratings are not in this export yet.</Awaits>}
        </Sheet>
        <Sheet wide id="stewarding" title="Stewarding review" note={plural(r.stewarding.length, "decision")}>
          {r.integrity_flag && <p className={s.flag}><Icons.Flag size={18} /><span><b>Integrity flag:</b> {r.integrity_flag}</span></p>}
          <Stewarding decisions={r.stewarding} name={name} />
        </Sheet>

        <Sheet id="benchmark" title="The Benchmark" note="What should have happened, from what was known at the time">
          <Benchmark bench={r.benchmark} name={name} />
        </Sheet>
        <Sheet wide id="sources" title="Sources" note={plural(r.sources.length, "cited claim")}>
          {r.sources.length ? (
            <ol className={s.sources}>
              {r.sources.map((src) => (
                <li key={src.id}>
                  <b className={s.srcId}>{src.id}</b>
                  <span>{src.statement} <small>Tier {src.tier} {src.kind}</small></span>
                  <span className={s.links}>
                    {src.sources.map((l) => <a key={l.url} href={l.url} rel="noopener noreferrer">{l.outlet ?? l.url}<Icons.External size={14} /></a>)}
                  </span>
                </li>
              ))}
            </ol>
          ) : <Awaits>No sources in this export.</Awaits>}
        </Sheet>
      </Sheets>

      {season && (
        <Shelf id="season-shelf" title={`${r.season}, round by round`} note={`${season.rounds.filter((x) => x.published).length} of ${season.rounds.length} analysed`}
          volumes={season.rounds.map((x) => ({
            href: x.published ? `/rounds/${r.season}-${x.round}` : undefined, title: `R${x.round}`, on: x.round === r.round, empty: !x.published,
            sub: x.published ? `${shortName(x.name)}${unscored(x.published.race_status, x.published.race_score) ? "" : ` · ${fmt(x.published.race_score)}`}` : <>{shortName(x.name)}<span className="visually-hidden"> · not analysed yet</span></>, vars: x.published ? themeVars(countryTheme(x.country)) : undefined,
          }))} />
      )}

      <p className={s.version}>
        Version {r.version} · framework {r.framework.doc_sha256.slice(0, 12)} · numbers {r.framework.numbers_sha256.slice(0, 12)} · <a href={`/seasons/${r.season}`}>{r.season} calendar</a>
      </p>
    </main>
  );
}
