"use client";
import { usePathname } from "next/navigation";
import s from "./Nav.module.css";

const LINKS = [["/", "Home"], ["/seasons", "Seasons"], ["/rounds", "Races"], ["/drivers", "Drivers"], ["/teams", "Teams"]] as const;
// A round page belongs to Races, a season page to Seasons, and so on.
const current = (path: string, href: string) => (href === "/" ? path === "/" : path.startsWith(href));

export function Nav() {
  const path = usePathname() ?? "/";
  return (
    <header className={s.top}>
      <a className={s.logo} href="/">F1 Analysis</a>
      <nav aria-label="Main" className={s.nav}>
        {LINKS.map(([href, label]) => (
          <a key={href} href={href} aria-current={current(path, href) ? "page" : undefined}>{label}</a>
        ))}
      </nav>
      <a className={s.rate} href="/methodology" aria-current={current(path, "/methodology") ? "page" : undefined}>How we rate</a>
    </header>
  );
}
