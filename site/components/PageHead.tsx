import s from "./PageHead.module.css";

// Heading for the directory pages (Seasons, Races, Drivers, Teams): the title, then a meta line under it.
export function PageHead({ title, meta }: { title: string; meta: React.ReactNode }) {
  return (
    <header className={s.head}>
      <h1>{title}</h1>
      <p>{meta}</p>
    </header>
  );
}
