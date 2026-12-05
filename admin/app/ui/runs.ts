// Shared run vocabulary for the admin: state labels and the run's stages (spec: Stages and time budget) the deck draws.

export type Step = {
  step: string; subject: string; status: string; attempts: number; error: string | null;
  started_at: string | null; elapsed_ms: number | null; stage: string | null;
};
// A stage of the run, in order; "pending" until it starts. budget_s comes from the numbers file once the stage has started.
export type StageRow = {
  name: string; status: string; attempts: number | null; error: string | null;
  started_at: string | null; elapsed_ms: number | null; budget_s: number | null;
  cost_usd?: number | null; // this version's own AI calls in the stage
};
export type RunSummary = {
  id: number; season: number; round: number; version: number; status: string; error: string | null; cancel_requested: boolean;
  steps: Step[]; stages: StageRow[];
};
// One version of a round, as GET /runs lists it (newest version first within a round).
export type RunRow = { id: number; season: number; round: number; version: number; status: string; reason: string; error: string | null; created_at: string; audit_open: number };

// The version that stands for a round: the newest one not cancelled, so a cancel never hides results.
export const current = (versions: RunRow[]) => versions.find((v) => v.status !== "cancelled") ?? versions[0];

export type Snapshot = { paused: boolean; queue: RunSummary[]; stopped: RunSummary[] };

export const STATE_LABEL: Record<string, string> = {
  none: "not run", queued: "queued", running: "running", paused_offline: "paused · offline", paused_limit: "paused · usage limit",
  failed: "failed", cancelled: "cancelled", needs_review: "needs review", published: "published", superseded: "superseded",
};

export const stageLabel = (name: string) => name.replace(/_/g, " ");

const FINISHED = ["needs_review", "published", "superseded"];

// The stage the run is at: the first one not finished (stages.length once the run is done).
export function stage(run: { status: string; stages: StageRow[] }): number {
  if (FINISHED.includes(run.status)) return run.stages.length;
  const i = run.stages.findIndex((s) => s.status !== "succeeded");
  return i < 0 ? run.stages.length : i;
}

// Seconds a stage has taken: live from its start while it runs, else as recorded.
export function elapsed(s: StageRow, now: number): number | null {
  if (s.status === "running" && s.started_at) return Math.max(0, (now - Date.parse(s.started_at)) / 1000);
  return s.elapsed_ms === null ? null : s.elapsed_ms / 1000;
}

export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export function progress(run: { steps: Step[] }) {
  const done = run.steps.filter((s) => s.status === "succeeded").length;
  const retries = run.steps.reduce((n, s) => n + Math.max(0, s.attempts - 1), 0);
  return { done, total: run.steps.length, retries };
}
