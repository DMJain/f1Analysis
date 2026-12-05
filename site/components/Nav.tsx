"use client";
import { usePathname } from "next/navigation";
import s from "./Nav.module.css";

const LINKS = [["/seasons", "Seasons"], ["/drivers", "Drivers"], ["/teams", "Teams"]] as const;
// Races live under Seasons, so a round page marks Seasons.
const current = (path: string, href: string) => path.startsWith(href) || (href === "/seasons" && path.startsWith("/rounds"));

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
