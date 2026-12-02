import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import RoundReview from "../app/runs/[id]/page";
import old from "./fixtures/old-run.json";
import run1 from "./fixtures/run1.json";
import { page, serve } from "./setup";

const open = (search: Record<string, string> = {}, id = "1") =>
  page(RoundReview({ params: Promise.resolve({ id }), searchParams: Promise.resolve(search) }));

describe("round review of a council-review run", () => {
  it("opens with the headline, editable, and the race's integrity flag", async () => {
    serve(run1);
    await open();
    const proof = screen.getByRole("region", { name: "Malaysian Grand Prix" });
    expect(within(proof).getByRole("heading", { level: 3, name: "Verstappen in a class of his own" })).toBeTruthy();
    expect(within(proof).getByRole("textbox", { name: "Headline" })).toHaveProperty("value", "Verstappen in a class of his own");
    expect(within(proof).getByText(/A late safety car decided the win/).closest("[role=note]")).toBeTruthy();
  });

  it("marks a council split of 1.5 or more on the score itself, in words as well as colour", async () => {
    serve(run1);
    await open();
    expect(screen.getByRole("link", { name: "Sargeant Sargeant weekend, council split" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Verstappen Verstappen weekend" })).toBeTruthy();
  });

  it("opens a split score with each member's score by lens, the median, the spread and the outlier re-check", async () => {
    serve(run1);
    await open({ tab: "drivers", sel: "driver:sargeant:weekend" });
    const council = screen.getByRole("table", { name: "Council" });
    const row = (name: string) => within(council).getByRole("row", { name: new RegExp(`^${name}`) });
    expect(within(row("Analyst")).getByText(/the data/)).toBeTruthy();
    expect(within(row("Analyst")).getByRole("cell", { name: "3.0" })).toBeTruthy();
    expect(within(row("Analyst")).getByText(/re-checked: kept 3.0/)).toBeTruthy();
    expect(within(row("Bias auditor")).getByRole("cell", { name: "5.5" })).toBeTruthy();
    expect(within(row("Median")).getByRole("cell", { name: "5.0" })).toBeTruthy();
    expect(within(row("Spread")).getByText("split")).toBeTruthy();
    expect(within(row("Spread")).getByRole("cell", { name: /2\.5/ })).toBeTruthy();
  });

  it("names the members from the member key when the pipeline served no lenses (a run from before it did)", async () => {
    const { members: _, ...research } = run1["/runs/1/research"];
    serve({ ...run1, "/runs/1/research": research });
    await open({ tab: "drivers", sel: "driver:sargeant:weekend" });
    const council = screen.getByRole("table", { name: "Council" });
    expect(within(council).getByRole("row", { name: /^Bias auditor/ })).toBeTruthy();
    expect(within(council).queryByText(/the data/)).toBeNull();
  });

  it("shows the Chair's clamp, the breakdown and the evidence pack with fact IDs, ledger entries, claims, quotes and gaps resolved", async () => {
    serve(run1);
    await open({ tab: "drivers", sel: "driver:verstappen:weekend" });
    const detail = screen.getByRole("complementary");
    expect(within(detail).getByText(/clamped from 9.5 to 8.5/).closest("[role=note]")).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "Council" })).getByRole("row", { name: /^Chair/ }).textContent).toMatch(/9\.5/);
    const parts = within(detail).getByRole("region", { name: "Breakdown" });
    for (const [term, value] of [["Car potential", "A top-four car on pace (D001)"], ["On-course result", "as classified"], ["Luck removed", "none"],
      ["Mistakes", "Ran wide at turn 1 on lap 3 · fault 100%"], ["Occasion", "none"]]) {
      expect(within(parts).getByText(term).nextElementSibling?.textContent).toBe(value);
    }
    const pack = within(detail).getByRole("region", { name: "Evidence pack" });
    const item = (q: RegExp) => within(pack).getByText(q).closest("details")!;
    const entry = (within_: HTMLElement, id: string) => within(within_).getByText(id).closest("li")!.textContent;
    expect(entry(item(/^Car potential on one lap/), "D001")).toMatch(/classification · qualifying · position 1/);
    expect(entry(item(/^Luck gained and luck lost/), "L001")).toMatch(/perez \+1 .*safety car.*lap 10/);
    const stops = item(/^Each stop/);
    expect(entry(stops, "W001")).toMatch(/managed his tyres.*tier 2/);
    expect(within(stops).getAllByRole("link", { name: /autosport\.com/ }).length).toBeGreaterThan(0);
    expect(within(stops).getByText(/Page https:\/\/www\.autosport\.com/).closest("blockquote")).toBeTruthy();
    expect(within(item(/^Gap to teammate/)).getByText(/Gap: nothing in the folder/)).toBeTruthy();
  });

  it("score detail works by keyboard and reads well to a screen reader", async () => {
    serve(run1);
    await open({ tab: "drivers", sel: "driver:verstappen:weekend" });
    const user = userEvent.setup();
    const detail = screen.getByRole("complementary", { name: "Verstappen Verstappen" });
    const council = within(detail).getByRole("table", { name: "Council" });
    expect(within(council).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Member", "Lens", "Score"]);
    expect(within(council).getAllByRole("rowheader").map((c) => c.textContent)).toEqual(
      ["Analyst", "Racer", "Engineer", "Fan", "Bias auditor", "Median", "Spread", "Chair", "Final"]);
    for (const name of ["Why", "Council", "Breakdown", "Evidence", "Evidence pack"]) expect(within(detail).getByRole("region", { name })).toBeTruthy();
    // every evidence question is a native <details> disclosure: its summary is in the tab order and browsers open it with
    // Enter or Space (jsdom doesn't emulate that key activation, so the toggle is checked with its click)
    const summary = within(detail).getByText(/^Car potential on one lap/);
    const disclosure = summary.closest("details")!;
    expect(summary.tagName).toBe("SUMMARY");
    expect(summary.parentElement).toBe(disclosure);
    expect(disclosure.open).toBe(false);
    summary.focus();
    expect(document.activeElement).toBe(summary);
    await user.click(summary);
    expect(disclosure.open).toBe(true);
    // the close control and every score in the table are named links in the tab order
    expect(within(detail).getByRole("link", { name: "Close the inspector" })).toBeTruthy();
    const scores = screen.getAllByRole("link", { name: /weekend/ });
    expect(scores.every((l) => l.getAttribute("href") && l.tabIndex >= 0)).toBe(true);
    expect(screen.getByRole("link", { name: "Verstappen Verstappen weekend" }).getAttribute("aria-current")).toBe("true");
  });

  it("has tabs for the new pipeline's outputs and none of the removed pipeline's", async () => {
    serve(run1);
    await open();
    const tabs = within(screen.getByRole("navigation", { name: "Round tabs" })).getAllByRole("link").map((l) => l.textContent);
    expect(tabs).toEqual(["Drivers", "Teams", "Race", "Stewarding", "Benchmark", "Ledgers", "Dossiers", "Writing", "Checks", "Data", "Sources "]);
  });

  it("ledgers tab: incidents, luck, call owners and stewarding rulings", async () => {
    serve(run1);
    await open({ tab: "ledgers" });
    const luck = screen.getByRole("table", { name: "Luck ledger" });
    expect(within(luck).getByRole("row", { name: /L001/ }).textContent).toMatch(/perez.*\+1.*safety car.*10.*gained a place/);
    for (const name of ["Incident ledger", "Call owners", "Stewarding rulings"]) expect(screen.getByRole("region", { name }).textContent).toMatch(/None/);
  });

  it("dossiers tab: the season and weekend dossiers, each claim with tier and sources", async () => {
    serve(run1);
    await open({ tab: "dossiers" });
    const season = screen.getByRole("table", { name: "Season dossier" });
    expect(within(season).getByRole("row", { name: /S001/ }).textContent).toMatch(/team to beat.*2/);
    const weekend = screen.getByRole("table", { name: "Weekend dossier" });
    const w = within(weekend).getByRole("row", { name: /W001/ });
    expect(within(w).getByRole("link", { name: /autosport\.com/ }).getAttribute("href")).toBe("https://www.autosport.com/f1/news/race-report");
  });

  it("stewarding and Benchmark tabs show the Chair's verdicts", async () => {
    serve(run1);
    await open({ tab: "benchmark" });
    const bench = screen.getByRole("table", { name: "Benchmark" });
    expect(within(bench).getAllByRole("row")).toHaveLength(6);
    expect(within(bench).getAllByRole("row")[1].textContent).toMatch(/1.*verstappen.*Stayed out on lap 1.*Stay out: the gap held.*none/);
    expect(screen.getByRole("region", { name: "What a casual viewer missed" }).textContent).toMatch(/only the timing shows \(D001\)/);
    cleanup();
    await open({ tab: "stewarding" });
    expect(screen.getByText("No stewarding decisions changed a result.")).toBeTruthy();
  });

  it("writing and checks tabs: story, script, article, evidence file, number check and wording flags", async () => {
    serve(run1);
    await open({ tab: "writing" });
    for (const name of ["Race story", "Video script", "Article", "Evidence file"]) expect(screen.getByRole("region", { name })).toBeTruthy();
    const file = screen.getByRole("table", { name: "Evidence file" });
    expect(within(file).getAllByRole("row")[1].textContent).toMatch(/Verstappen did what the car allowed.*chair.*D001/);
    cleanup();
    await open({ tab: "checks" });
    expect(screen.getByRole("region", { name: "Number check" }).textContent).toMatch(/6 figures checked · 0 flagged/);
    expect(screen.getByRole("region", { name: "Wording flags" }).textContent).toMatch(/None/);
  });
});

