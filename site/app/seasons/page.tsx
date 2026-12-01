import { PageHead } from "../../components/PageHead";
import { Awaits } from "../../components/Sheet";
import { Shelf } from "../../components/Shelf";
import { readSeason, seasonsIndex, type Season } from "../../lib/data";
import { plural } from "../../lib/format";

export const metadata = { title: "Seasons · F1 Analysis" };

export default function Seasons() {
  const index = seasonsIndex();
  const seasons = index.map((x) => readSeason(x.season)).filter((x): x is Season => !!x);
  const total = index.reduce((n, x) => n + x.published, 0);
  return (
    <main>
      <PageHead title="Seasons" meta={`${plural(total, "race")} analysed across ${plural(index.filter((x) => x.published).length, "season")}. Pick a season to see its calendar and season view.`} />
      {seasons.length ? (
        <Shelf id="seasons" title="On the shelf" note="Races analysed / races in the calendar"
          volumes={seasons.map((x) => {
            const n = x.rounds.filter((r) => r.published).length;
            return { href: `/seasons/${x.season}`, title: String(x.season), sub: `${n}/${x.rounds.length}`, empty: !n };
          })} />
      ) : <Awaits>No seasons published yet.</Awaits>}
    </main>
  );
}
