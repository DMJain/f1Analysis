import type { ReactNode } from "react";
import { Icons } from "@f1/ui";
import { Chip } from "../../ui/chip";
import { humanise } from "./breakdown";
import css from "./score.module.css";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Obj = { [key: string]: Json };

// The council's five lenses (pipeline council.MEMBERS), in the order the council table lists them.
const LENS: Record<string, [string, string]> = {
  analyst: ["Analyst", "the data: car potential, teammate gaps, lap times, stints"],
  racer: ["Racer", "what the car allowed on track: start, racecraft, tyres, traffic"],
  engineer: ["Engineer", "strategy and the car: stops, tyre calls, reliability, upgrades"],
  fan: ["Fan", "the season's context and history, no favourites"],
  bias_auditor: ["Bias auditor", "bias, hype and what the others missed"],
};

export type Fact = { id: string; kind: string; session: string | null; subject: string; value: Json; source: string; note?: string; urls?: string[] };
type Claim = { id: string; statement: string; tier: number; urls: string[]; kind?: string; subject?: string | null; date?: string | null };
type Quote = { file: string; url: string | null; text: string };
type Item = { item: string; question: string; facts: string[]; ledger: string[]; claims: Claim[]; quotes: Quote[]; gap: string | null };
export type Pack = { subject: string; kind: string; name: string; note: string | null; source: string; items: Item[]; facts: Fact[]; ledger: Obj[] };
export type Research = {
  season_dossier: { season: number; built_at: string; claims: Claim[]; rounds: Obj[] } | null;
  weekend: { facts: Fact[]; dossier: Claim[]; incidents: Obj[]; luck: Obj[]; calls: Obj[]; stewarding: Obj[]; luck_flag: string | null; log: Obj[] } | null;
  evidence: { manifest: Obj; packs: Record<string, Pack>; log: Obj[] } | null;
};

const isObj = (v: Json | undefined): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const num = (v: Json | undefined) => (typeof v === "number" ? v : null);
export const one = (v: number | null) => (v === null ? "NR" : v.toFixed(1));

/** A council-review breakdown (ADR 0004) has the council's median; older runs' breakdowns don't. */
export const isCouncil = (b: Json): b is Obj => isObj(b) && isObj(b.council) && "median" in b;
export const isSplit = (b: Json) => isCouncil(b) && b.split === true;

/** One line for a fact's value: its plain fields as "key value". */
export function valueText(v: Json): string {
  if (v === null) return "missing";
  if (Array.isArray(v)) return v.map(valueText).join(", ");
  if (isObj(v)) return Object.entries(v).filter(([, x]) => x !== null && typeof x !== "object").map(([k, x]) => `${k.replace(/_/g, " ")} ${x}`).join(", ");
  return String(v);
}

export const factText = (f: Fact) => [f.kind.replace(/_/g, " "), f.session, valueText(f.value)].filter(Boolean).join(" · ");

/** One line for a ledger entry: incident (I), luck (L), call owner (C) or stewarding decision (R). */
export function ledgerText(e: Obj): string {
  const id = String(e.id ?? "");
  const lap = e.lap === null || e.lap === undefined ? "" : `lap ${e.lap}`;
  if (id.startsWith("I")) {
    const fault = Array.isArray(e.fault) ? e.fault.filter(isObj).map((f) => `${f.driver} ${f.percent}%`).join(", ") : "";
    return [lap, String(e.what ?? ""), fault && `fault ${fault}`, e.confidence === "low" ? "low confidence" : ""].filter(Boolean).join(" · ");
  }
  if (id.startsWith("L")) {
    const n = num(e.positions) ?? 0;
    return [`${e.driver} ${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n)} ${Math.abs(n) === 1 ? "position" : "positions"}`, String(e.cause ?? "").replace(/_/g, " "), lap,
      String(e.note ?? "")].filter(Boolean).join(" · ");
  }
  if (id.startsWith("C")) return [`${e.driver}`, lap, `${e.call} call`, `owner ${e.owner}`, String(e.evidence ?? "")].filter(Boolean).join(" · ");
  if (id.startsWith("R")) return [String(e.decision ?? ""), String(e.session ?? ""), lap].filter(Boolean).join(" · ");
  return valueText(e);
}

export function Links({ urls }: { urls: string[] }) {
  return <>{urls.map((u) => <a key={u} href={u} className={css.src} target="_blank" rel="noreferrer">{new URL(u).hostname.replace(/^www\./, "")}<Icons.External size={12} /></a>)}</>;
}

export type Lookup = { facts: Map<string, Fact>; ledger: Map<string, Obj> };

