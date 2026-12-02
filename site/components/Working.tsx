import { Icons, Value, words, type Json } from "@f1/ui";
import type { Rating, Review, Split } from "../lib/data";
import { fmt, statusText } from "../lib/format";
import { Score } from "./Tape";
import { TeamStripe } from "./Tracklist";
import s from "./Working.module.css";

type Part = { label: string; at: number; len: number; value: number; kind: "start" | "add" | "deduct" | "eye" | "total" };
const num = (v: Json | undefined): number | null => (typeof v === "number" ? v : v && typeof v === "object" && !Array.isArray(v) && typeof v.value === "number" ? v.value : null);
const label = (x: Json) => words(x && typeof x === "object" && !Array.isArray(x) ? String(x.name ?? x.what ?? x.id ?? x.kind ?? "item") : String(x));
const list = (v: Json | undefined) => (Array.isArray(v) ? v : []);

// The score as a sum on a 0–10 track: start, each addition and deduction from where the last one ended, then the score.
export function parts(bd: Record<string, Json>, score: number | null, review?: Review): Part[] {
  const start = num(bd.start);
  if (start === null) return [];
  const out: Part[] = [{ label: "Start", at: 0, len: start, value: start, kind: "start" }];
  let at = start;
  for (const a of list(bd.additions)) {
    const v = num(a);
    if (v) { out.push({ label: label(a), at, len: v, value: v, kind: "add" }); at += v; }
  }
  const capped = num(bd.after_cap);
  if (capped !== null && capped < at) at = capped;
  for (const d of list(bd.deductions)) {
    const v = num(d);
    if (v) { at -= v; out.push({ label: label(d), at, len: v, value: -v, kind: "deduct" }); }
  }
  const eye = num((review?.eye_test ?? bd.eye_test) as Json);
  if (eye) out.push({ label: "Eye test", at: eye > 0 ? at : at + eye, len: Math.abs(eye), value: eye, kind: "eye" });
  if (score !== null) out.push({ label: review?.override ? "Score (owner override)" : "Score", at: 0, len: score, value: score, kind: "total" });
  return out;
}

const pct = (x: number) => `${Math.max(0, Math.min(100, x * 10))}%`;
const signed = (p: Part) => (p.kind === "add" || p.kind === "eye" || p.kind === "deduct" ? `${p.value > 0 ? "+" : "−"}${fmt(Math.abs(p.value))}` : fmt(p.value));

// The owner's changes, always shown with the reason.
export function Owner({ review, session }: { review?: Review; session?: string }) {
  if (!review || (!review.override && !review.eye_test)) return null;
  const on = session ? ` (${session})` : "";
  return (
    <ul className={s.owner}>
      {review.override && <li><Icons.Flag size={16} /><span><b>Owner override{on}: {fmt(review.override.score)}</b> (computed {review.computed?.score ?? review.computed?.status}). Why: {review.override.reason}</span></li>}
      {review.eye_test && <li><Icons.Star size={16} /><span><b>Eye test{on}: {review.eye_test.value > 0 ? "+" : ""}{review.eye_test.value}</b>. Why: {review.eye_test.reason}</span></li>}
    </ul>
  );
}

// A council split: the reviewers far apart on a score (the export says when, at the numbers file's threshold).
const range = (sp: Split) => `council split ${sp.min}–${sp.max}`;
export function SplitNote({ split, explain = false }: { split?: Split | null; explain?: boolean }) {
  if (!split?.big) return null;
  return (
    <span className={s.split}>
      <b>{range(split)}</b>
      {explain && <> · The reviewers disagreed by {split.max - split.min} points on this one, and the Chair settled it inside their range (half a point beyond only when a fact backs that up). Read it as a call on real disagreement, not a score they all shared.</>}
    </span>
  );
}

// One score's working: its why, any council split, bars to exact length (older runs), the confidence, and every figure behind it.
export function Working({ title, rating, extra }: { title: string; rating: Rating; extra?: Record<string, Json> }) {
  const { review, ...rest } = rating.breakdown;
  const ps = rating.status === "rated" ? parts(rest, rating.score, review) : [];
  const neutral = list(rest.neutralisations);
  const why = rating.why ?? rating.one_liner;
  return (
    <section className={s.working} aria-label={`${title} working`}>
      <h4>{title} <span>{statusText(rating)}</span></h4>
      {why && <p className={s.line}>{why}</p>}
      <SplitNote split={rating.split} explain />
      {ps.length > 0 && (
        <ol className={s.bars}>
          {ps.map((p, i) => (
            <li key={i} className={s[p.kind]}>
              <span className={s.lab}>{p.label}</span>
              <span className={s.track}><i style={{ "--at": pct(p.at), "--len": pct(p.len) } as React.CSSProperties} /></span>
              <b>{signed(p)}</b>
            </li>
          ))}
          {neutral.map((n, i) => (
            <li key={`n${i}`} className={s.neutral}><span className={s.lab}>{label(n)}</span><span className={s.track} /><b>neutralised</b></li>
          ))}
        </ol>
      )}
      <p className={s.conf}>Data confidence: {rating.confidence ?? "unknown"}</p>
      <details className={s.all}>
        <summary>Every figure behind it <Icons.ChevronDown size={16} /></summary>
        <Value value={{ ...rest, ...extra } as Json} />
      </details>
    </section>
  );
}

// A tracklist row that opens in place: identity on the left, the score on the right as the toggle.
export function RatedRow({ team, name, href, teamHref, teamLabel, score, oneLiner, split, owner, open = false, children }: {
  team?: string | null; name: string; href?: string; teamHref?: string; teamLabel?: string; score: number | null; oneLiner?: string | null;
  split?: Split | null; owner?: React.ReactNode; open?: boolean; children: React.ReactNode;
}) {
  return (
    <li className={s.rated}>
      <div className={s.head}>
        <TeamStripe team={team} />
        <div className={s.who}>
          <p className={s.name}>
            {href ? <a href={href}>{name}</a> : name}
            {teamLabel && <>{" "}<span className={s.team}>{teamHref ? <a href={teamHref}>{teamLabel}</a> : teamLabel}</span></>}
          </p>
          {oneLiner && <p className={s.line}>{oneLiner}</p>}
          <SplitNote split={split} />
          {owner}
        </div>
      </div>
      <details className={s.open} open={open}>
        <summary>
          <span className="visually-hidden">How {name}&rsquo;s scores add up: </span><Score score={score} /><Icons.ChevronDown size={18} className={s.chev} />
        </summary>
        <div className={s.body}>{children}</div>
      </details>
    </li>
  );
}
