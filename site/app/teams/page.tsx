import { teamName } from "@f1/ui";
import { PageHead } from "../../components/PageHead";
import { summary } from "../../components/Entries";
import { Awaits, Sheet, Sheets } from "../../components/Sheet";
import { Side, Sides, Track } from "../../components/Tracklist";
import { ids, read, type Entry } from "../../lib/data";
import { plural } from "../../lib/format";

export const metadata = { title: "Teams · F1 Analysis" };

export default function Teams() {
  const teams = ids("teams").map((id) => read<{ team: string; entries: Entry[] }>(`teams/${id}.json`)).filter((t) => !!t)
    .sort((a, b) => teamName(a.team).localeCompare(teamName(b.team)));
  return (
    <main>
      <PageHead title="Teams" meta={`${plural(teams.length, "team")} in the published races. Renamed teams have their own page, linked through their lineage. The score shown is the median race.`} />
      {teams.length ? (
        <Sheets cols={2}>
          <Sheet wide title="A to Z">
            <Sides>
              <Side label="Teams">
                {teams.map((t) => (
                  <Track key={t.team} href={`/teams/${t.team}`} team={t.team} title={teamName(t.team)} sub={plural(t.entries.length, "race")} score={summary(t.entries).median} />
                ))}
              </Side>
            </Sides>
          </Sheet>
        </Sheets>
      ) : <Awaits>No teams published yet.</Awaits>}
    </main>
  );
}