/** Fact IDs and ledger IDs resolved across the data sheet, the research facts and the ledgers. */
export function lookup(sheet: Fact[], research: Research | null): Lookup {
  const w = research?.weekend;
  const packs = Object.values(research?.evidence?.packs ?? {});
  const facts = new Map([...sheet, ...(w?.facts ?? []), ...packs.flatMap((p) => p.facts)].map((f) => [f.id, f]));
  const ledger = new Map([...(w?.incidents ?? []), ...(w?.luck ?? []), ...(w?.calls ?? []), ...(w?.stewarding ?? []), ...packs.flatMap((p) => p.ledger)]
    .map((e) => [String(e.id), e]));
  return { facts, ledger };
}

/** The pack's subject key for a rating: driver id, team:<id> or race. */
export const packKey = (kind: string, subject: string) => (kind === "team" ? `team:${subject}` : kind === "race" ? "race" : subject);

// A council-review score opened: the council by lens (first score, re-check, final), median, spread and split, the Chair's
// move and bound flag, the breakdown, and the evidence pack with every ID resolved.
export function ScoreDetail({ b, score, pack, ids }: { b: Obj; score: number | null; pack: Pack | null; ids: Lookup }) {
  return (
    <>
      <Council b={b} score={score} />
      <Parts b={b} />
      <section className={css.block} aria-labelledby="evidence-title">
        <h3 id="evidence-title" className={css.h3}>Evidence</h3>
        {Array.isArray(b.fact_ids) && b.fact_ids.length > 0 && <p className={css.small}>Chair cites: <Ids ids={b.fact_ids.map(String)} look={ids} /></p>}
        {Array.isArray(b.evidence) && b.evidence.length > 0 && (
          <ul className={css.list} aria-label="Council's evidence">
            {b.evidence.filter(isObj).map((e, i) => <li key={i}>{String(e.point)} <Ids ids={Array.isArray(e.ids) ? e.ids.map(String) : []} look={ids} /></li>)}
          </ul>
        )}
      </section>
      {pack ? <PackView pack={pack} ids={ids} /> : <p className={css.small}>No evidence pack for this subject in this run.</p>}
    </>
  );
}

function Ids({ ids, look }: { ids: string[]; look: Lookup }) {
  return <>{ids.map((id) => {
    const f = look.facts.get(id);
    const e = look.ledger.get(id);
    const title = f ? factText(f) : e ? ledgerText(e) : "not found in this run";
    return <abbr key={id} title={title} className={css.id}>{id} </abbr>;
  })}</>;
}

function Council({ b, score }: { b: Obj; score: number | null }) {
  const council = b.council as Obj;
  const first = isObj(b.first) ? b.first : {};
  const rechecks = isObj(b.rechecks) ? b.rechecks : {};
  const nr = isObj(b.nr) ? b.nr : {};
  const dropped = Array.isArray(b.dropped) ? b.dropped.filter(isObj) : [];
  const members = [...new Set([...Object.keys(LENS), ...Object.keys(council)])].filter((m) => m in council || dropped.some((d) => d.member === m));
  const split = b.split === true;
  return (
    <section className={css.block} aria-labelledby="council-title">
      <h3 id="council-title" className={css.h3}>Council</h3>
      <table className={css.council} aria-labelledby="council-title">
        <thead><tr><th scope="col">Member</th><th scope="col">Lens</th><th scope="col">Score</th></tr></thead>
        <tbody>
          {members.map((m) => {
            const [title, lens] = LENS[m] ?? [humanise(m), ""];
            const gone = dropped.find((d) => d.member === m);
            const re = isObj(rechecks[m]) ? rechecks[m] : null;
            const s = num(council[m]);
            return (
              <tr key={m}>
                <th scope="row">{title}</th>
                <td className={css.lens}>
                  {lens}
                  {re && <span className={css.re}>re-checked: {num(re.after) === num(re.before) ? `kept ${one(num(re.after))}` : `${one(num(re.before))} → ${one(num(re.after))}`}{re.reason ? ` (${re.reason})` : ""}</span>}
                  {!re && num(first[m]) !== null && num(first[m]) !== s && <span className={css.re}>first {one(num(first[m]))}</span>}
                  {typeof nr[m] === "string" && <span className={css.re}>NR: {String(nr[m]).replace(/_/g, " ")}</span>}
                  {gone && <span className={css.re}>{String(gone.reason)}</span>}
                </td>
                <td className={css.num}>{m in council ? one(s) : "dropped"}</td>
              </tr>
            );
          })}
        </tbody>
        <tbody className={css.sum}>
          <tr><th scope="row">Median</th><td /><td className={css.num}>{one(num(b.median))}</td></tr>
          <tr data-split={split || undefined}>
            <th scope="row">Spread</th>
            <td>{split && <Chip tone="paused">split</Chip>} {num(b.min) !== null && `${one(num(b.min))}–${one(num(b.max))}`}</td>
            <td className={css.num}>{num(b.spread)?.toFixed(1) ?? "–"}</td>
          </tr>
          {num(b.chair_score) !== null && <tr><th scope="row">Chair</th><td /><td className={css.num}>{one(num(b.chair_score))}</td></tr>}
          <tr className={css.final}><th scope="row">Final</th><td /><td className={css.num}>{one(score)}</td></tr>
        </tbody>
      </table>
      {typeof b.bound === "string" && <p role="note" className={css.flag}><Icons.Warning size={14} /> <span><strong>Chair bound:</strong> {b.bound}</span></p>}
      {typeof b.why_flag === "string" && <p role="note" className={css.flag}><Icons.Warning size={14} /> <span><strong>Why flagged:</strong> {b.why_flag}</span></p>}
      {typeof b.nr_reason === "string" && <p className={css.small}>NR reason: {b.nr_reason.replace(/_/g, " ")}</p>}
      {typeof b.integrity_flag === "string" && <p role="note" className={css.flag}><Icons.Flag size={14} /> <span><strong>Integrity flag:</strong> {b.integrity_flag}</span></p>}
    </section>
  );
}

