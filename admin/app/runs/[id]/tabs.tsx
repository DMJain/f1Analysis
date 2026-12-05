import type { ReactNode } from "react";
import { reviewAction } from "../actions";
import { Chip } from "../../ui/chip";
import { signed } from "../../ui/numbers";
import { Links, factText, ledgerText, type Lookup, type Research } from "./score";
import css from "./tabs.module.css";

type Obj = { [key: string]: unknown };
type Claim = { id: string; statement: string; tier: number; urls: string[]; kind?: string; subject?: string | null; date?: string | null; topic?: string };
type Verdict = {
  decision: string; what: string; session: string | null; lap: number | null; drivers: string[]; verdict: string; merits: string; reasoning: string;
  deciding_call: boolean; normal_procedure: string | null; neutralised: { driver: string; positions: number; note: string }[]; learned_later: string | null;
  precedents: { case: string; date: string; url: string }[];
};
export type Verdicts = {
  headline: string | null; integrity_flag: string | null; stewarding: Verdict[]; benchmark: { lap: number | null; who: string; what: string; ideal: string; cost: string }[];
  missed: { point: string; ids: string[] }[]; log: Obj[];
};
type Source = { id: string; missing?: boolean; [key: string]: unknown };
export type Writing = {
  headline: string; story: string; script: string; article: string;
  evidence_file: { claim: string; by: string; path?: string; subject?: string; sources: Source[] }[];
  numbers: { checked: number; flagged: { owner: string; path: string; figure: string; kind: string; reason: string; outcome: string }[]; log: Obj[] };
  wording: { owner: string; path: string; word: string; text: string }[]; log: { part: string; reason: string }[];
};


function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className={css.section}>
      <h3 id={id} className={css.h3}>{title}</h3>
      {children}
    </section>
  );
}

const None = () => <p className={css.muted}>None.</p>;

