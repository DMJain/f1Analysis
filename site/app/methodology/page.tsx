import { Icons, Value, type Json } from "@f1/ui";
import { Markdown, parse, slug } from "../../components/Markdown";
import { Awaits } from "../../components/Sheet";
import { read } from "../../lib/data";
import s from "./methodology.module.css";

export const metadata = { title: "How we rate · F1 Analysis" };

export default function Methodology() {
  const fw = read<{ doc: string; numbers: Json; doc_sha256: string; numbers_sha256: string }>("framework.json");
  const sections = fw ? parse(fw.doc).filter((b) => b.kind === "h" && b.level === 2) : [];
  const council = fw?.numbers && typeof fw.numbers === "object" && !Array.isArray(fw.numbers) ? fw.numbers.council : null;
  const split = council && typeof council === "object" && !Array.isArray(council) && typeof council.big_split === "number" ? council.big_split : null;
  return (
    <main className={s.page}>
      <header className={s.head}>
        <h1>How we rate</h1>
        <p className={s.meta}>The liner notes: the framework every score follows, word for word as published.
          {fw && <> Framework {fw.doc_sha256.slice(0, 12)} · numbers {fw.numbers_sha256.slice(0, 12)}.</>}</p>
      </header>
      {!fw ? <section className={s.sheet}><Awaits>Nothing published yet. The framework appears here with the first published race.</Awaits></section> : (
        <div className={s.layout}>
          {sections.length > 1 && (
            <nav className={s.toc} aria-label="Sections">
              <h2>Contents</h2>
              <ol>{sections.map((b) => b.kind === "h" && <li key={b.text}><a href={`#${slug(b.text)}`}>{b.text}</a></li>)}</ol>
            </nav>
          )}
          <article className={s.sheet}>
            <section className={s.plain} aria-labelledby="plain-h">
              <h2 id="plain-h">How a score is made, in plain words</h2>
              <p>Code gathers the facts first: results, gaps, stints, stops, and researched context with a source for every claim.
                Then five AI reviewers, each with a different point of view (the data, the racer, the engineer, the fan, and one who hunts for bias),
                score every driver, team and race on their own, without seeing each other&rsquo;s scores.</p>
              <p>The score you see starts from the median: line the reviewers&rsquo; scores up and take the middle one, so one reviewer far off
                can&rsquo;t drag it. A Chair then writes the reason and may move the score only inside the reviewers&rsquo; range, or half a point
                beyond it when a fact backs that up. Code checks every number in what gets written.</p>
              <p>When the reviewers are {split ? `${split} points or more apart` : "far apart"}, the page says so with a &ldquo;council split&rdquo;
                beside the score: read that score as the Chair&rsquo;s call on real disagreement, not a verdict they all shared.</p>
            </section>
            <Markdown source={fw.doc} />
            <details className={s.numbers}>
              <summary>The numbers behind it <Icons.ChevronDown size={18} /></summary>
              <Value value={fw.numbers} />
            </details>
          </article>
        </div>
      )}
    </main>
  );
}
