# Spec: F1 retrospective analysis system

Status: ready-for-agent
Date: 2026-11-29

Context documents:
- **The framework** (`F1 Retrospective Rating Framework (2010–).md`, sections written §N): the rubric and the domain context.
- `GLOSSARY.md`: vocabulary.
- ADR 0001: code scores, the AI judges inside ranges.
- ADR 0002: separate admin and static site.
- ADR 0003: one agent per purpose.
- The **framework numbers file** (`framework.yaml`): every number the code uses.

## Problem Statement

The owner has written a detailed framework for rating every F1 race since 2010: driver, team and race ratings, stewarding consistency, and a Benchmark of "what should have happened". It is meant to feed a video series and a public website. Applying it by hand to even one round is a huge job:
- gathering timing data from several sources
- researching pre-2018 gaps on the web while respecting strict source tiers and a blocklist
- separating luck from skill, splitting fault and checking stewards' precedents
- doing the scoring maths
- writing a clear explanation for every score

Doing that for 20+ drivers, 10 teams and 20+ rounds a season, for 17 seasons, isn't realistic by hand.

The owner wants this to stay faithful to the framework, so the ratings can be trusted and audited. It also has to read like the owner talking: plain, casual English that explains how the race actually went, not a table of numbers. Some judgments can't be reduced to hard numbers and need a human-style read of the weekend. The owner also needs final control over everything that goes public.

## Solution

A local-only **admin** app where the owner picks a season, ticks one or more rounds and presses Run.

For each round, a pipeline:
- pulls the data, using only what the round needs, cached forever, with fallbacks and retries
- computes every number the data allows
- runs a fixed workflow of single-purpose AI agents: researcher, context, events, pass classifier, incident judge, steward reviewer, Benchmark, driver/team/race judges, writer, auditor

The AI judges work *inside* ranges that code sets from the framework. Code does the scoring maths.

The output is a full **analysis run**:
- driver ratings per session and per weekend
- team ratings
- the race rating
- the stewarding review with bias log
- the Benchmark output
- sources with tiers
- reasons in the owner's voice

The owner reviews the run. They can give plain-English feedback that re-runs just that part, override with a reason, and apply the eye test. Then they publish. Publishing exports JSON that a separate static, read-only public **site** is built from.

The AI runs through the `claude` CLI on Haiku by default. An opencode driver (for DeepSeek or others) is built alongside and can be switched in Settings.

## User Stories

### Running analyses

1. As the owner, I want to pick a season from 2010 to now and see its calendar, so that I can choose which rounds to analyse.
2. As the owner, I want to tick one or more rounds (with "select all") and press Run, so that I can analyse a single race or a whole season.
3. As the owner, I want ticked rounds to run one at a time in a queue, so that the machine and the AI limits aren't overloaded.
4. As the owner, I want each round on the calendar to show its status (not run, queued, running, paused, failed, needs review, published), so that I can see where everything stands.
5. As the owner, I want each round to show its data confidence (full, partial, thin), so that I know how much to trust its ratings.
6. As the owner, I want rounds that haven't happened yet to be disabled, so that I can't run an empty analysis.
7. As the owner, I want a live run monitor showing each workflow step, research rounds, retries and pause reasons, so that I can see what the system is doing.
8. As the owner, I want to pause, resume, retry a failed step or cancel a run, so that I stay in control of long runs.
9. As the owner, I want the queue to survive closing and reopening the admin, so that I don't lose a half-finished season run.
10. As the owner, I want to add optional observations to a round before running it (e.g. "Kimi had deployment issues last lap"), so that research knows where to look.
11. As the owner, I want my observations treated as unverified hints that must be backed by data or sources, so that my own bias can't move a score.

### Data

