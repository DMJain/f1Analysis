// Seam 4: build the static site from the fixed fixture export and read the pages it wrote.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { before, test } from "node:test";
import { fileURLToPath } from "node:url";

const SITE = dirname(dirname(fileURLToPath(import.meta.url)));
const OUT = join(SITE, "out");
const page = (path) => readFileSync(join(OUT, path), "utf-8");
const text = (path) => page(path).replace(/<!-- -->/g, "");

before(() => {
  execFileSync(process.execPath, [join(SITE, "node_modules", "next", "dist", "bin", "next"), "build"], {
    cwd: SITE, env: { ...process.env, SITE_DATA_DIR: join(SITE, "test", "fixture") }, stdio: "inherit",
  });
});

test("home lists the seasons and the season page is its calendar", () => {
  assert.match(text("index.html"), /href="\/seasons\/2018\/?"/);
  const season = text("seasons/2018.html");
  assert.match(season, /Australian Grand Prix/);
  assert.match(season, /href="\/rounds\/2018-1\/?"/);
  assert.match(season, /Chinese Grand Prix/); // in the calendar, not analysed yet
  assert.doesNotMatch(season, /href="\/rounds\/2018-3/);
});

test("the season page shows the season view: median, best 3, patterns, NR apart, team per round and the few-rounds note", () => {
  const season = text("seasons/2018.html");
  for (const want of ["Season view", "few rounds: 2 published", "too few rounds", "lock-up ×3 (R1, R2)",
    "R1 Force India, R2 Racing Point", "Esteban Ocon"]) {
    assert.ok(season.includes(want), `season page is missing ${want}`);
  }
  assert.match(season, /R2 · 8\.0<\/span><span[^>]*>R1 · 6\.0/); // best 3, best first, on score plates
  assert.match(season, /<td>R2<\/td>/); // ocon's NR weekend, listed apart
});

test("a round shows the story, scores, one-liners, breakdowns, confidence, the owner's override and eye test with reasons", () => {
  const r1 = text("rounds/2018-1.html");
  for (const want of ["The story of the Australian Grand Prix.", "7.5", "Lucky with the safety car.", "force_india had a tidy day.",
    "he was lucky the safety car came", "computed 8.5", "Data confidence: partial", "too harsh", "Perez pitted under the safety car.",
    "https://www.fia.com/doc", "Close all race."]) {
    assert.ok(r1.includes(want), `round 1 is missing ${want}`);
  }
  assert.match(r1, /<details/); // each score expands to its breakdown
  const r2 = text("rounds/2018-2.html");
  assert.ok(r2.includes("the move round the outside at turn 1") && r2.includes("Eye test"));
  assert.ok(r2.includes("thin"));
});

const HEADLINE = "Pérez gambles on the safety car and the restart splits the field down the middle at Albert Park";

test("the season calendar shows each round's headline; a round with no race score shows no NR", () => {
  const season = text("seasons/2018.html");
  assert.ok(season.includes(HEADLINE), "season page is missing round 1's headline");
  assert.doesNotMatch(season, /Bahrain Grand Prix(?:(?!<\/li>).)*>NR</s); // round 2 (an older export) has no race score: not "NR"
  assert.ok(text("rounds.html").includes(HEADLINE));
});

test("a round with every new field leads with the headline, then the story, and shows whys, a council split, the integrity flag and the Chair's verdicts", () => {
  const r1 = text("rounds/2018-1.html");
  const h1 = r1.match(/<h1[^>]*>(.*?)<\/h1>/s)?.[1];
  assert.equal(h1, HEADLINE);
  assert.ok(r1.indexOf(HEADLINE) < r1.indexOf("The story of the Australian Grand Prix."));
  assert.ok(r1.includes("Australian Grand Prix ·"), "the race name stays under the headline");
  for (const want of ["council split 5.5–8", "The reviewers disagreed by 2.5 points", "A disputed race-control call decided the podium.",
    "Harsher than past practice for the same move.", "Learned later: The FIA later clarified the rule.", "Monaco 2016: the same move, no penalty",
    "Pit under the safety car: the gap held.", "Stayed out under the safety car.", "force_india had a tidy day."]) {
    assert.ok(r1.includes(want), `round 1 is missing ${want}`);
  }
  assert.equal(r1.replace(/<script[\s\S]*?<\/script>/g, "").match(/council split/g).length, 2); // perez's weekend: in the row and in its working; no other score is split
});

test("an older round without headline, splits or race score still renders, with no NR for the missing race score", () => {
  const r2 = text("rounds/2018-2.html");
  assert.match(r2, /<h1[^>]*>Bahrain Grand Prix<\/h1>/);
  assert.doesNotMatch(r2, /council split|>NR</);
  assert.ok(r2.includes("not scored"));
});

test("driver and team pages show scores across seasons and renamed teams link through the lineage", () => {
  const perez = text("drivers/perez.html");
  assert.ok(perez.includes("Australian Grand Prix") && perez.includes("Bahrain Grand Prix"));
  assert.match(perez, /href="\/teams\/force_india\/?"/);
  const fi = text("teams/force_india.html");
  assert.match(fi, /href="\/teams\/racing_point\/?"/);
  assert.match(text("teams/racing_point.html"), /href="\/teams\/force_india\/?"/);
});

test("the methodology page shows the framework", () => {
  const m = text("methodology.html");
  assert.ok(m.includes("A score is a judgment, not a starting point plus additions."));
  // the Markdown is rendered: headings, ordered lists with bold, tables
  assert.match(m, /<h3[^>]*>1\. Scoring flow<\/h3>/);
  assert.match(m, /<ol><li><strong>Fill the context card<\/strong> first\.<\/li>/);
  assert.match(m, /<th scope="col">Meaning<\/th>/);
  // the council and the median in plain words, the split threshold from the numbers file
  for (const want of ["five AI reviewers", "the median", "1.5 points or more apart", "council split"]) assert.ok(m.includes(want), `methodology is missing ${want}`);
});

test("the home page explains the council, not the old start table or weighting", () => {
  const home = text("index.html");
  assert.ok(home.includes("the Chair") && home.includes("inside their range"));
  assert.doesNotMatch(home, /starts from the result|70 ?\/ ?30|Points are added|the score is the median/);
});

test("a council split says the score is the Chair's, held to the reviewers' range, not their median", () => {
  const round = text("rounds/2018-1.html");
  assert.ok(round.includes("council split") && round.includes("the Chair settled it inside their range"));
  assert.doesNotMatch(round, /middle of their views|\(the median\)/);
  assert.doesNotMatch(text("methodology.html"), /middle of real disagreement/);
});

test("nothing outside the export appears", () => {
  for (const path of ["index.html", "rounds/2018-1.html", "drivers/perez.html"]) {
    assert.doesNotMatch(page(path), /needs_review|127\.0\.0\.1|PIPELINE_URL/);
  }
});

test("the boundary check fails a site that imports the admin or the pipeline", () => {
  const check = (dir) => spawnSync(process.execPath, [join(SITE, "scripts", "check-boundary.mjs"), dir], { encoding: "utf-8" });
  assert.equal(check(SITE).status, 0, check(SITE).stderr);
  for (const bad of ['import { pipeline } from "../../admin/lib/pipeline";', 'const x = require("../pipeline/src/f1pipeline/app.py");']) {
    const dir = mkdtempSync(join(tmpdir(), "site-boundary-"));
    mkdirSync(join(dir, "app"));
    writeFileSync(join(dir, "app", "page.tsx"), bad);
    const res = check(dir);
    assert.notEqual(res.status, 0, bad);
    assert.match(res.stderr, /admin|pipeline/);
  }
});
