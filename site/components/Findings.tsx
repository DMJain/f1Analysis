import { teamName, Value, words, type Json } from "@f1/ui";
import { plural } from "../lib/format";
import { Awaits } from "./Sheet";
import s from "./Findings.module.css";

// The race page's Stewarding and Benchmark, read from the export shapes and told in words. Keys we don't know yet fall back to a tidy list.
type Obj = { [key: string]: Json };
const obj = (v: Json | undefined): Obj => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const arr = (v: Json | undefined): Json[] => (Array.isArray(v) ? v : []);
const str = (v: Json | undefined) => (typeof v === "string" && v.trim() ? v : null);
const lower = (t: string) => t.replace(/^./, (c) => c.toLowerCase());
const rest = (o: Obj, known: string[]) => {
  const out = Object.fromEntries(Object.entries(o).filter(([k, v]) => !known.includes(k) && v !== null && !(Array.isArray(v) && !v.length)));
  return Object.keys(out).length ? <div className={s.extra}><Value value={out} /></div> : null;
};
type Names = (id: string) => string;
export const namer = (drivers: { driver: string; name: string }[]): Names => {
  const m = new Map(drivers.map((d) => [d.driver, d.name]));
  return (id) => m.get(id) ?? words(id);
};
const range = (r: Json | undefined) => {
  const [a, b] = arr(r).filter((x): x is number => typeof x === "number");
  return a === undefined ? null : b === undefined || a === b ? `P${a}` : `P${a}–P${b}`;
};
const lap = (n: Json | undefined) => (typeof n === "number" ? (n === 0 ? "the start" : `lap ${n}`) : null);

// One stewarding decision: what was decided, our verdict in words, who, under which rule, and its effect.
function Decision({ d, name }: { d: Obj; name: Names }) {
  const drivers = arr(d.drivers).map((x) => name(String(x)));
  const proc = obj(d.procedure);
  const effects = [...arr(d.effects), ...arr(d.neutralised)].map(obj); // older runs: effects; the Chair: neutralised
  const over = obj(d.overturned);
  return (
    <li className={s.item}>
      <p className={s.lead}>
        <b>{typeof d.lap === "number" ? `Lap ${d.lap}` : str(d.session) ? words(String(d.session)) : "Decision"}: {str(d.what) ?? str(d.decision) ?? "decision"}</b>
        {str(d.verdict) && <span className={`${s.verdict} ${s[String(d.verdict)] ?? ""}`}>{lower(words(String(d.verdict)))}</span>}
      </p>
      {drivers.length > 0 && <p>{drivers.join(" and ")}{str(d.rules) && <> · {d.rules as string}</>}</p>}
      {str(d.description) && <p className={s.note}>{d.description as string}</p>}
      {str(d.merits) && <p>On the merits: {d.merits as string}</p>}
      {str(d.reasoning) && <p className={s.note}>{d.reasoning as string}</p>}
      {d.deciding_call === true && <p>This call decided the result.{str(d.normal_procedure) && ` The normal procedure would have given: ${d.normal_procedure}`}</p>}
      {str(over.original) && <p>Overturned by {String(over.by ?? "appeal")}; originally {String(over.original)}.</p>}
      {str(proc.note) && <p>Procedure {proc.consistent === false ? "not consistent" : "consistent"}: {String(proc.note)}</p>}
      {effects.length > 0 && (
        <ul className={s.sub}>
          {effects.map((e, i) => {
            const p = typeof e.positions === "number" ? e.positions : 0;
            return <li key={i}>{name(String(e.driver))}: {p === 0 ? "no positions" : `${p > 0 ? "gained" : "lost"} ${plural(Math.abs(p), "position")}`}{str(e.note) && ` (${e.note})`}</li>;
          })}
        </ul>
      )}
      {arr(d.precedents).length > 0 && (
        <ul className={s.sub}>
          {arr(d.precedents).map(obj).map((p, i) => <li key={i}>Precedent{p.season ? ` (${p.season})` : ""}: {String(p.case ?? p.description ?? p.ref ?? "")}</li>)}
        </ul>
      )}
      {str(d.learned_later) && <p>Learned later: {d.learned_later as string}</p>}
      {rest(d, ["decision", "what", "verdict", "lap", "drivers", "rules", "description", "procedure", "effects", "neutralised", "precedents", "overturned", "cites",
        "session", "kind", "source", "applied", "panel", "incident", "merits", "reasoning", "deciding_call", "normal_procedure", "learned_later", "urls"])}
    </li>
  );
}

