import { pipeline } from "../../lib/pipeline";
import { Monitor, type Snapshot } from "./monitor";

export const dynamic = "force-dynamic";

export default async function RunMonitor() {
  const initial = await pipeline<Snapshot>("/queue");
  return (
    <main>
      <h1>Run monitor</h1>
      <Monitor initial={initial} />
    </main>
  );
}
