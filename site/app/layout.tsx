import "@f1/ui/tokens.css";
import { Nav } from "../components/Nav";
import s from "./layout.module.css";

export const metadata = { title: "F1 Analysis", description: "Every Formula 1 race since 2010, rated driver by driver, with the working shown." };

const LINKS = [["/seasons", "Seasons"], ["/rounds", "Races"], ["/drivers", "Drivers"], ["/teams", "Teams"], ["/methodology", "How we rate"]];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={s.body}>
        <a className={s.skip} href="#main">Skip to content</a>
        <Nav />
        <div id="main" className={s.page}>{children}</div>
        <footer className={s.foot}>
          <a className={s.footLogo} href="/">F1 Analysis</a>
          <nav aria-label="Footer">
            <ul className={s.footLinks}>{LINKS.map(([href, label]) => <li key={href}><a href={href}>{label}</a></li>)}</ul>
          </nav>
          <p className={s.footNote}>Data: Jolpica, FastF1, OpenF1. Ratings: our published framework, every score with its working.</p>
        </footer>
      </body>
    </html>
  );
}