export function Stewarding({ decisions, name }: { decisions: Json[]; name: Names }) {
  if (!decisions.length) return <Awaits>No decisions reviewed for this race.</Awaits>;
  return <ol className={s.list}>{decisions.map((d, i) => <Decision key={i} d={obj(d)} name={name} />)}</ol>;
}

// A subject's Ceiling and the calls it missed: "Max Verstappen: Ceiling P1–P3 from lap 1, on pace".
function Subject({ x, label }: { x: Obj; label: string }) {
  const c = obj(x.ceiling);
  const r = range(c.range);
  const actual = typeof x.actual === "number" ? `finished P${x.actual}` : null;
  const div = arr(x.divergences).map(obj);
  return (
    <li className={s.item}>
      <p>
        <b>{label}:</b> {r ? <>Ceiling {r}{lap(c.lap) && ` from ${lap(c.lap)}`}{str(c.basis) && `, on ${c.basis}`}</> : "no Ceiling given"}{actual && `; ${actual}`}
      </p>
      {div.length > 0 && (
        <ul className={s.sub}>
          {div.map((d, i) => {
            const cost = [typeof d.cost_positions === "number" && plural(d.cost_positions, "position"), typeof d.cost_s === "number" && `${d.cost_s} s`].filter(Boolean).join(", ");
            return <li key={i}>{lap(d.lap) ? `${words(lap(d.lap)!)}: ` : ""}should have {lower(String(d.ideal ?? ""))}{str(d.real) && `; did ${lower(String(d.real))}`}{cost && ` (cost ${cost})`}</li>;
          })}
        </ul>
      )}
    </li>
  );
}

// The Chair's Benchmark (council runs): where the ideal call differed from what happened, lap by lap.
function Divergences({ items, name }: { items: Obj[]; name: Names }) {
  return (
    <ul className={s.list}>
      {items.map((d, i) => (
        <li key={i} className={s.item}>
          <p><b>{words(lap(d.lap) ?? "the race")} · {name(String(d.who))}:</b> {String(d.what ?? "")}</p>
          <p>Should have: {String(d.ideal ?? "")}{str(d.cost) && <span className={s.note}> (cost: {String(d.cost)})</span>}</p>
        </li>
      ))}
    </ul>
  );
}

export function Benchmark({ bench, name }: { bench: Json; name: Names }) {
  if (Array.isArray(bench)) {
    return bench.length ? <Divergences items={bench.map(obj)} name={name} /> : <Awaits>The Benchmark found nothing to change in this race.</Awaits>;
  }
  const b = obj(bench);
  const points = arr(b.decision_points).map(obj);
  const drivers = arr(b.drivers).map(obj).filter((x) => x.ceiling || arr(x.divergences).length);
  const teams = arr(b.teams).map(obj).filter((x) => x.ceiling || arr(x.divergences).length);
  if (!points.length && !drivers.length && !teams.length) return <Awaits>The Benchmark has not been run for this race.</Awaits>;
  return (
    <div className={s.bench}>
      {drivers.length > 0 && <section><h3>Drivers</h3><ul className={s.list}>{drivers.map((x, i) => <Subject key={i} x={x} label={name(String(x.subject))} />)}</ul></section>}
      {teams.length > 0 && <section><h3>Teams</h3><ul className={s.list}>{teams.map((x, i) => <Subject key={i} x={x} label={teamName(String(x.subject))} />)}</ul></section>}
      {points.length > 0 && (
        <section>
          <h3>Decision points</h3>
          <ul className={s.list}>
            {points.map((p, i) => {
              const call = str(p.call) ?? arr(p.why).map((w) => String(w).replace(/: (\w+)$/, (_, id) => `: ${name(id)}`).replace(/_/g, " ")).join("; ");
              return (
                <li key={i} className={s.item}>
                  <p><b>{words(lap(p.lap) ?? "Decision")}:</b> {lower(call)}{str(p.known_then) && <span className={s.note}> (known then: {lower(String(p.known_then))})</span>}</p>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