12. As the owner, I want the system to fetch only the data a round needs (that round, past races at that circuit in the same era, that season's earlier rounds, the last 5 races), so that there's no huge bulk download.
13. As the owner, I want every downloaded item saved to disk and never fetched again, so that re-runs make zero API calls and we never risk being banned.
14. As the owner, I want API calls kept at about half the published rate limits, with a generic user agent, so that we're a light, polite user of free services.
15. As the owner, I want failed downloads retried with growing waits and then tried from the next source in a fallback chain, so that one flaky source doesn't stop a run.
16. As the owner, I want the run to pause cleanly if the Wi-Fi drops, and to resume from the exact item where it stopped, so that nothing is lost or fetched twice.
17. As the owner, I want data that genuinely doesn't exist marked unknown rather than guessed, so that ratings never rest on made-up numbers.
18. As the owner, I want a "Refresh data" action for a single round, so that I can pick up corrected official results.
19. As the owner, I want pre-2018 rounds handled with the thinner data available, plus web research for the gaps, so that every season from 2010 can be rated.

### Analysis quality (framework fidelity)

20. As the owner, I want every driver rated for qualifying, sprint (if any) and race, plus a weekend score, so that the whole weekend is covered.
21. As the owner, I want every team rated per race on the §6 categories, so that team execution is judged separately from car pace.
22. As the owner, I want the race itself rated on the §7 categories, so that I can rank how good each race was.
23. As the owner, I want a context card filled for each round before any rating, so that era, car, driver, event, stakes and team dynamics are set first.
24. As the owner, I want uncontrollable events logged and neutralised both ways (bad luck removed, good luck removed), so that ratings reflect only what was controlled.
25. As the owner, I want Expected set from a multi-signal pace model and the Ceiling set by the Benchmark, so that results are judged against a fair standard.
26. As the owner, I want every position change classified (merit, pace/tyre offset, DRS, pit-cycle, gifted, lap 1), so that only merit passes earn full credit.
27. As the owner, I want track overtaking difficulty computed from historical position changes at that circuit and era, and marked provisional when there are fewer than 5 past races, so that "should that pass have happened" is judged fairly.
28. As the owner, I want incidents rated on fault split, impact band, stakes and verified allowance conditions *before* the stewards' verdict is seen, so that the verdict doesn't anchor the judgment.
29. As the owner, I want every stewarding decision checked against 2–3 precedents, my own analysed incidents first and then the web, or marked "insufficient precedent", so that consistency is tested properly.
30. As the owner, I want a bias log of every verdict with driver, team and nationality that only shows counts and never makes a bias claim on its own, so that claims of favouritism need real evidence.
31. As the owner, I want a Benchmark output (Ceiling ranges, ideal decisions, divergences and their cost) using only information known at the time, so that "what should have happened" has no hindsight.
32. As the owner, I want scoring to follow the §1 flow exactly (starting point, additions inside set ranges up to the "can rise to" cap, deductions = impact × fault × stakes × allowance), clamped to 1–10 in half points, so that the maths is consistent and auditable.
33. As the owner, I want the AI's read of how the weekend went (fighting drive or lucky one, sharp team or messy one, thrilling or dull race) to decide where in each range a score lands, so that ratings aren't purely mechanical.
34. As the owner, I want team judgment categories and race categories scored 1–10 by the judges from evidence, with pit stops and reliability computed, so that categories the data can't compute are still rated.
35. As the owner, I want qualifying rated by grid slot against one-lap Expected (pole as the "win"), and the sprint rated with the race rows, so that every session uses the same scale.
36. As the owner, I want the §11 edge cases handled (lap-1 non-fault NR, mechanical DNF threshold, grid penalties, substitutes rated only for sessions they drove, 2021–22 sprint qualifying as the weekend's qualifying), so that odd weekends are rated correctly.
37. As the owner, I want the weekend score weighted (race 70 / quali 30, or 60 / 25 / 15 with a sprint), with N/A sessions dropped and the rest scaled back up, so that the weekend score is fair.
38. As the owner, I want any judge that lacks evidence to ask for more research (up to 2 extra rounds) and otherwise mark low confidence or N/A, so that judgments are never forced on missing data.
39. As the owner, I want an auditor to check the draft (name-swap test, every claim cited, no sentiment as evidence, no hindsight, teammates side by side, no double-counted mistakes) and send flagged items back once, so that bias controls are actually enforced.
40. As the owner, I want unresolved audit issues and low-confidence items shown to me, not hidden, so that I can decide on them.
41. As the owner, I want each AI agent to do one job with only the inputs it needs, so that roles stay separate and each part can be re-run or swapped on its own.

### Web research and sources

42. As the owner, I want only the researcher agent to use the web, so that research is controlled in one place.
43. As the owner, I want blocked domains, paths and opinion-type pages refused in code before the AI can read them, so that the §15 blocklist can't be bypassed.
44. As the owner, I want every finding logged as fact or claim, with tier, URL, outlet country and quote, so that every score can be traced back to its sources.
45. As the owner, I want non-official facts to need two independent sources (same-outlet repeats count once), so that single reports don't decide anything.
46. As the owner, I want a claim from an outlet in the subject's own country to need support from official data or another country's outlet, so that national press bias is filtered.
47. As the owner, I want pages dated more than 30 days after the race treated as opinion, so that later retrospectives don't leak hindsight.
48. As the owner, I want findings that fail these rules kept as unverified and never used in a score or shown publicly, so that the record is complete but safe.
49. As the owner, I want claimed car problems and damage checked against lap data, so that excuses need evidence.

### Reasons and voice

50. As the owner, I want a one-line reason for every score, so that each score explains itself and doubles as a script line.
51. As the owner, I want a paragraph per driver and per team telling how the weekend went for them, so that the story isn't just numbers.
52. As the owner, I want a "story of the race" narrative about as long as my sample, so that I have a ready video script.
53. As the owner, I want all writing in my voice (casual, spoken, flowing, phrases like "kudos to" and "shame on", filler words removed), so that it sounds like me.
54. As the owner, I want every claim in the writing to trace to a cited fact, number or judgment, so that strong tone never turns into made-up content.

### Review, feedback and publishing

55. As the owner, I want a round review with tabs for drivers, teams, race, stewarding, Benchmark, sources and audit, so that I can check everything in one place.
56. As the owner, I want every score to expand into its full breakdown (start, each addition and deduction with factors, neutralisations, confidence, overrides, feedback history), so that I can see exactly why.
57. As the owner, I want to give plain-English feedback on any rating, reason or the race story and have only that part re-run with my note, so that I can correct things without redoing the round.
58. As the owner, I want a "remember for future races" option on feedback that makes it a calibration note scoped to an agent and optionally a circuit, team or driver, so that recurring corrections stick.
59. As the owner, I want to see, edit and switch off calibration notes, and see which ones each run used, so that standing rules stay under my control.
60. As the owner, I want to override any score with a reason, so that I have the final say.
61. As the owner, I want to apply the eye test (±1 max, may pass the cap, with a written reason), so that I can capture what only watching the race shows.
62. As the owner, I want to edit any text by hand, changing only that field, so that small fixes don't trigger re-runs.
63. As the owner, I want to re-run one driver, one team or one step without redoing the round, so that fixes are cheap.
64. As the owner, I want every run and re-run saved as a new version, never overwritten, so that nothing I or the AI did is lost.
65. As the owner, I want to compare two versions of a round side by side, so that I can see what changed.
66. As the owner, I want to publish one version per round, with the old one marked superseded, so that the site always shows exactly what I approved.
67. As the owner, I want an "Export script" Markdown file per round (race story, Benchmark, driver one-liners in finishing order, team one-liners, stewarding verdicts), so that I can record the video straight from it.
68. As the owner, I want the database backed up on every publish and daily to a folder I choose, keeping 30 copies, so that months of review work can't be lost.

### Settings and AI provider

69. As the owner, I want Settings to show health checks (Python environment, dependencies, `claude` login, opencode presence), so that setup problems are obvious.
70. As the owner, I want to choose the AI provider (claude or opencode), the default model (Haiku) and optional per-agent models, so that I can switch to DeepSeek or mix models later.
71. As the owner, I want the provider and model recorded on every run, so that I can compare models on the same race.
72. As the owner, I want a concurrency setting (default 3 parallel AI calls), so that I can balance speed against limits.
73. As the owner, I want the queue to pause cleanly when the AI usage limit is hit and resume later, so that limits don't break runs.
74. As the owner, I want a warning when the framework doc has changed since the numbers file was last confirmed, and a "confirmed in sync" button, so that the code never silently drifts from my rubric.
75. As the owner, I want every run tagged with fingerprints of the framework doc and the numbers file, so that each score traces to the exact rubric used.

### Season view

76. As the owner, I want a season view per driver showing median weekend score, best 3 weekends, consistency and pattern flags (the same mistake type 3+ times), so that seasons are judged as the framework says, not by a plain average.

### Public site

77. As a site visitor, I want a list of seasons and a calendar per season, so that I can find any analysed race.
78. As a site visitor, I want a round page with the race story, race score, driver and team tables with one-liners, the stewarding review, the Benchmark and sources, so that I understand the whole race.
79. As a site visitor, I want each score to expand to its full breakdown and data confidence, so that I can see the method is fair.
80. As a site visitor, I want to see when the owner overrode a score or applied the eye test, and why, so that human adjustments are open.
81. As a site visitor, I want driver and team pages showing scores across seasons, with renamed teams linked as a lineage, so that I can follow careers and teams.
82. As a site visitor, I want a methodology page showing the framework, so that I can read the rules.
83. As the owner, I want the site to contain only published data (no drafts, prompts, raw AI output, unverified findings or calibration notes), and no admin code, so that nothing private can leak.
84. As the owner, I want the site to be a static build I can deploy anywhere, so that there's no server to secure or pay for.

## Implementation Decisions

### Architecture

- **Two apps plus a pipeline** (ADR 0002).
  - **Admin:** a local Next.js app.
  - **Pipeline:** a Python 3.14 service (FastAPI, bound to localhost only, managed with uv). It holds all data, compute, agent, workflow, scoring, storage and publish logic.
  - **Site:** a Next.js static export that reads published JSON only.
  - Shared UI components live in a small workspace package.
  - One command starts the admin and the pipeline together.
  - The site must never import from the admin or the pipeline.
- **Live updates:** the pipeline streams run progress to the admin over server-sent events.
- **Setup:** install uv, sync Python dependencies, install JS dependencies, and check the `claude` login. Settings shows a health check for each.

### Framework as source of truth

- The framework doc stays the rubric. Agent prompts pull the sections they need at run time, found by § heading. They never copy rubric text.
- The framework numbers file mirrors every number the code needs, each tagged with its §:
  - scale
  - starting points and caps
  - the below-Expected gap mapping
  - addition ranges
  - eye test bounds
  - impact bands
  - fault step
  - stakes range
  - human allowances and cap
  - pattern-rule threshold
  - DNF threshold
  - pace constants
  - weekend, team and race weights
  - pre-race expectation weights
  - track-difficulty minimum
  - research limits
  - blocklist domains, paths and content keywords
- During this session the framework doc was edited in place with targeted edits only, never rewritten:
  - The second §13 was renumbered to §15 and marked as overriding §13/§14; §14 outlets are news-only.
  - §1 gained the below-Expected mapping, addition sizes, eye-test-past-cap and qualifying/sprint rules.
  - §5 gained the 3-repeat pattern threshold.
  - §6 and §7 gained scoring rules.
  - §7 gained the pre-race expectation weights.
  - §11 gained the weekend weights.
  Future doc changes follow the same partial-edit rule.

### Data layer

- **Sources and fallback chains per item:**
  - Calendar, results, grid, qualifying, status, standings: Jolpica API → FastF1's Jolpica interface → researcher (official results).
  - Lap times with positions: Jolpica → FastF1 (2018+).
  - Pit stops: Jolpica (2011+) → FastF1 → researcher (FIA pit summaries).
  - Tyres, sectors, speed traps, track status, weather, race control, practice: FastF1 (2018+) → OpenF1 (2023+) → researcher.
  - Team radio: OpenF1 (2023+) → researcher.
- **The Jolpica database dumps are not used.** They come in Jolpica's own database layout with undocumented number codes, and the layout can change. We use the API with a permanent cache instead.
- **History is fetched on demand**, for exactly what a round needs:
  - track difficulty: past races at that circuit in that era
  - pit median: that season's earlier rounds
  - pre-race form: the last 5 races

  There is no bulk backfill job.
- **Cache:** every successful response is written to a disk cache before use and never re-fetched, except via a single-round "Refresh data".
- **Rate limits:** Jolpica at most 2 requests/s and 400/hour; OpenF1 at most 2/s; FastF1 uses its own cache. Requests send a generic user agent with no personal details.
- **Retries:** network errors, 5xx and 429 are retried 5 times with exponential backoff (2–32 s), honouring Retry-After. Then the next source in the chain is tried.
- **Offline:** if every source fails with network errors, the run goes to `paused_offline` and resumes from the exact item.
- **Unknown data:** data that genuinely doesn't exist is marked unknown. Categories it feeds become N/A or get lower confidence. Nothing is guessed.
- **Round bundle:** one normalised round bundle per round is the only input later steps read.
- **Data confidence:**
  - full: 2018+ with FastF1 loaded
  - partial: 2011–2017, or gaps
  - thin: 2010, or key items unknown

### Computed by code (never by AI)

- the context card base
- the pace model (§2.3 signals, fuel correction default 0.03 s/kg, clean air > 2 s, setup bias flag)
- Expected ranges (race and one-lap), with car pace from both drivers plus season form
- every position change
- pit times against the era median
- track overtaking difficulty
- the pre-race expectation (grid 50%, practice long-run rank 25%, last-5 average finish 25%)
- championship stakes
- all scoring maths

### LLM runner

- **One interface:** run an agent with a prompt, an output schema and a tool set, and get validated JSON back.
- **claude driver (default):**
  - Print mode, Haiku, JSON output, the CLI's JSON-schema option, strict MCP config.
  - The prompt is passed on stdin, because of the Windows command-line length limit.
  - No tools for any agent except the researcher, which gets web search plus the source gate's fetch tool. The built-in web fetch is disallowed.
  - These CLI flags were checked as present in `claude` 2.1.330.
- **opencode driver:** built now behind the same interface, with the same MCP config, the prompt on stdin and the schema checked by our validator. Marked "unverified until installed".
- **Invalid output:** retried once with the validation error attached, then the step fails, with Retry available.
- **Pauses:** a usage or rate limit puts the queue in `paused_limit`. A network failure puts it in `paused_offline`.
- **Settings:** provider, default model, optional per-agent model, concurrency (default 3).
- **Logged per call:** agent, subject, provider, model, prompt hash, duration, reported cost, raw output.

### Agents (ADR 0003)

Each agent has one purpose, its own prompt, input slice, output schema and tool access.

| Agent | Job | Kept from it |
| --- | --- | --- |
| Researcher | The only web user: answers questions with logged findings | Draft scores |
| Context | Fills context card fields that data can't | — |
| Events | Logs and neutralises uncontrollable events; checks claimed problems and owner observations against data | Stewards' verdicts |
| Pass classifier | Classifies position changes | Driver identities (name-swap test) |
| Incident judge | Fault split, impact value inside its band, verified allowances, stakes | **The stewards' verdict** |
| Steward reviewer | Precedents (own analysed incidents first, then findings), rules and procedure checks, verdict, effect, bias log rows | — |
| Benchmark | Ceiling ranges, ideal decisions, divergences and cost | Outcomes after each decision point |
| Driver judge | One call per driver per session: values inside each addition/deduction range, N/A marking, category notes, the "how it went" read, teammate strength marked provisional | Other drivers' scores |
| Team judge | Scores team judgment categories 1–10 | — |
| Race judge | Scores race categories 1–10 | — |
| Writer | All reasons, paragraphs and the race story, in the owner's voice | — |
| Auditor | Checks the draft against §10.1 bias controls | — |

- **Citations:** every judgment cites the bundle fields or finding ids it used.
- **Judges and numbers (ADR 0001 amendment):** judges choose values only inside code-defined ranges. Team judgment categories and race categories are the one place a judge gives a 1–10 score.
- **Voice:** the owner's Las Vegas 2026 sample is stored as the style reference, with these rules:
  - casual spoken English
  - tell how the weekend went
  - strong tone allowed, but every claim cited
  - no filler words, light grammar cleanup, jargon explained
  - one-line reasons: one sentence; paragraphs: 3–6 sentences; race story: about the sample's length

### Workflow

Fixed order:

1. fetch
2. compute
3. initial research (questions built from the §12 checklist items still unknown for that era, plus owner observations)
4. context and events
5. pass classifier and incident judge
6. steward reviewer
7. Benchmark
8. driver judges and team judges, in parallel
9. race judge
10. scoring (code)
11. writer
12. auditor
13. one fix pass
14. needs review

Rules:
- **Research requests:** any judge may return research requests. The researcher answers, then that judge re-runs, up to 2 extra rounds per judge. After that the judge must decide, mark low confidence, or mark N/A.
- **Fix pass:** each auditor issue re-runs the flagged agent once. Issues still open go to the owner.
- **Saving:** every step and agent call output is saved, keyed by run, step, subject and input hash. Failed or paused runs resume from where they stopped.
- **Partial re-runs** (one driver, team or step) and **feedback re-runs** create a new version. It copies all other outputs and re-runs only the affected part and what depends on it.
- **Queue:** one round at a time, with agent calls in parallel up to the concurrency setting. The queue is persistent.

### Scoring

- **Starting point** from the controlled result: the §1 table, the below-Expected mapping (1–2 → 5, 3–4 → 4.5, 5–6 → 4, 7+ → 3.5), and the inherited-win, expected-win and on-course rules. Qualifying uses grid vs one-lap Expected, with pole as the win. The sprint uses the race rows.
- **Additions:** inside these ranges, summed and stopped at the cap.
  - beat Expected: +0.5 per position, max +1.5
  - racecraft: 0–1
  - damage management: 0–1
  - tyre/energy, adaptability, racing IQ: 0–0.5 each
- **Deductions:** impact value × fault share × stakes (1.0–1.25) × (1 − allowance, capped at 0.5). Each mistake is counted once. Teammate incidents include the cost to the team.
- **Order:** neutralisation is applied first. Clamp to 1–10 and round to half points. Then the eye test (owner only, ±1, may pass the cap), then clamp again.
- **Team score:** a weighted mean, equal weights with car fit at half. Pit stops are computed against the era median. Reliability is computed, with a customer power-unit failure counting half.
- **Race score:** the equal-weight mean of the race judge's category scores.
- **Weekend score:** race 70 / quali 30, or 60 / 25 / 15 on sprint weekends. N/A and NR sessions drop out and the rest are scaled back up.
- **Breakdown:** every score stores its full breakdown.
- **Framework version:** each run stores fingerprints of the framework doc and the numbers file. An unconfirmed doc change raises a warning.

### Source gate

- **Fetch tool:** an MCP server whose fetch tool refuses blocklisted domains and paths and opinion-type content (by keyword in the URL or title), returns allowed pages as text, and logs every fetch.
- **Post-validation** on every finding:
  - the source must be in the fetch log
  - blocked domains are rejected even when cited second-hand
  - the two-independent-source rule applies to non-official facts
  - the own-country rule applies
  - pages more than 30 days after the race are marked retrospective
- **Failures** are stored as unverified and excluded from scoring and the site.
- **Owner observations** count as Tier 3 claims until verified.

### Storage

Local SQLite with these entities:

| Entity | Notes |
| --- | --- |
| rounds | |
| owner observations | |
| runs | version, parent, reason (new / partial re-run / feedback), status (queued, running, paused_offline, paused_limit, failed, needs_review, published, superseded), framework fingerprints, provider, model, data confidence, calibration notes used |
| step outputs | |
| AI call log | |
| research requests | |
| ratings | score or NR/NA, confidence, breakdown, one-liner, paragraph |
| race stories | |
| findings | |
| stewarding decisions | |
| bias log | |
| audit issues | |
| overrides | override / eye test / text edit |
| feedback | |
| calibration notes | scope: agent, plus optional circuit, team or driver |
| fetch log | |

Rules:
- Runs are never deleted or overwritten.
- One published run per round.
- The database is backed up with SQLite's online backup on every publish and daily, to a folder chosen in Settings, keeping 30 copies.
- The disk cache and the database are git-ignored. Published site data is committed.

### Admin screens

- **Calendar:** season picker, round grid with status, data confidence, last run and observations, tick boxes, Run, and the season view.
- **Run monitor:** queue, live steps, research rounds, retries, pause reasons; pause, resume, retry, cancel.
- **Round review:** tabs for drivers, teams, race, stewarding, Benchmark, sources and audit. Per item: feedback (with remember), override, eye test, edit text, re-run. Per run: compare versions, export script, publish.
- **Settings:** health checks, provider, models, concurrency, calibration notes, backup folder, framework sync.

### Publish contract

- **Contents:** a versioned JSON export of published runs only:
  - season list
  - per-season index
  - per-round detail
  - per-driver and per-team histories
  - the team lineage map
  - a copy of the framework
- **Never included:** drafts, prompts, raw AI output, unverified findings, calibration notes.
- **Identities:** drivers are keyed by Jolpica driver id, teams by constructor id. Renamed teams are separate entries linked through the lineage map.
- **After export:** the admin shows the site build command. Deploying to a static host is manual.

### Season view

From published runs, per driver: median weekend score, best 3 weekends, consistency as the interquartile range, and pattern flags at 3+ repeats. No single combined number.

### Build order

Each milestone ends with its tests passing.

1. Scaffold, storage and the numbers-file loader
2. Data layer
3. Compute
4. Scoring
5. LLM runner
6. Source gate
7. Agents and prompts
8. Workflow
9. Admin UI, backups and export script
10. Publish and site
11. Pilot

## Testing Decisions

- **What a good test is:** tests check external behaviour through the highest seam available, not internals. They assert what the owner or a visitor would see: stored ratings, breakdowns, statuses, exported JSON, rendered pages. Refactoring agent internals or compute code must not break tests.
- **Seams (confirmed by the owner).** Four seams in total, as few as possible:
  1. **Pipeline API, run a round (primary).** Drive the pipeline through its HTTP API: queue a round, run it, read the results. Use a **fake AI CLI** that replays recorded agent responses and a **fake network transport** that serves recorded responses and can inject failures. This one seam covers:
     - data fetching, cache hits making no requests, the backoff schedule, Retry-After, fallback chains, offline pause and resume from the exact item, unknown marking, rate limiting
     - the workflow order, research requests capped at 2 rounds, the auditor fix pass
     - the information-hiding rules (the incident judge's input never contains the verdict; the pass classifier's input has no driver names)
     - partial and feedback re-runs copying the other outputs unchanged
     - calibration notes recorded on runs
     - versioning and publish/supersede
     - usage-limit pause, schema-retry, stdin for long prompts, both AI drivers
     - the export containing only published runs and no unverified findings
     - backups being written
  2. **Scoring engine.** A pure module tested directly because it's dense with rules:
     - every §1 row, the gap mapping, inherited and expected wins
     - the on-course rule (no double counting)
     - the deduction formula and allowance cap
     - caps, clamp, half points, eye test past the cap
     - weekend weights with N/A sessions
     - §11 edge cases
     - team and race means
     - the numbers file loading and fingerprinting
  3. **Source gate.** The fetch tool and finding validation, tested directly: blocked domains, paths and keywords; unfetched citations rejected; the two-source rule; same-outlet repeats counted once; the own-country rule; the retrospective flag.
  4. **Site build from a fixture export.** Build the static site from a fixed export and check the pages render, overrides and eye tests show with reasons, and nothing outside the export appears. The build fails if the site imports admin or pipeline code.
- **Prior art:** none. The repo has no code yet. The recorded-fixture pattern (fake AI CLI plus fake transport) is the house pattern for every pipeline test, and no test makes real AI or network calls.
- **Real-world check:** the pilot (below) is the manual end-to-end run, with real AI and network calls.

## Out of Scope

- Live or in-race analysis.
- Watching or processing video. The eye test is the owner's.
- A single combined season score.
- Teammate strength computed across seasons (provisional AI estimate only).
- Bulk download of all historical races, and the Jolpica database dumps.
- Setup work and development feedback ratings (not visible from outside, per §4.1).
- Season-level team context scoring (budget, cost cap, wind-tunnel allocation). It is shown as context only.
- User accounts, comments or any write path on the public site.
- Hosting and deploying the site (any static host; manual).
- Commercial use (needs a Jolpica supporter key first).
- Installing or verifying opencode for real.

## Further Notes

- **Pilot and definition of done:** from the Calendar, run **2024 São Paulo** (wet, chaos, full data), **2021 Abu Dhabi** (stewarding controversy, title stakes) and **2016 Spain** (thin data, teammate crash) end to end on Haiku with no manual steps. Each must produce:
  - every driver, team and race rating
  - the stewarding review, the Benchmark, reasons in the owner's voice, sources and an audit

  Also required:
  - Pulling the network mid-run pauses the run, and Resume finishes it without re-fetching.
  - Feedback on one rating re-runs only that part, and a remembered note appears in the next run's record.
  - Publishing produces a site build showing those rounds.
  - Backups appear in the chosen folder.
  - All tests pass.

  Pilot findings tune the numbers file (the allowances, addition sizes and gap mapping are starting values) and the prompts.
- **Verified during the session:**
  - The `claude` CLI 2.1.330 has the needed flags.
  - FastF1 3.10 installs on Python 3.14, and pandas has Python 3.14 Windows builds.
  - The Jolpica API is live.
  - uv is not installed yet.
  - opencode is not installed.
- **Still to confirm during the build:**
  - how the `claude` CLI signals a usage limit, so detection is reliable
  - the Formula1.com Power Rankings path in the blocklist (a best guess)
  - whether the Jolpica pit data covers 2011
- **Defaults the owner may veto:**
  - the 2/s and 400/h Jolpica limits
  - the 30-day research window
  - 2 extra research rounds and 1 audit fix pass
  - interquartile range for consistency
  - team lineage as separate linked entries
