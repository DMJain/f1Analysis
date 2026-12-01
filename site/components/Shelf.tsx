import s from "./Shelf.module.css";

export type Volume = { href?: string; title: string; sub: React.ReactNode; on?: boolean; empty?: boolean; vars?: React.CSSProperties };

// A shelf of spines. The current one sits lifted off the shelf; volumes with nothing analysed are pencil grey.
export function Shelf({ title, note, volumes, id }: { title: string; note?: React.ReactNode; volumes: Volume[]; id?: string }) {
  return (
    <section className={s.shelf} aria-labelledby={id ?? "shelf"}>
      <header className={s.head}>
        <h2 id={id ?? "shelf"}>{title}</h2>
        {note && <p>{note}</p>}
      </header>
      <ul className={s.spines}>
        {volumes.map((v) => {
          const cls = `${s.spine} ${v.on ? s.on : ""} ${v.empty ? s.empty : ""}`;
          const body = <><b>{v.title}</b><small>{v.sub}</small></>;
          return (
            <li key={v.title} style={v.vars}>
              {v.href ? <a className={cls} href={v.href} aria-current={v.on ? "page" : undefined}>{body}</a> : <span className={cls}>{body}</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
