"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Icons, countryTheme, themeVars } from "@f1/ui";
import { Chip } from "../ui/chip";
import { useLive } from "../ui/live";
import { clock, elapsed, progress, stage, stageLabel, type RunSummary } from "../ui/runs";
import { queueControl, runControl } from "./actions";
import css from "./monitor.module.css";

export type { Snapshot } from "../ui/runs";
type Places = Record<string, { name: string; country: string | null }>;

// The deck (the round being worked on, its stages with elapsed time against budget, and controls), the queue beside it, and on
// the Runs page every run's step log.
export function Monitor({ log = false, places = {} }: { log?: boolean; places?: Places }) {
  const { snap } = useLive();
  const deck = snap.queue.find((r) => r.status === "running") ?? snap.queue[0] ?? snap.stopped.findLast((r) => r.status !== "cancelled");
  const next = snap.queue.filter((r) => r !== deck);
  const stopped = snap.stopped.filter((r) => r !== deck);
  const paused = snap.stopped.filter((r) => r.status.startsWith("paused_"));
  const title = (r: RunSummary) => {
    const name = places[`${r.season}-${r.round}`]?.name.replace(/ Grand Prix$/, "");
    return name ? `${name} ${r.season}` : `${r.season} round ${r.round}`;
  };

  return (
    <>
      <div className={css.deck}>
        <section className={css.panel} aria-labelledby="deck-title">
          {(snap.paused || paused.length > 0) && <PausedBanner paused={snap.paused} runs={paused} />}
          {deck ? (
            <DeckRun run={deck} title={title(deck)} country={places[`${deck.season}-${deck.round}`]?.country ?? null} queuePaused={snap.paused} />
          ) : (
            <div className={css.empty}>
              <h2 id="deck-title" className={css.h}>Nothing on the deck</h2>
              <p>Tick rounds on the <Link href="/calendar">Calendar</Link> and run them; the round being worked on shows here with its steps.</p>
            </div>
          )}
        </section>
        <section className={css.panel} aria-labelledby="queue-title">
          <h2 id="queue-title" className={css.h}>Up next{next.length > 0 && ` · ${next.length}`}</h2>
          {next.length === 0 ? <p className={css.muted}>The queue is empty.</p> : <RunList runs={next} title={title} />}
          {stopped.length > 0 && (
            <>
              <h2 className={css.h}>Stopped · {stopped.length}</h2>
              <RunList runs={stopped} title={title} />
            </>
          )}
        </section>
      </div>
      {log && <RunLog runs={[...snap.queue, ...snap.stopped]} title={title} />}
    </>
  );
}

function RunList({ runs, title }: { runs: RunSummary[]; title: (r: RunSummary) => string }) {
  return (
    <ul className={css.queue}>
      {runs.map((r) => (
        <li key={r.id}>
          <Chip status={r.status} />
          <span className={css.qname}>
            <Link href={`/runs/${r.id}`}>{title(r)}</Link> <span className={css.muted}>v{r.version}</span>
            {r.error && <span className={css.qerror}>{r.error}</span>}
          </span>
          <RunButton run={r} />
        </li>
      ))}
    </ul>
  );
}

function PausedBanner({ paused, runs }: { paused: boolean; runs: RunSummary[] }) {
  const limit = runs.find((r) => r.status === "paused_limit");
  const offline = runs.find((r) => r.status === "paused_offline");
  const [head, text] = limit
    ? ["Paused · usage limit", limit.error ?? "The AI provider's usage limit was reached. Resume when it resets; the run carries on from its last saved step."]
    : offline
      ? ["Paused · offline", offline.error ?? "The network dropped. Resume when you're back online; nothing already fetched is fetched again."]
      : ["Queue paused", "No new step starts until you resume. Every finished step is kept."];
  return (
    <div className={css.banner} role="status">
      <Icons.Pause size={16} />
      <p><strong>{head}.</strong> {text}</p>
      <button type="button" onClick={() => (paused ? queueControl("resume") : runControl((offline ?? limit)!.id, "resume"))}>
        <Icons.Play size={14} /> Resume
      </button>
    </div>
  );
}

// Ticks once a second while a stage runs, so its elapsed time moves between monitor updates.
function useNow(running: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);
  return now;
}