function Parts({ b }: { b: Obj }) {
  const rows: [string, ReactNode][] = [];
  if ("car_potential" in b) {
    const mistakes = Array.isArray(b.mistakes) ? b.mistakes.filter(isObj) : [];
    const occ = isObj(b.occasion) ? b.occasion : null;
    rows.push(["Car potential", String(b.car_potential ?? "unknown")], ["On-course result", String(b.on_course_result ?? "unknown")],
      ["Luck removed", String(b.luck_removed ?? "unknown")],
      ["Mistakes", mistakes.length ? mistakes.map((m) => `${m.what} · fault ${m.fault_percent}%`).join("; ") : "none"],
      ["Occasion", occ ? `${num(occ.value)! > 0 ? "+" : ""}${occ.value} · ${occ.reason}` : "none"]);
    if (b.note) rows.push(["Note", String(b.note)]);
  }
  if (isObj(b.categories)) for (const [k, v] of Object.entries(b.categories)) rows.push([humanise(k), String(v)]);
  if (!rows.length) return null;
  return (
    <section className={css.block} aria-labelledby="parts-title">
      <h3 id="parts-title" className={css.h3}>Breakdown</h3>
      <dl className={css.parts}>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </section>
  );
}

// The evidence pack: each checklist question in order, opened to its facts, ledger entries, sourced claims, quotes, or its gap.
function PackView({ pack, ids }: { pack: Pack; ids: Lookup }) {
  const gaps = pack.items.filter((i) => i.gap).length;
  return (
    <section className={css.block} aria-labelledby="pack-title">
      <h3 id="pack-title" className={css.h3}>Evidence pack</h3>
      <p className={css.small}>{pack.items.length - gaps} of {pack.items.length} questions answered · {gaps} {gaps === 1 ? "gap" : "gaps"}{pack.source === "code" ? " · built by code (the Retriever failed)" : ""}{pack.note ? ` · ${pack.note}` : ""}</p>
      {pack.items.map((i) => (
        <details key={i.item} className={css.item}>
          <summary>{i.question}{i.gap && <> <Chip tone="muted">gap</Chip></>}</summary>
          <ul className={css.list}>
            {i.facts.map((id) => <li key={id}><b className={css.id}>{id}</b> {ids.facts.has(id) ? factText(ids.facts.get(id)!) : "not found in this run"}</li>)}
            {i.ledger.map((id) => <li key={id}><b className={css.id}>{id}</b> {ids.ledger.has(id) ? ledgerText(ids.ledger.get(id)!) : "not found in this run"}</li>)}
            {i.claims.map((c) => <li key={c.id}><b className={css.id}>{c.id}</b> {c.statement} · tier {c.tier} <Links urls={c.urls} /></li>)}
          </ul>
          {i.quotes.map((q, n) => (
            <blockquote key={n} className={css.quote}>{q.text}{q.url && <> <Links urls={[q.url]} /></>}</blockquote>
          ))}
          {i.gap && <p className={css.gap}>Gap: {i.gap}</p>}
        </details>
      ))}
    </section>
  );
}
