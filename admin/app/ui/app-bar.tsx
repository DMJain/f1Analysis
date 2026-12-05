"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icons } from "@f1/ui";
import { queueControl, runControl } from "../runs/actions";
import { useLive } from "./live";
import { stage, stageLabel } from "./runs";
import css from "./app-bar.module.css";

// A round review belongs to the Inbox it was opened from.
const REVIEW = /^\/runs\/(\d+|compare)/;

export function AppBar() {
  const path = usePathname();
  const tab = (href: string, label: string, on: boolean) => (
    <Link href={href} className={css.tab} aria-current={on ? "page" : undefined}>{label}</Link>
  );
  return (
    <header className={css.bar}>
      <Link href="/inbox" className={css.logo}>F1 Analysis · admin</Link>
      <nav className={css.nav} aria-label="Admin">
        {tab("/inbox", "Inbox", path.startsWith("/inbox") || REVIEW.test(path))}
        {tab("/calendar", "Calendar", path.startsWith("/calendar"))}
        {tab("/runs", "Runs", path === "/runs")}
        {tab("/settings", "Settings", path.startsWith("/settings"))}
      </nav>
      <QueueStatus />
    </header>
  );
}

function QueueStatus() {
  const { snap, live } = useLive();
  const running = snap.queue.find((r) => r.status === "running");
  const waiting = snap.queue.filter((r) => r.status === "queued").length;
  const failed = snap.stopped.filter((r) => r.status === "failed").length;
  const limit = snap.stopped.some((r) => r.status === "paused_limit");
  const offline = snap.stopped.find((r) => r.status === "paused_offline");
  const paused = snap.paused || offline;
  let text: string;
  if (paused) text = `Queue paused${limit ? ": usage limit" : offline ? ": offline" : ""}`;
  else if (running) {
    const n = running.stages.length, s = Math.min(stage(running), n - 1);
    text = `Running ${running.season} R${running.round} · stage ${s + 1} of ${n}, ${stageLabel(running.stages[s].name)}`;
  } else text = "Queue idle";
  if (waiting) text += ` · ${waiting} waiting`;
  return (
    <div className={css.status} role="status">
      <span className={`${css.dot} ${paused ? css.paused : running ? css.running : ""}`} aria-hidden />
      <Link href="/runs" className={css.text}>{live ? text : "Reconnecting to the pipeline…"}</Link>
      {failed > 0 && <Link href="/inbox?show=stopped" className={css.failed}>{failed} failed</Link>}
      {paused && (
        <button type="button" className={css.resume}
          onClick={() => (snap.paused ? queueControl("resume") : runControl(offline!.id, "resume"))}>
          <Icons.Play size={14} /> Resume
        </button>
      )}
    </div>
  );
}
