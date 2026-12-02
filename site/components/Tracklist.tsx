import { Icons, teamStripe } from "@f1/ui";
import { Score } from "./Tape";
import s from "./Tracklist.module.css";

// Side A / side B: two columns when the fold is wide enough, one after the other otherwise.
export function Sides({ children, single = false }: { children: React.ReactNode; single?: boolean }) {
  return <div className={single ? s.single : s.sides}>{children}</div>;
}

export function Side({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <section className={s.side} aria-label={label}>
      <h3>{label}</h3>
      <ol className={s.list}>{children}</ol>
    </section>
  );
}

// A team's colours as a 4px stripe (a full-height mark in the row, not a box edge).
export function TeamStripe({ team }: { team?: string | null }) {
  const c = [teamStripe(team)].flat();
  const stops = c.map((x, i) => `${x} ${(i / c.length) * 100}% ${((i + 1) / c.length) * 100}%`).join(", ");
  return <i className={s.stripe} style={{ "--team": `linear-gradient(${stops})` } as React.CSSProperties} aria-hidden="true" />;
}

// An analysed row: the whole row opens the tape it names.
export function Track({ href, num, title, sub, score, team, note }: {
  href: string; num?: string; title: string; sub?: React.ReactNode; score: number | null | undefined; team?: string | null; note?: string | null;
}) {  // score undefined: nothing was scored, so no plate (null is an NR plate)
  return (
    <li>
      <a className={`${s.row} ${s.done}`} href={href}>
        <span className={s.num}>{team !== undefined ? <TeamStripe team={team} /> : num}</span>
        <span className={s.what}>
          <b>{title}</b>
          {note && <span className={s.note}>{note}</span>}
        </span>
        {sub ? <em className={s.sub}>{sub}</em> : <span className={s.sub} />}
        {score === undefined ? <span /> : <Score score={score} />}
        <Icons.ArrowRight size={18} className={s.arrow} />
      </a>
    </li>
  );
}

// A row that is coming: pencil grey, not a link.
export function Pending({ num, title, sub = "not analysed yet" }: { num?: string; title: string; sub?: string }) {
  return (
    <li className={`${s.row} ${s.todo}`}>
      <span className={s.num}>{num}</span>
      <span className={s.what}><b>{title}</b></span>
      <em className={s.sub}>{sub}</em>
    </li>
  );
}