// The weekend's ledgers (spec: Weekend research): incidents with fault split, luck in positions, who owned each call, stewarding rulings.
export function Ledgers({ weekend }: { weekend: NonNullable<Research["weekend"]> }) {
  const lap = (e: Obj) => (e.lap === null || e.lap === undefined ? "" : String(e.lap));
  return (
    <div className={css.stack}>
      {weekend.luck_flag && <p role="note" className={css.flag}>{weekend.luck_flag}</p>}
      <Section id="led-incidents" title="Incident ledger">
        {weekend.incidents.length === 0 ? <None /> : (
          <table aria-labelledby="led-incidents">
            <thead><tr><th scope="col">ID</th><th scope="col">Lap</th><th scope="col">Drivers</th><th scope="col">What</th><th scope="col">Fault</th><th scope="col">Source</th></tr></thead>
            <tbody>{weekend.incidents.map((e) => (
              <tr key={String(e.id)}>
                <th scope="row">{String(e.id)}</th><td>{lap(e)}</td><td>{(e.drivers as string[]).join(", ")}</td><td>{String(e.what)}</td>
                <td>{(e.fault as { driver: string; percent: number }[]).map((f) => `${f.driver} ${f.percent}%`).join(", ")}</td>
                <td>{e.confidence === "low" ? <Chip tone="paused">low confidence</Chip> : e.source ? <Links urls={[String(e.source)]} /> : null}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Section>
      <Section id="led-luck" title="Luck ledger">
        {weekend.luck.length === 0 ? <None /> : (
          <table aria-labelledby="led-luck">
            <thead><tr><th scope="col">ID</th><th scope="col">Driver</th><th scope="col">Positions</th><th scope="col">Cause</th><th scope="col">Lap</th><th scope="col">Note</th></tr></thead>
            <tbody>{weekend.luck.map((e) => (
              <tr key={String(e.id)}>
                <th scope="row">{String(e.id)}</th><td>{String(e.driver)}</td><td className={css.num}>{signed(Number(e.positions))}</td>
                <td>{String(e.cause).replace(/_/g, " ")}</td><td>{lap(e)}</td><td>{String(e.note ?? "")}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Section>
      <Section id="led-calls" title="Call owners">
        {weekend.calls.length === 0 ? <None /> : (
          <table aria-labelledby="led-calls">
            <thead><tr><th scope="col">ID</th><th scope="col">Driver</th><th scope="col">Lap</th><th scope="col">Call</th><th scope="col">Owner</th><th scope="col">Evidence</th></tr></thead>
            <tbody>{weekend.calls.map((e) => (
              <tr key={String(e.id)}>
                <th scope="row">{String(e.id)}</th><td>{String(e.driver)}</td><td>{lap(e)}</td><td>{String(e.call)}</td><td>{String(e.owner)}</td>
                <td>{String(e.evidence ?? "")} <Links urls={(e.urls as string[]) ?? []} /></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Section>
      <Section id="led-stewarding" title="Stewarding rulings">
        {weekend.stewarding.length === 0 ? <None /> : (
          <ul className={css.list}>{weekend.stewarding.map((e) => (
            <li key={String(e.id)}>
              <b>{String(e.id)}</b> {ledgerText(e)} <Links urls={(e.urls as string[]) ?? []} />
              {(e.precedents as { case: string; url: string }[]).length > 0 && (
                <ul>{(e.precedents as { case: string; url: string }[]).map((p) => <li key={p.url}>{p.case} <Links urls={[p.url]} /></li>)}</ul>
              )}
            </li>
          ))}</ul>
        )}
      </Section>
    </div>
  );
}

function ClaimTable({ id, title, claims }: { id: string; title: string; claims: Claim[] }) {
  return (
    <Section id={id} title={title}>
      {claims.length === 0 ? <None /> : (
        <table aria-labelledby={id}>
          <thead><tr><th scope="col">ID</th><th scope="col">Claim</th><th scope="col">Subject</th><th scope="col">Tier</th><th scope="col">Sources</th></tr></thead>
          <tbody>{claims.map((c) => (
            <tr key={c.id}>
              <th scope="row">{c.id}</th><td className={css.text}>{c.statement}{c.kind && c.kind !== "claim" ? ` (${c.kind})` : ""}</td>
              <td>{c.subject ?? c.topic?.replace(/_/g, " ") ?? ""}</td><td className={css.num}>{c.tier}</td><td><Links urls={c.urls} /></td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </Section>
  );
}

// Both dossiers with a source for every claim: the season's (as this run's copy has it) and this weekend's.
export function Dossiers({ research }: { research: Research }) {
  const season = research.season_dossier;
  return (
    <div className={css.stack}>
      <ClaimTable id="dos-season" title="Season dossier" claims={season?.claims ?? []} />
      {season && season.rounds.length > 0 && (
        <details><summary>Earlier rounds in the season dossier ({season.rounds.length})</summary>
          <ul className={css.list}>{season.rounds.map((r) => <li key={String(r.round)}>R{String(r.round)} {String(r.name)}: {String(r.headline ?? "no headline")}</li>)}</ul>
        </details>
      )}
      <ClaimTable id="dos-weekend" title="Weekend dossier" claims={research.weekend?.dossier ?? []} />
    </div>
  );
}

// The Chair's stewarding verdicts: each decision beside the race score, never in it, with what it neutralised.
export function StewardingVerdicts({ verdicts }: { verdicts: Verdicts }) {
  if (verdicts.stewarding.length === 0) return <p className={css.muted}>No stewarding decisions changed a result.</p>;
  return (
    <div className={css.stack}>
      {verdicts.stewarding.map((v) => (
        <details key={v.decision} open className={css.verdict}>
          <summary><b>{v.decision}</b> {v.what} · <Chip tone={v.verdict === "consistent" ? "published" : "paused"}>{v.verdict.replace(/_/g, " ")}</Chip>{v.deciding_call ? " · decided the result" : ""}</summary>
          <dl className={css.dl}>
            <div><dt>Merits</dt><dd>{v.merits}</dd></div>
            <div><dt>Reasoning</dt><dd>{v.reasoning}</dd></div>
            {v.normal_procedure && <div><dt>Normal procedure</dt><dd>{v.normal_procedure}</dd></div>}
            {v.neutralised.length > 0 && <div><dt>Neutralised</dt><dd>{v.neutralised.map((n) => `${n.driver} ${signed(n.positions)}: ${n.note}`).join("; ")}</dd></div>}
            {v.precedents.length > 0 && <div><dt>Precedents</dt><dd>{v.precedents.map((p) => <span key={p.url}>{p.case} <Links urls={[p.url]} /> </span>)}</dd></div>}
            {v.learned_later && <div><dt>Learned later</dt><dd>{v.learned_later}</dd></div>}
          </dl>
        </details>
      ))}
    </div>
  );
}

// The Chair's Benchmark: where the real decisions diverged from the ideal and what it cost; then three things a casual viewer missed.
export function BenchmarkVerdicts({ verdicts, ids }: { verdicts: Verdicts; ids: Lookup }) {
  return (
    <div className={css.stack}>
      <Section id="bench-title" title="Benchmark">
        <table aria-labelledby="bench-title">
          <thead><tr><th scope="col">Lap</th><th scope="col">Who</th><th scope="col">What happened</th><th scope="col">Ideal</th><th scope="col">Cost</th></tr></thead>
          <tbody>{verdicts.benchmark.map((b, i) => (
            <tr key={i}><td className={css.num}>{b.lap ?? "?"}</td><td>{b.who}</td><td className={css.text}>{b.what}</td><td className={css.text}>{b.ideal}</td><td>{b.cost}</td></tr>
          ))}</tbody>
        </table>
      </Section>
      <Section id="missed-title" title="What a casual viewer missed">
        <ul className={css.list}>{verdicts.missed.map((m, i) => (
          <li key={i}>{m.point} {m.ids.map((id) => <abbr key={id} title={ids.facts.has(id) ? factText(ids.facts.get(id)!) : undefined} className={css.id}>{id} </abbr>)}</li>
        ))}</ul>
      </Section>
    </div>
  );
}

const sourceText = (s: Source) => (s.missing ? `${s.id} (not found)` : s.id);

// The owner's edit of a Writer text (Markdown), saved on this run; the key resets the box when the saved text changes.
function EditText({ run, field, label, text }: { run: number; field: "script" | "article"; label: string; text: string }) {
  return (
    <form action={reviewAction} className={css.stack}>
      <input type="hidden" name="run" value={run} />
      <input type="hidden" name="kind" value="race" />
      <input type="hidden" name="subject" value="race" />
      <input type="hidden" name="session" value="race" />
      <input type="hidden" name="action" value={`edit:${field}`} />
      <textarea key={text} name="value" aria-label={label} className={css.md} rows={20} defaultValue={text} required />
      <div><button type="submit">Save {label.toLowerCase()}</button></div>
    </form>
  );
}

// What the Writer wrote, after the checks: the race story, the video script and the article (Markdown, shown as written), and
// the evidence file tying every claim to its sources.
export function WritingTab({ run, writing }: { run: number; writing: Writing }) {
  return (
    <div className={css.stack}>
      {writing.log.length > 0 && <ul className={css.notes} aria-label="Writer's notes">{writing.log.map((l, i) => <li key={i}>{l.part}: {l.reason}</li>)}</ul>}
      <Section id="w-story" title="Race story"><p className={css.prose}>{writing.story}</p></Section>
      <Section id="w-script" title="Video script"><EditText run={run} field="script" label="Video script" text={writing.script} /></Section>
      <Section id="w-article" title="Article"><EditText run={run} field="article" label="Article" text={writing.article} /></Section>
      <Section id="w-evidence" title="Evidence file">
        <table aria-labelledby="w-evidence">
          <thead><tr><th scope="col">Claim</th><th scope="col">By</th><th scope="col">Where</th><th scope="col">Sources</th></tr></thead>
          <tbody>{writing.evidence_file.map((e, i) => (
            <tr key={i}><td className={css.text}>{e.claim}</td><td>{e.by}</td><td>{e.path ?? e.subject ?? ""}</td><td>{e.sources.map(sourceText).join(", ")}</td></tr>
          ))}</tbody>
        </table>
      </Section>
    </div>
  );
}

// The number check (every figure the Chair and Writer wrote, against the data sheet) and the loaded-word flags.
export function ChecksTab({ writing }: { writing: Writing }) {
  const { numbers, wording } = writing;
  return (
    <div className={css.stack}>
      <Section id="c-numbers" title="Number check">
        <p>{numbers.checked} figures checked · {numbers.flagged.length} flagged</p>
        {numbers.flagged.length > 0 && (
          <table aria-labelledby="c-numbers">
            <thead><tr><th scope="col">Owner</th><th scope="col">Where</th><th scope="col">Figure</th><th scope="col">Why</th><th scope="col">Outcome</th></tr></thead>
            <tbody>{numbers.flagged.map((f, i) => (
              <tr key={i}><td>{f.owner}</td><td>{f.path}</td><td className={css.num}>{f.figure}</td><td className={css.text}>{f.reason}</td>
                <td><Chip tone={f.outcome === "corrected" ? "published" : f.outcome === "removed" ? "muted" : "paused"}>{f.outcome}</Chip></td></tr>
            ))}</tbody>
          </table>
        )}
        {numbers.log.length > 0 && <ul className={css.notes}>{numbers.log.map((l, i) => <li key={i}>{String(l.owner)}: {String(l.reason)}</li>)}</ul>}
      </Section>
      <Section id="c-wording" title="Wording flags">
        {wording.length === 0 ? <None /> : (
          <table aria-labelledby="c-wording">
            <thead><tr><th scope="col">Owner</th><th scope="col">Where</th><th scope="col">Word</th><th scope="col">In</th></tr></thead>
            <tbody>{wording.map((w, i) => <tr key={i}><td>{w.owner}</td><td>{w.path}</td><td><b>{w.word}</b></td><td className={css.text}>{w.text}</td></tr>)}</tbody>
          </table>
        )}
      </Section>
    </div>
  );
}
