import { Icons, scoreBand } from "@f1/ui";
import { fmt } from "../lib/format";
import s from "./Tape.module.css";

// One unfolded cassette insert: spine (identity in the subject colours), front flap (the headline), inner fold (the tracklist).
export function Tape({ spine, front, fold, label }: { spine: [string, string]; front: React.ReactNode; fold: React.ReactNode; label: string }) {
  return (
    <article className={s.tape} aria-label={label}>
      <div className={s.spine} aria-hidden="true"><span>{spine[0]}</span><span>{spine[1]}</span></div>
      <section className={`${s.front} ${s.ruled}`}>{front}</section>
      <section className={`${s.fold} ${s.ruled}`}>{fold}</section>
    </article>
  );
}

// A sentence-long title (a round's headline) steps down a size so it stays a few lines on a phone.
export const Title = ({ children, long = false }: { children: React.ReactNode; long?: boolean }) => <h1 className={`${s.title} ${long ? s.titleLong : ""}`}>{children}</h1>;
export const Meta = ({ children }: { children: React.ReactNode }) => <p className={s.meta}>{children}</p>;
export const Plates = ({ children }: { children: React.ReactNode }) => <div className={s.plates}>{children}</div>;
export const Lede = ({ children }: { children: React.ReactNode }) => <p className={s.lede}>{children}</p>;
export const Actions = ({ children }: { children: React.ReactNode }) => <div className={s.actions}>{children}</div>;

// A labelled plate: "hl" in the subject highlight, "ink" in the page ink, "score" on the calm score scale.
export function Plate({ label, value, tone = "ink" }: { label: string; value: React.ReactNode; tone?: "hl" | "ink" | "plain" }) {
  return <span className={`${s.plate} ${s[tone]}`}>{label} <b>{value}</b></span>;
}

// A score always prints its number on the band colour.
export function Score({ score, size = "md" }: { score: number | null; size?: "md" | "lg" }) {
  return <strong className={`${s.score} ${s[`band_${scoreBand(score)}`]} ${size === "lg" ? s.scoreLg : ""}`}>{fmt(score)}</strong>;
}

export function Button({ href, children, ghost = false }: { href: string; children: React.ReactNode; ghost?: boolean }) {
  return (
    <a className={`${s.btn} ${ghost ? s.ghost : ""}`} href={href}>
      {children}{!ghost && <Icons.ArrowRight size={18} />}
    </a>
  );
}

// The inner fold's heading: title with a short note under it.
export function FoldHead({ title, note, id }: { title: string; note?: React.ReactNode; id?: string }) {
  return (
    <header className={s.foldHead}>
      <h2 id={id}>{title}</h2>
      {note && <p>{note}</p>}
    </header>
  );
}
