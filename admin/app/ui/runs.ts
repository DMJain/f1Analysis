// Shared run vocabulary for the admin: state labels and the 14-step workflow (spec: Workflow) the deck draws.

export type Step = { step: string; subject: string; status: string; attempts: number; error: string | null };
export type RunSummary = {
  id: number; season: number; round: number; version: number; status: string; error: string | null; cancel_requested: boolean; steps: Step[];
};
export type Snapshot = { paused: boolean; queue: RunSummary[]; stopped: RunSummary[] };

export const STATE_LABEL: Record<string, string> = {
  none: "not run", queued: "queued", running: "running", paused_offline: "paused · offline", paused_limit: "paused · usage limit",
  failed: "failed", cancelled: "cancelled", needs_review: "needs review", published: "published", superseded: "superseded",
};

export const STAGES = ["fetch", "compute", "research", "events", "incidents", "stewarding", "Benchmark", "driver and team judges",
  "race judge", "scoring", "writer", "auditor", "fix pass", "needs review"];

// Step (or agent) name to its workflow stage; researcher calls belong to whichever judge asked, so they only mark stage 3.
const STAGE_OF: Record<string, number> = {
  fetch: 0, compute: 1, researcher: 2, findings: 2, context: 3, events: 3, event_log: 3, pass_classifier: 4, incident_judge: 4, incidents: 4,
  steward_reviewer: 5, stewarding: 5, benchmark: 6, benchmark_output: 6, missed_opportunities: 6, driver_judge: 7, team_judge: 7,
  race_judge: 8, scoring: 9, writer: 10, auditor: 11,
};
const FINISHED = ["needs_review", "published", "superseded"];

// shortcut: the fix pass re-runs agents under their own names, so it can't be told apart; the bar shows auditor until the run finishes.
export function stage(run: { status: string; steps: Step[] }): number {
  if (FINISHED.includes(run.status)) return STAGES.length;
  return Math.max(0, ...run.steps.map((s) => STAGE_OF[s.step] ?? 0));
}

export function progress(run: { steps: Step[] }) {
  const done = run.steps.filter((s) => s.status === "succeeded").length;
  const retries = run.steps.reduce((n, s) => n + Math.max(0, s.attempts - 1), 0);
  const research = run.steps.filter((s) => s.step === "researcher" && s.subject !== "initial").length;
  return { done, total: run.steps.length, retries, research };
}
