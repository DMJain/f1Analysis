"use client";

import { useEffect, useState } from "react";
import { queueControl, runControl } from "./actions";

type Step = { step: string; subject: string; status: string; attempts: number; error: string | null };
type Run = { id: number; season: number; round: number; version: number; status: string; error: string | null; cancel_requested: boolean; steps: Step[] };
export type Snapshot = { paused: boolean; queue: Run[]; stopped: Run[] };

export function Monitor({ initial }: { initial: Snapshot }) {
  const [snap, setSnap] = useState(initial);
  const [live, setLive] = useState(false);
  useEffect(() => {
    // EventSource reconnects by itself after a drop; each connection starts with the full current state.
    const source = new EventSource("/api/events");
    source.onopen = () => setLive(true);
    source.onerror = () => setLive(false);
    source.onmessage = (e) => setSnap(JSON.parse(e.data));
    return () => source.close();
  }, []);

  return (
    <>
      <p>
        {live ? "Live" : "Reconnecting…"} · Queue {snap.paused ? "paused" : "running"}{" "}
        <button onClick={() => queueControl(snap.paused ? "resume" : "pause")}>{snap.paused ? "Resume queue" : "Pause queue"}</button>
      </p>
      <h2>Queue</h2>
      {snap.queue.length ? snap.queue.map((r) => <RunRow key={r.id} run={r} />) : <p>Empty.</p>}
      <h2>Stopped</h2>
      {snap.stopped.length ? snap.stopped.map((r) => <RunRow key={r.id} run={r} />) : <p>None.</p>}
    </>
  );
}

function RunRow({ run }: { run: Run }) {
  const resumeLabel = run.status === "failed" ? "Retry failed step" : "Resume";
  return (
    <section>
      <h3>
        {run.season} round {run.round} · v{run.version} · {run.status}
        {run.cancel_requested && " (cancelling after current call)"} <a href={`/runs/${run.id}`}>Review</a>{" "}
        {["queued", "running"].includes(run.status) ? (
          <button onClick={() => runControl(run.id, "cancel")}>Cancel</button>
        ) : (
          <button onClick={() => runControl(run.id, "resume")}>{resumeLabel}</button>
        )}
      </h3>
      {run.error && <p role="alert">{run.error}</p>}
      <ul>
        {run.steps.map((s) => (
          <li key={`${s.step}/${s.subject}`}>
            {s.step} · {s.subject}: {s.status}
            {s.attempts > 1 && ` (attempt ${s.attempts})`}
            {s.error && ` — ${s.error}`}
          </li>
        ))}
      </ul>
    </section>
  );
}
