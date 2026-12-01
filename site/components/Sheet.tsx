import s from "./Sheet.module.css";

// Loose inlay sheets under the tape: one ruled paper per topic.
export const Sheets = ({ children, cols = 3 }: { children: React.ReactNode; cols?: 2 | 3 }) => <div className={`${s.sheets} ${s[`c${cols}`]}`}>{children}</div>;

export function Sheet({ title, id, note, wide = false, children }: { title: string; id?: string; note?: React.ReactNode; wide?: boolean; children: React.ReactNode }) {
  return (
    <section className={`${s.sheet} ${wide ? s.wide : ""}`} aria-labelledby={id ? `${id}-h` : undefined} id={id}>
      <header className={s.head}>
        <h2 id={id ? `${id}-h` : undefined}>{title}</h2>
        {note && <p>{note}</p>}
      </header>
      {children}
    </section>
  );
}

// A section that is waiting for data says what it awaits.
export const Awaits = ({ children }: { children: React.ReactNode }) => <p className={s.awaits}>{children}</p>;
