import "@f1/ui/tokens.css";
import { PIPELINE_URL, pipeline } from "../lib/pipeline";
import { AppBar } from "./ui/app-bar";
import { LiveQueue } from "./ui/live";
import type { Snapshot } from "./ui/runs";
import { Problem } from "./ui/problem";
import css from "./layout.module.css";

export const metadata = { title: "F1 Analysis admin" };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // One read of the queue on load: it seeds the live status, and failing it means the pipeline isn't running.
  const snap = await pipeline<Snapshot>("/queue").catch(() => null);
  return (
    <html lang="en">
      <body className={css.body}>
        <LiveQueue initial={snap ?? { paused: false, queue: [], stopped: [] }}>
          <AppBar />
          {snap ? children : (
            <Problem title="The pipeline isn't answering">
              <p>The admin reads everything from the pipeline API at <code>{PIPELINE_URL}</code>, and nothing is listening there.</p>
              <p>Start it with <code>pnpm dev</code> from the repo root (it runs the pipeline and this admin together), then reload this page.</p>
            </Problem>
          )}
        </LiveQueue>
      </body>
    </html>
  );
}