describe("round review: this version", () => {
  it("lists the AI roles the run used and re-runs one stage", async () => {
    serve(run1);
    await open();
    const roles = screen.getByRole("table", { name: "AI roles in this run" });
    expect(within(roles).getByRole("row", { name: /^chair/ }).textContent).toMatch(/claude.*opus.*low/);
    const commands = screen.getByText("Command lines").closest("details")!;
    expect(within(commands).getByText("chair").nextElementSibling?.textContent).toMatch(/^claude -p --model opus/);
    const stage = screen.getByRole("combobox", { name: "Re-run one stage" });
    expect(within(stage).getAllByRole("option").map((o) => o.textContent)).toEqual(
      ["season dossier", "data sheet", "weekend research", "evidence", "council", "outlier recheck", "chair", "writer", "checks", "save"]);
  });
});

describe("round review of an older run (removed pipeline)", () => {
  it("still opens, with the tabs it has and no headline", async () => {
    serve(old);
    await open({}, "7");
    const tabs = within(screen.getByRole("navigation", { name: "Round tabs" })).getAllByRole("link").map((l) => l.textContent);
    expect(tabs).toEqual(["Drivers", "Teams", "Race", "Stewarding", "Events", "Benchmark", "Audit1", "Data", "Sources "]);
    expect(screen.queryByRole("textbox", { name: "Headline" })).toBeNull();
    expect(screen.getByRole("link", { name: "Sebastian Vettel race" })).toBeTruthy();
  });

  it("opens an old score to its old breakdown, not the council's", async () => {
    serve(old);
    await open({ tab: "drivers", sel: "driver:vettel:race" }, "7");
    const detail = screen.getByRole("complementary", { name: "Sebastian Vettel" });
    expect(within(detail).getByRole("heading", { name: "How it adds up" })).toBeTruthy();
    expect(within(detail).getByRole("rowheader", { name: /Start · Win/ })).toBeTruthy();
    expect(within(detail).queryByRole("table", { name: "Council" })).toBeNull();
  });

  it("keeps the old stewarding review and Auditor tabs", async () => {
    serve(old);
    await open({ tab: "stewarding" }, "7");
    expect(screen.getByText(/Drive-through for Hamilton/)).toBeTruthy();
    cleanup();
    await open({ tab: "audit" }, "7");
    expect(screen.getByText("cites F99, which doesn't exist")).toBeTruthy();
  });
});
