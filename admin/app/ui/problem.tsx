import { Icons } from "@f1/ui";
import css from "./problem.module.css";

// A full-page problem panel: names what is wrong and how to fix it.
export function Problem({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main className={css.wrap}>
      <section className={css.panel} role="alert">
        <h1 className={css.title}><Icons.Warning size={22} /> {title}</h1>
        <div className={css.body}>{children}</div>
      </section>
    </main>
  );
}
