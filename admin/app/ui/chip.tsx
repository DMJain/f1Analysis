import { STATE_LABEL } from "./runs";
import css from "./chip.module.css";

type Tone = "none" | "queued" | "running" | "paused" | "failed" | "review" | "published" | "muted" | "flag" | "audit";

const TONE: Record<string, Tone> = {
  none: "none", queued: "queued", running: "running", paused_offline: "paused", paused_limit: "paused", failed: "failed", cancelled: "muted",
  needs_review: "review", published: "published", superseded: "muted", pass: "published", warn: "paused", fail: "failed",
};

// A run or check state as a small chip; `tone` overrides for review flags (overridden, eye test, low confidence, audit open).
export function Chip({ status, tone, children }: { status?: string; tone?: Tone; children?: React.ReactNode }) {
  const t = tone ?? TONE[status ?? "none"] ?? "muted";
  return <span className={`${css.chip} ${css[t]}`}>{children ?? STATE_LABEL[status ?? "none"] ?? status}</span>;
}

// A score on its calm band plate, the number always printed.
export function Plate({ score, status, big }: { score: number | null; status?: string; big?: boolean }) {
  const band = score === null ? "nr" : score >= 9 ? "top" : score >= 7 ? "good" : score >= 5 ? "par" : "poor";
  const text = score === null ? (status === "N/A" ? "N/A" : "NR") : score.toFixed(1);
  return <span className={`${css.plate} ${css[band]} ${big ? css.big : ""}`}>{text}</span>;
}
