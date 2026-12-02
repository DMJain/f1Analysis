import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Compare from "../app/runs/compare/page";
import { Monitor } from "../app/runs/monitor";
import Settings from "../app/settings/page";
import type { RunSummary, Snapshot } from "../app/ui/runs";
import { LiveQueue } from "../app/ui/live";
import compare from "./fixtures/compare.json";
import run1 from "./fixtures/run1.json";
import settings from "./fixtures/settings.json";
import { page, serve } from "./setup";

// A calibration report as GET /runs/{id}/calibration answers for a calibration round (recorded runs aren't one).
const report = (run_id: number, count: number) => ({
  season: 2018, round: 2, run_id, models: ["opus", "gpt", "gemini", "grok", "deepseek", "kimi"], misses: [], mean_offset: 0.4,
  within: { count, of: 6, share: count / 6 },
  rows: [{ kind: "driver", subject: "verstappen", name: "Verstappen", run: 8.5, median: 8, low: 7, high: 9, models: 6, nr: 0, verdict: [8, 9], offset: 0.5, within: true, within_verdict: true }],
});

describe("compare", () => {
  it("shows two runs of a round side by side with their Chair models, the score differences and each run's calibration report", async () => {
    serve(compare, { "/runs/1/calibration": report(1, 5), "/runs/2/calibration": report(2, 3) });
    await page(Compare({ searchParams: Promise.resolve({ a: "1", b: "2" }) }));
    expect(screen.getByText(/Chair opus/)).toBeTruthy();
    expect(screen.getByText(/Chair sonnet/)).toBeTruthy();
    const table = screen.getByRole("table", { name: "Scores, run 1 against run 2" });
    expect(within(table).getByRole("columnheader", { name: "Difference" })).toBeTruthy();
    const row = within(table).getByRole("row", { name: /driver Verstappen Verstappen · weekend/ });
    expect(within(row).getByRole("cell", { name: "−0.5" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Calibration, run 1" }).textContent).toMatch(/5 of 6/);
    expect(screen.getByRole("region", { name: "Calibration, run 2" }).textContent).toMatch(/3 of 6/);
  });

  it("says when the round has no calibration files", async () => {
    serve(compare);
    await page(Compare({ searchParams: Promise.resolve({ a: "1", b: "2" }) }));
    expect(screen.getByRole("region", { name: "Calibration, run 1" }).textContent).toMatch(/Not a calibration round/);
  });
});

describe("settings", () => {
  it("lists every role from the config with its model, command and health status", async () => {
    const roles = structuredClone(settings["/settings/roles"]) as { roles: { name: string; health: unknown }[] };
    roles.roles.find((r) => r.name === "chair")!.health = { ok: false, at: "2026-11-29T12:00:00+00:00", error: "NotLoggedIn: log in to claude" };
    roles.roles.find((r) => r.name === "writer")!.health = { ok: true, at: "2026-11-29T12:00:00+00:00", error: null };
    serve(settings, { "/settings/roles": roles, "/settings/health": { checks: [{ name: "FastF1 cache", status: "pass", hint: "" }] } });
    await page(Settings({ searchParams: Promise.resolve({}) }));
    const list = screen.getByRole("list", { name: "AI roles" });
    const role = (name: string) => within(list).getAllByRole("listitem").find((li) => li.querySelector("[data-role]")?.textContent === name)!;
    expect(role("chair").textContent).toMatch(/sonnet/); // recorded after Compare's run moved the Chair to sonnet
    expect(role("chair").querySelector("code")?.textContent).toMatch(/^claude -p --model sonnet/);
    expect(role("chair").textContent).toMatch(/failed .*NotLoggedIn: log in to claude/);
    expect(role("writer").textContent).toMatch(/works · checked 2026-11-29 12:00/);
    expect(role("council_member").textContent).toMatch(/not checked yet/);
  });
});

const live = (snap: Snapshot) => render(<LiveQueue initial={snap}><Monitor /></LiveQueue>);
const summary = (status: string, stages: RunSummary["stages"]): RunSummary => ({ ...(run1["/runs/1"] as unknown as RunSummary), status, error: null, stages });

describe("run monitor", () => {
  class FakeEvents { close() {} }
  Object.assign(globalThis, { EventSource: FakeEvents });
  const stages = (run1["/runs/1"] as unknown as RunSummary).stages;

  it("shows each stage's time against its budget and offers a retry on the stage that failed", async () => {
    const failed = stages.map((s, i) => (i < 4 ? s : i === 4 ? { ...s, status: "failed", error: "only 2 of 5 council members succeeded" } : { ...s, status: "pending", elapsed_ms: null, started_at: null }));
    live({ paused: false, queue: [], stopped: [summary("failed", failed)] });
    const table = screen.getByRole("table", { name: "Time per stage against its budget" });
    expect(within(table).getByRole("row", { name: /^data sheet/ }).textContent).toMatch(/0:0\d \/ 1:00/);
    const council = within(table).getByRole("row", { name: /^council/ });
    expect(within(council).getByRole("button", { name: "Retry the council stage" })).toBeTruthy();
    expect(within(table).queryAllByRole("button")).toHaveLength(1);
  });

  it("says when a run waits for its season's dossier", async () => {
    const waiting = stages.map((s, i) => (i === 0 ? { ...s, status: "running", elapsed_ms: null, started_at: new Date().toISOString() } : { ...s, status: "pending", elapsed_ms: null, started_at: null }));
    live({ paused: false, queue: [summary("running", waiting)], stopped: [] });
    expect(screen.getByText(/Waiting for the 2018 season dossier/).closest("[role=status]")).toBeTruthy();
  });
});
