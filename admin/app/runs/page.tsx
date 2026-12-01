import { pipeline } from "../../lib/pipeline";
import { places } from "../ui/places";
import type { Snapshot } from "../ui/runs";
import { Monitor } from "./monitor";
import css from "./page.module.css";

export const dynamic = "force-dynamic";

export default async function RunMonitor() {
  const snap = await pipeline<Snapshot>("/queue");
  const names = await places([...snap.queue, ...snap.stopped].map((r) => r.season));
  return (
    <main className={css.page}>
      <h1 className={css.title}>Runs</h1>
      <Monitor log places={names} />
    </main>
  );
}
