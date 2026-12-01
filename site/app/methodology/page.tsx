import { Icons, Value, type Json } from "@f1/ui";
import { Markdown, parse, slug } from "../../components/Markdown";
import { Awaits } from "../../components/Sheet";
import { read } from "../../lib/data";
import s from "./methodology.module.css";

export const metadata = { title: "How we rate · F1 Analysis" };

export default function Methodology() {
  const fw = read<{ doc: string; numbers: Json; doc_sha256: string; numbers_sha256: string }>("framework.json");
  const sections = fw ? parse(fw.doc).filter((b) => b.kind === "h" && b.level === 2) : [];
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