function DeckRun({ run, title, country, queuePaused }: { run: RunSummary; title: string; country: string | null; queuePaused: boolean }) {
  const stages = run.stages;
  const at = stage(run);
  const p = progress(run);
  const now = useNow(run.status === "running");
  const current = Math.min(at, stages.length - 1);
  const segment = (i: number) => (i < at ? css.done : i === at ? (run.status === "failed" ? css.fail : run.status === "running" ? css.cur : css.hold) : "");
  return (
    <div className={css.now}>
      <span className={css.num} style={themeVars(countryTheme(country))}>R{run.round}</span>
      <div className={css.nowBody}>
        <div className={css.nowHead}>
          <h2 id="deck-title" className={css.h}>{title}</h2>
          <Chip status={run.status} />
          <span className={css.muted}>v{run.version}</span>
        </div>
        <ol className={css.steps} aria-label={`Stage ${current + 1} of ${stages.length}`}>
          {stages.map((s, i) => (
            <li key={s.name} className={segment(i)} title={`${i + 1}. ${stageLabel(s.name)}`}><span className="visually-hidden">{stageLabel(s.name)}</span></li>
          ))}
        </ol>
        <p className={css.meta}>
          {at >= stages.length ? `All ${stages.length} stages done` : `Stage ${current + 1} of ${stages.length} · ${stageLabel(stages[current].name)}`}
          {" "}· {p.done}/{p.total} steps done · {p.retries} {p.retries === 1 ? "retry" : "retries"}
          {run.cancel_requested && " · cancelling"}
        </p>
        <table className={css.stages}>
          <caption className="visually-hidden">Time per stage against its budget</caption>
          <thead><tr><th>Stage</th><th>Status</th><th>Elapsed / budget</th><th><span className="visually-hidden">Retry</span></th></tr></thead>
          <tbody>
            {stages.map((s) => {
              const took = elapsed(s, now);
              const over = took !== null && s.budget_s !== null && took > s.budget_s;
              return (
                <tr key={s.name} className={over || s.status === "failed" ? css.failedRow : undefined}>
                  <td>{stageLabel(s.name)}</td>
                  <td>{s.status}{(s.attempts ?? 0) > 1 && ` · attempt ${s.attempts}`}</td>
                  <td>{took === null ? "–" : clock(took)} / {s.budget_s === null ? "–" : clock(s.budget_s)}</td>
                  <td>
                    {/* resuming a failed run reruns only its failed stage: every saved stage output whose inputs match is reused */}
                    {s.status === "failed" && run.status === "failed" && (
                      <button type="button" onClick={() => runControl(run.id, "resume")} aria-label={`Retry the ${stageLabel(s.name)} stage`}>
                        <Icons.Retry size={14} /> Retry
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {stages[0]?.name === "season_dossier" && stages[0].status === "running" && (
          <p className={css.meta} role="status">
            Waiting for the {run.season} season dossier: it&apos;s built once a season and its time doesn&apos;t count toward this round&apos;s budget.
          </p>
        )}
        {run.error && <p className={css.error} role="alert">{run.error}</p>}
        <div className={css.controls}>
          <button type="button" onClick={() => queueControl(queuePaused ? "resume" : "pause")}>
            {queuePaused ? <><Icons.Play size={14} /> Resume queue</> : <><Icons.Pause size={14} /> Pause queue</>}
          </button>
          <RunButton run={run} retryLabel="Retry step" />
          <Link href={`/runs#run-${run.id}`} className={css.linkButton}>Open log</Link>
          <Link href={`/runs/${run.id}`} className={css.linkButton}>Review</Link>
        </div>
      </div>
    </div>
  );
}

export function RunButton({ run, retryLabel = "Retry" }: { run: Pick<RunSummary, "id" | "status">; retryLabel?: string }) {
  if (["queued", "running"].includes(run.status)) {
    return <button type="button" onClick={() => runControl(run.id, "cancel")}><Icons.Close size={14} /> Cancel</button>;
  }
  if (!["failed", "cancelled", "paused_offline", "paused_limit"].includes(run.status)) return null;
  return (
    <button type="button" onClick={() => runControl(run.id, "resume")}>
      <Icons.Retry size={14} /> {run.status === "failed" ? retryLabel : "Resume"}
    </button>
  );
}

function RunLog({ runs, title }: { runs: RunSummary[]; title: (r: RunSummary) => string }) {
  return (
    <section className={css.log} aria-labelledby="log-title">
      <h2 id="log-title" className={css.h}>Step log</h2>
      {runs.length === 0 ? <p className={css.muted}>No queued or stopped runs.</p> : runs.map((r, i) => (
        <details key={r.id} id={`run-${r.id}`} className={css.logRun} open={i === 0}>
          <summary>
            <Chip status={r.status} /> {title(r)} · v{r.version} · {r.steps.length} steps
          </summary>
          {r.error && <p className={css.error} role="alert">{r.error}</p>}
          <table>
            <thead><tr><th>Stage</th><th>Step</th><th>Subject</th><th>Status</th><th>Attempts</th><th>Took</th><th>Error</th></tr></thead>
            <tbody>
              {r.steps.map((s, j) => (
                <tr key={j} className={s.status === "failed" ? css.failedRow : undefined}>
                  <td>{s.stage ? stageLabel(s.stage) : ""}</td><td>{s.step}</td><td>{s.subject}</td><td>{s.status}</td><td>{s.attempts}</td>
                  <td>{s.elapsed_ms === null ? "" : `${(s.elapsed_ms / 1000).toFixed(1)} s`}</td><td>{s.error ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
    </section>
  );
}
