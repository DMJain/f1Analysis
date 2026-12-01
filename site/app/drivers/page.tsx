import { PageHead } from "../../components/PageHead";
import { summary } from "../../components/Entries";
import { Awaits, Sheet, Sheets } from "../../components/Sheet";
import { Side, Sides, Track } from "../../components/Tracklist";
import { ids, read, type Entry } from "../../lib/data";
import { plural } from "../../lib/format";

export const metadata = { title: "Drivers · F1 Analysis" };

export default function Drivers() {
  const drivers = ids("drivers").map((id) => read<{ driver: string; name: string; entries: Entry[] }>(`drivers/${id}.json`)).filter((d) => !!d)
    .sort((a, b) => a.name.localeCompare(b.name));
  return (
    <main>
      <PageHead title="Drivers" meta={`${plural(drivers.length, "driver")} with at least one analysed weekend. The score shown is the median weekend.`} />
      {drivers.length ? (
        <Sheets cols={2}>
          <Sheet wide title="A to Z" note="Stripe = latest team">
            <Sides>
              <Side label="Drivers">
                {drivers.map((d) => (
                  <Track key={d.driver} href={`/drivers/${d.driver}`} team={d.entries.at(-1)?.team ?? null} title={d.name}
                    sub={plural(d.entries.length, "weekend")} score={summary(d.entries).median} />
                ))}
              </Side>
            </Sides>
          </Sheet>
        </Sheets>
      ) : <Awaits>No drivers published yet.</Awaits>}
    </main>
  );
}
