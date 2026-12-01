# Spec: Council review: right, fast, and explained

Status: ready-for-agent
Date: 2026-12-02

Context documents:
- **The framework** (`F1 Retrospective Rating Framework (2010–).md`, revised Dec 2, 2026; sections written §N): the rubric. §1, §2.4, §5–§9 and §11–§12 were rewritten for this spec.
- `GLOSSARY.md`: vocabulary (Council, Council member, Chair, Data sheet, Season dossier, Weekend dossier, Car potential, Occasion, Headline, Calibration race).
- ADR 0004: a council of AI reviewers scores; code owns the facts and checks every number. It supersedes ADR 0001 and ADR 0003.
- ADR 0002: separate admin and static site; publishing is a static JSON export (unchanged).
- `docs/calibration-prompt.md` and the `calibration/` folder: 7 races reviewed by 6 chat models, used as a reference, not as answers.
- The previous spec, `.scratch/f1-analysis-system/spec.md`: everything it built that this spec doesn't replace stays (calendar, queue, review screens, overrides, eye test, publish, backups, site).

## Problem Statement

The owner makes an F1 video series and writes long-form reviews. The analysis system was built to rate every round faithfully to their framework, but it fails on all three things that matter:

1. **The reviews are not good enough to publish.** The Bahrain 2010 run (v3) matched the consensus of six strong chat models within one point for only 7 of 24 drivers, and it was wrong in both directions: Alguersuari 8.5 against a consensus of 6, Bruno Senna 8 against 5.75, Rosberg 9 against 7.5, Hamilton 6.5 against 7.75, Petrov 3.5 against 6. Ferrari, who scored their first one-two since 2008, got 7.5 where every model gave 8 to 9. The one-liners say things like "30% qualifying, 70% race" instead of why a driver scored what they scored. The ratings miss the wider context of the driver, the car and the season. The owner says people would tear these reviews apart.
2. **It is far too slow.** One round made about 580 separate AI calls and took about three hours. The owner asked for ten minutes. A person pasting the framework into a chat gets a better review in five.
3. **It breaks.** The writer step fails a round when the AI cites input paths that don't exist (step 122: `qualifying.read`, `race.start.value`, `weekend.score` and others). A retry starts the round from the beginning rather than from the failed step.

The causes are structural. Code built every score from a start table plus additions and deductions, so a score could be no better than the arithmetic, and the arithmetic had no sense of the car, the season or the occasion. One agent per purpose, per driver, per category meant no agent ever saw the whole weekend, and the call count made speed impossible. The calibration reviews also showed where good reviewers go wrong: most big disagreements came from a wrong or missing fact (a missed puncture, a flipped fault split, a pit lap counted differently, a grid position from before a disqualification), not from bad judgment, and good luck was rarely removed as carefully as bad luck.

## Solution

Rebuild the analysis of a round around three goals at once: a flawless review, a very fast run, and a RAG-backed council of AI agents.

**Flawless review.** Facts are settled before anyone scores. Code builds a data sheet from timing data with an ID on every fact. One research stage builds the weekend dossier, an incident ledger (every contact, penalty and failure with its fault split and source) and a luck ledger (every position gained or lost to things the driver didn't control, gains as carefully as losses), on top of a season dossier that carries the season's context and the story of the rounds already rated. Every reviewer works from the same facts. Scores follow the revised framework: a judgment on the §9 scale from car potential, execution, difficulty and a tightly limited occasion, checked against anchors, with no start table and no 70/30. Every score comes with a "why" that names the car's level, the decisive act and who owned it, and which way luck ran. After writing, code checks every number in the text against the data sheet. Each round gets a headline that names its defining story ("Hamilton masterclass").

**Very fast.** About 12 to 15 AI calls per round instead of about 580, most of them in parallel, with a time budget per stage and a total under 15 minutes from Run to finished review (the season dossier is built once per season and isn't counted). Every stage saves its output, so a retry reruns only the stage that failed.

**RAG-AI agent council.** Each round has its own folder: data sheet, ledgers, season and weekend dossiers, every source page saved as text, the anchors, and the verdicts of earlier rounds. Five council members (Analyst, Racer, Engineer, Fan, Bias auditor) are AI agents that search that folder with file tools. Each scores the whole grid independently and blind to the others, ranking the grid before giving numbers. Code takes the median and keeps the spread. A member far from the median re-checks only that score, still blind. A Chair writes the final reasons and may move a score only inside the council's range. A Writer turns the verdicts into the race story, the video script and a long-form article. Each role is a command line in a config file, so it can run on the Claude Code CLI, opencode or another CLI, and on any model, without code changes. The target setup is Haiku for every role; the Chair runs on Opus at low effort for now.

The owner's review, overrides, eye test, feedback, publishing and the static site work as before, now showing the headline, the council split and the evidence behind each score.

## User Stories

### Running a round

1. As the owner, I want a round to go from Run to a finished review in under 15 minutes, so that I can review several rounds in one sitting.
2. As the owner, I want to see each stage's elapsed time and budget on the run monitor, so that I know where a slow run spent its time.
3. As the owner, I want a run to record how long each stage and each AI call took, so that slow stages can be found and fixed.
4. As the owner, I want a run to make about 12 to 15 AI calls, so that runs are fast and cheap.
5. As the owner, I want the council members' calls to run at the same time, so that five reviewers cost about the time of one.
6. As the owner, I want a stage that runs over its budget to be stopped and retried once, then failed with a clear message, so that one stuck call can't hold a run for an hour.
7. As the owner, I want a retry to rerun only the stage that failed, using the saved outputs of the stages before it, so that a late failure doesn't cost the whole run again.
8. As the owner, I want a run that was cancelled or paused to resume from its last finished stage, so that no finished work is redone.
9. As the owner, I want one council member that fails twice to be dropped from that round with a note, rather than failing the round, so that four good reviews still produce a result.
10. As the owner, I want a run to fail only when it can't produce a trustworthy result (for example, fewer than three council members succeeded, or the data sheet couldn't be built), so that failures are rare and meaningful.
11. As the owner, I want the season dossier built once per season, before the first round I run, so that rounds don't spend time on context that doesn't change.
12. As the owner, I want the season dossier extended with each finished round's headline and key results, so that round 8 knows rounds 1 to 7's story.
13. As the owner, I want to rebuild a season dossier on demand, so that I can refresh it if it was built badly.

### Facts first

14. As the owner, I want a data sheet for each round built by code from timing data, with an ID on every fact, so that every number in the review can be traced and checked.
15. As the owner, I want one classification per session with every position labelled (on track, after disqualification, after penalty), so that reviewers never mix them.
16. As the owner, I want one lap-counting convention for stops, incidents and safety cars, so that the same stop isn't on lap 16 in one place and lap 17 in another.
17. As the owner, I want safety-car drive-throughs and penalties kept out of the pit-stop list, so that strategy isn't read from fake stops.
18. As the owner, I want each car's potential on one lap and on long runs, and its qualifying or race bias, in the data sheet, so that every driver is judged against their car.
19. As the owner, I want teammate gaps in qualifying and race pace in the data sheet, so that driver and car can be separated.
20. As the owner, I want "what if" gaps (would a stop have kept the lead?) computed from summed lap times, so that no reviewer has to guess them.
21. As the owner, I want facts that timing data doesn't cover (pit stops and tyres before 2011–2018, weather, damage) to come from research, marked as research with their source, so that I know which facts are softer.
22. As the owner, I want an incident ledger for each round, with lap, drivers, what happened, the fault split and its source, so that every reviewer judges the same incidents.
23. As the owner, I want a fault split without a source marked low confidence, so that a guess isn't treated as a finding.
24. As the owner, I want a luck ledger listing every position each driver gained or lost to safety cars, red flags, attrition, rivals' mistakes, team errors or failures, so that good luck is removed as carefully as bad luck.
25. As the owner, I want each strategy call to name who made it, the team or the driver, with evidence, so that credit and blame go to the right place.
26. As the owner, I want a call whose owner can't be shown to move neither score and be marked unknown, so that nobody is credited or blamed on a guess.

### Research

27. As the owner, I want the weekend dossier built in one research stage that searches the web in parallel, so that it gathers more context than before in a fraction of the time.
28. As the owner, I want the research to follow my source rules (§10, §15): tiers, the blocklist, news-only outlets, two sources for facts outside Tier 1, so that the dossier is as clean as before.
29. As the owner, I want code to drop any dossier claim whose only source is on the blocklist, so that the source rules don't depend on the AI alone.
30. As the owner, I want every claim in the dossier to carry its URL, so that I can check it.
31. As the owner, I want every source page the research used saved as text in the round folder, so that reviewers can read the source and not just a summary.
32. As the owner, I want published driver ratings, power rankings, "verdict" pieces and pundit or YouTube reviews never used as sources, so that our ratings are our own.
33. As the owner, I want the research to cover the checklists in §2.4 for every driver and team, so that no driver is rated with missing context.
34. As the owner, I want my optional observation for a round passed to the research as a hint, so that it's checked against sources before it can matter.

### The council

35. As the owner, I want five council members, each weighing the evidence through a different lens (Analyst, Racer, Engineer, Fan, Bias auditor), so that the review covers data, racecraft, strategy, context and fairness.
36. As the owner, I want the Fan member to bring the season's context and history (debuts, firsts, streaks, what this result meant) without favouring any team or driver, so that reviews have the memory a die-hard fan brings.
37. As the owner, I want the Bias auditor to apply the name-swap test and check for champion halo, result bias, nationality and narrative bias, so that no driver is scored on reputation.
38. As the owner, I want a Retriever agent to search the round folder and build one evidence pack per driver, team and the race (the data-sheet facts, ledger entries, dossier claims and quoted source passages that bear on it, grouped under the §2.4 checklist), so that every council member starts from the same, complete, well-ordered evidence.
38a. As the owner, I want code to verify every fact ID and every quoted passage in an evidence pack against the round folder, and to flag a checklist item the pack couldn't fill as a gap, so that packs can't invent evidence and gaps are visible.
38b. As the owner, I want council members to read the evidence packs first and still be able to search the round folder with file tools, so that scores differ by judgment, not by who found which fact.
39. As the owner, I want council members unable to search the web, so that they stay fast and consistent.
40. As the owner, I want each council member to rank the grid by how well each driver used their car before scoring, so that a driver who clearly beat their teammate doesn't end up below them without a reason.
41. As the owner, I want each council member to give qualifying, sprint, race and weekend scores for every driver, a score for every team and for the race, each with two or three evidence points citing fact IDs, so that every score is backed.
42. As the owner, I want council members scoring independently and never seeing each other's scores, so that they don't drift toward each other.
43. As the owner, I want the median of the council as each score, with the spread kept, so that one wild reviewer can't move a score.
44. As the owner, I want a council member whose score is more than 1.5 from the median to re-check that score against the data sheet without seeing the others, so that outliers are corrected or confirmed on evidence.
45. As the owner, I want a big split (1.5 or more) shown on the review and the site ("council split 5.5–8"), so that real disagreement is visible, not hidden.

### The chair and the verdict

46. As the owner, I want a Chair to write the final scores and reasons from the council's work, so that every score has one clear explanation.
47. As the owner, I want the Chair to move a score only inside the council's range, or by half a point beyond it, and to name a fact ID when it does, so that one model can't overrule five.
48. As the owner, I want every score's "why" to name the car's level, the decisive act and who owned it, and which way luck ran, so that a viewer understands it in one read.
49. As the owner, I want a "why" never to restate the result ("started 13th, finished 7th"), use passive voice to hide who caused something, or lean on adjectives, so that one-liners are useful.
50. As the owner, I want a 3 to 6 sentence paragraph for every driver and team in my spoken voice (`voice.md`), so that it can be read out in the video.
51. As the owner, I want each driver's review to show car potential, the on-course result, luck removed, mistakes with fault share, and occasion if used, so that the score can be audited.
52. As the owner, I want scores to follow the revised framework: no start table, no 70/30, sessions judged separately, the weekend judged as a whole, so that ratings are fair and not mechanical.
53. As the owner, I want occasion used only within the framework's limits (±0.5, named, never for storylines, sympathy, reputation or luck), so that big moments count without inflating scores.
54. As the owner, I want NR used only as §11 allows, never for missing research, so that drivers aren't left unrated because a fact wasn't found.
55. As the owner, I want team scores to charge strategy and pit-wall calls to the team and not count a driver's own crash, so that team and driver ratings don't double-count.
56. As the owner, I want a stewarding review of every decision that changed a result, with precedents dated before the race and the §8 verdict, so that the consistency check is honest.
57. As the owner, I want a race decided by a disputed race-control call handled as §8 says (judged by the rules and practice of the time, neutralised for every driver it moved, later findings recorded separately, no "robbed" or "gifted" in verdicts), so that controversial races are fair to everyone.
58. As the owner, I want the race score to reflect the racing, with a separate integrity flag when a disputed call decided it, so that the race's quality and its controversy are both shown.
59. As the owner, I want the Benchmark's "what should have happened": the 5 to 10 moments where a driver or team diverged from the best call available at the time, with the lap and the cost, so that the video has its segment.
60. As the owner, I want three things a casual viewer missed, so that the video and the article have fresh angles.
61. As the owner, I want each round to get a headline that names its defining story the way a fan would remember it ("Hamilton masterclass" for 2021 São Paulo, "Red Bull's golden boy finally wins it" for 2021 Abu Dhabi, "Youngest four-time world champion" for 2013 India, "Mercedes takes it all" for 2014 Bahrain), so that each round has an identity on the site and in the video.
62. As the owner, I want a headline to be true and never a verdict on a disputed call, so that it can't mislead.
63. As the owner, I want to edit the headline like any other text, with the edit kept next to the original, so that I have the final word.

### Writing and checking

64. As the owner, I want a race story of 300 to 500 words in my spoken voice, so that it opens the video.
65. As the owner, I want a video script with the headline, race story, "what should have happened", driver lines in finishing order, team lines and stewarding verdicts, so that I can record from it.
66. As the owner, I want a long-form article of about 2,000 to 3,000 words for Substack, so that I can publish a written review.
67. As the owner, I want an evidence file listing every claim with its source, so that I can check anything before I publish.
68. As the owner, I want the Writer to add no facts beyond the Chair's verdicts and the evidence, so that the prose can't introduce errors.
69. As the owner, I want code to check every number, position and lap in the written output against the data sheet, so that "won by 12 seconds" can't ship when it was 16.
70. As the owner, I want a number that fails the check sent back once for correction, then removed or marked unverified if it still fails, so that a failed check never fails the round.
71. As the owner, I want loaded words ("robbed", "gifted", "choked") in verdicts flagged, so that the review stays fair in tone.
72. As the owner, I want no AI output to fail a round over citation paths, so that the step-122 failure can't happen again.

### Models and configuration

73. As the owner, I want each AI role (research, council member, Chair, Writer) defined as a command line in one config file, so that I can switch a role to another CLI or model by editing one line.
74. As the owner, I want ready-made presets for the Claude Code CLI, opencode, Gemini CLI and Codex, so that switching doesn't mean working out flags.
75. As the owner, I want each role's config to say how its output is read and whether the CLI enforces the schema or our code checks it, so that any CLI works.
76. As the owner, I want every role to work on Haiku, so that the system doesn't depend on access to bigger models.
77. As the owner, I want the Chair on Opus at low effort for now, switchable to Haiku with one line, so that I can keep running when Opus access ends.
78. As the owner, I want the Settings screen to show each role's command and model and to health-check each one, so that I see a broken role before a run.
79. As the owner, I want each run to record which command and model every role used, so that runs can be compared.
80. As the owner, I want each AI call to start as fast as the CLI allows while keeping my subscription login, so that startup overhead stays small.

### Review, feedback and calibration

81. As the owner, I want the round review to show, for each score, the council's scores, the median, the spread, the Chair's final score and its reason, so that I see how the score was reached.
82. As the owner, I want to open a score and see its evidence (fact IDs with their facts, ledger entries, dossier claims with sources), so that I can check it quickly.
83. As the owner, I want my feedback on one driver or team to rerun only that subject's council scores and the Chair's reason, with my note as owner input, so that a correction takes a minute.
84. As the owner, I want my calibration notes added to future council and Chair prompts, as before, so that lessons carry forward.
85. As the owner, I want overrides, the eye test and text edits to work as before, so that I keep the final say.
86. As the owner, I want to compare a run against the calibration files for that round (each driver's score against the six models' median, within one point or not, and the reason where not), so that I can see whether the pipeline is calibrated.
87. As the owner, I want to compare two runs of the same round side by side, including runs with different Chair models, so that I can see what a model change costs.

### Publishing and the site

88. As the owner, I want publishing to export the headline, the council split and each score's "why" and paragraph, so that the site shows them.
89. As a fan, I want each round page to lead with its headline, so that I know the story before the numbers.
90. As a fan, I want to see when the council split on a score, so that I know which ratings are debatable.
91. As a fan, I want each score's "why" to tell me the real reason in one sentence, so that I trust the rating.
92. As a fan, I want the stewarding review, the Benchmark and the race story on the round page, as before, so that I get the whole story.

## Implementation Decisions

### The round folder (the RAG store)

- Each run has its own folder in the data directory. It holds: the data sheet, the incident and luck ledgers, the weekend dossier, every saved source page as text, a copy of the season dossier as it stood, the anchors, the framework, the voice guide, active calibration notes, and the verdicts of earlier rounds in that season. Every stage's output is saved there too.
- Council members, the Chair and the Writer run with the round folder as their working directory and file tools (read, search, list) only. No web tools, no tools that write outside the folder.
- Embeddings are not used. For a corpus this small, agentic file search is enough and stays current.
- **Retrieval is an agent.** The Retriever (one role in the config, Haiku) searches the folder with file tools and writes an evidence pack per subject: for each §2.4 checklist item, the matching data-sheet facts (by ID), ledger entries, dossier claims (by ID, with tier and URL) and short quoted passages from saved sources (with the file they came from). Subjects are split into a few parallel batches. Code then checks the pack: every ID exists, every quote is an exact passage of the named file, every checklist item is filled or marked as a gap. A failed check is sent back once; anything still failing is dropped and logged.
- Evidence packs are the council's main input; the data sheet and ledgers are always included in full alongside them.

### Stages and time budget

A run is a fixed sequence of stages. Each stage declares its inputs, has a time budget, saves its output, and is skipped on retry or resume if its saved output matches its inputs.

| Stage | What | AI calls | Budget |
| --- | --- | --- | --- |
| Data sheet | Code: fetch (cached), classify, compute | 0 | 1 min |
| Weekend research | One agentic research session with web tools and parallel subagents; writes the dossier, ledgers and source pages | 1 | 4 min |
| Evidence | Code: validate the ledgers, apply the blocklist, index the folder. Then the Retriever agent builds one evidence pack per driver, team and the race, in parallel batches; code verifies every fact ID and quoted passage | 2–4 | 1.5 min |
| Council | Five members in parallel | 5 | 3 min |
| Outlier re-check | Code finds outliers; each member with outliers re-checks them in one call, in parallel | 0–5 | 1 min |
| Chair | Final scores and reasons; may split into parallel calls by section (drivers; teams, race, stewarding, Benchmark, headline) | 1–2 | 2.5 min |
| Writer | Race story and script; article in a parallel call | 1–2 | 2 min |
| Checks | Code: number check, wording check, one correction call if needed | 0–1 | 0.5 min |

- Total budget under 15 minutes. The season dossier is a separate, once-per-season job (about 5 minutes) that a run waits for if it doesn't exist yet. That wait isn't counted.
- A stage over budget is stopped and retried once; a second overrun fails the run at that stage, resumable.
- Concurrency for parallel stages comes from the config.

### Data sheet

- Built by code from the existing fetchers and cached data. Every fact has a stable ID within the run (for example `F012`) and a kind, value and source (timing, or research with its URL).
- Content: labelled classifications per session, grid, laps and positions, stops with lap and owner field, stints and tyres where covered, SC/VSC/red-flag periods, car potential per team (one-lap and long-run ranks, bias flag), teammate gaps, pit-stop and reliability guides from §6, laps of green-flag running, and computed "what if" gaps.
- Pre-2018 gaps are filled from the weekend research and marked as research facts with sources.

### Research outputs

- The weekend research returns, schema-checked: dossier claims (statement, kind fact or claim, tier, URLs, subject), the incident ledger, the luck ledger, the owner of each strategy call, and stewarding decisions with precedents (each with its date).
- Code drops claims whose only sources are on the blocklist, rejects precedents dated after the race, and records what it dropped.
- The season dossier has the same claim shape plus per-team and per-driver season context, and a running list of rated rounds (headline, podium, key results).

### Council output (per member, schema-checked)

- A ranking of the grid by how well each driver used their car.
- For every driver: qualifying, sprint (sprint weekends), race and weekend scores (half points, or NR with the §11 reason), car potential, the on-course result, luck removed, mistakes with fault share, occasion if used, two or three evidence points citing fact or claim IDs, and a draft "why".
- For every team: score, category notes (§6), evidence points, draft "why".
- For the race: score, category notes (§7), integrity flag if any.
- The lens is stated in the member's instructions as which evidence it weighs more, never as an attitude. No member is told to disagree.

### Aggregation

- Per score: the median of the members who scored it, the minimum, the maximum and each member's score.
- Outliers: a member more than 1.5 from the median re-checks that score with the data sheet, without seeing any other score. The re-checked score replaces theirs; the median is recomputed.
- Every threshold (outlier distance, split shown on the site, the Chair's bound) lives in the framework numbers file.

### Chair

- Input: the council outputs (members anonymised), the medians and spreads, and the round folder.
- Output: for every score, the final score, the "why", the paragraph and the breakdown fields; team and race verdicts; stewarding verdicts; the Benchmark divergences; three things a casual viewer missed; the headline.
- Code enforces the bound: a final score outside the council's range by more than half a point, or outside the range without a fact ID, is clamped to the bound and flagged.

### Writer

- Input: the Chair's verdicts, the voice guide, the evidence. Output: the race story, the video script, the long-form article, the evidence file.
- It adds no facts.

### Checks

- Number check: code extracts every number, position, lap, gap and time from all written output and matches it against the data sheet, allowing stated rounding. Failures go back to the stage that wrote them in one correction call; anything still failing is removed or marked unverified. A failed check never fails the round.
- Wording check: a list of loaded words in verdicts and one-liners, flagged for the owner.
- The cite-path validation of the old writer is removed.

### AI role config

- One config file at the repo root defines each role (research, season research, council member, Chair, Writer): the command line with placeholders for model and schema, the model, effort, how the schema is enforced (by the CLI's flag, or in the prompt and checked by our code), how the answer is read from the CLI's output, which tools are allowed, the time budget and concurrency.
- Presets for the Claude Code CLI (print mode, JSON output, schema flag, tool allow-list, a permission mode that never prompts, no session saved), opencode (`run` with a model, permissions as inline config, JSON events), Gemini CLI and Codex.
- Default: every role on Haiku via the Claude Code CLI; the Chair on Opus at low effort until switched.
- Startup: use the fastest flags that keep the subscription login (`--bare` needs an API key and isn't usable); measure and record per-call startup.
- The prompt is passed on standard input where the CLI supports it.
- The existing runner (process tracking, cancel, usage-limit and offline handling) is kept and driven by the config.
- Settings shows each role and health-checks its command; editing happens in the file.

### What is removed or kept

- Removed: the per-agent judges (pass classifier, incident judge, steward reviewer, Benchmark, driver, team and race judges, auditor), the research-request loop, the code source gate as a fetch filter, the score arithmetic of the old §1 and §11, and the writer's cite validation.
- Kept: the calendar, the queue (run, pause, cancel, resume, retry), the fetchers and caches, the review screens, overrides, eye test, feedback, calibration notes, publish, backups, export, the site.
- The framework numbers file drops the old start table, addition sizes and weekend weights, and gains the council thresholds and stage budgets.

### Storage and contracts

- Ratings keep their place in the database; the breakdown gains the council scores, median, spread, the Chair's bound flag, car potential, on-course result, luck, mistakes, occasion and evidence references.
- A round's run gains its headline, the race integrity flag, the video script, the article and the evidence file.
- The publish export (the contract with the site, ADR 0002) gains the headline, each score's council split and "why". Older published versions without them still render.

### Feedback

- Feedback on one subject reruns that subject's council scores (all five members, only that subject) and the Chair's verdict for it, with the owner's note as input, as a new version. Other subjects are copied.

### Calibration comparison

- A tool reads the calibration files for a round (the score tables at their end) and reports, per driver, the run's score, the six models' median and range, and whether the run is within one point. It is used in the acceptance runs and from the admin.

## Testing Decisions

- A good test drives the system from the outside and checks what the owner would see: a round queued through the run API reaches review with the expected scores, texts, flags and stage records. Tests don't check prompts' wording, internal function calls or file layouts.
- **Seam 1: a round run end to end through the run API**, with the existing fake transport and fake FastF1 for data and the existing fake AI CLI (which replays recorded answers by prompt match) set as the command for every role in the config. This one seam covers stages, aggregation, the Chair's bound, the checks, retry and resume, feedback, export and publish. Prior art: the run API tests (queue, retry reruns only the failed step, resume after restart) and the rating tests that run a round with recorded AI answers.
- **Seam 2: the AI role runner**: a role in the config, run against the fake AI CLI, turns into the right command line and its output is read and validated. Prior art: the LLM runner tests.
- Cases the tests must cover:
  - Medians, spreads and outlier re-checks, including a member that fails twice and is dropped, and a round with too few members that fails.
  - The Chair moving a score beyond the bound without a fact ID, clamped and flagged.
  - The number check catching a wrong gap, sending it back, and removing it if still wrong, without failing the round.
  - A blocked-source claim dropped, and a precedent dated after the race rejected.
  - Retry rerunning only the failed stage; resume after cancel and after restart.
  - Stage budget overrun: retried once, then failed and resumable.
  - Sprint weekends, NR cases, a disqualification with labelled positions, a race with an integrity flag.
  - Feedback rerunning one subject only.
  - Export containing the headline and council split, and older versions still rendering.
  - Switching a role's command in the config to the opencode preset, with the schema checked by our code.
- The existing guard that fails any test touching the real network or a real AI CLI stays.
- **Acceptance (live, not in the test suite):** a real run of 2010 Bahrain must finish in under 15 minutes (season dossier excluded), with no failed stage, every number passing the check, and each driver's weekend score within one point of the calibration median for at least 80% of drivers, with the rest explained. The run is repeated with the Chair on Haiku to show the difference. Then the other six calibration races are run and compared the same way. The owner reads the results and decides whether they would publish them.

## Out of Scope

- Running any AI on the public site; it stays static (ADR 0002).
- Using chat models' reviews as answers, or putting them in any prompt; they are a reference for checking only.
- YouTube or pundit reviews as sources; their depth and clarity are a style bar for the Writer only.
- A debate round between council members; the evidence says it makes scores conform, not improve.
- Embedding-based retrieval or a vector database.
- Installing opencode or adding a DeepSeek, Gemini or other non-Claude member; the config supports it, and the owner adds it later with their own login or key.
- Season ratings, the season view and driver career pages beyond showing the new fields.
- Video or image generation, and posting to Substack; the system produces the text.
- Tuning the anchors beyond the calibration races; that comes from the owner's reviews of real runs.

## Further Notes

- The framework was revised on Dec 2, 2026 as part of this spec. The admin's framework sync will show it changed; the new fingerprint is recorded on every run as before.
- The calibration files show where reviewers go wrong, and the design aims at those spots: facts settled in code and ledgers, luck removed in both directions, occasion and NR tightly limited, credit for strategy calls given to their owner, precedents dated before the race, and numbers checked by code.
- Model tendencies from calibration: the Claude models scored 0.3 to 0.45 below the six-model median and the Gemini models about 0.3 above. An all-Claude council may lean slightly strict; the anchors and outlier re-checks are what hold it, and the calibration comparison will show it.
- The owner may lose Opus access after 2026-12-09. Every role must work on Haiku; the Chair A/B in acceptance shows the cost.
- 2010 to 2017 have no tyre or pit data in the timing APIs (§13.2), and that is where the chat reviewers made the most mistakes. Those facts come from research and are marked as such.
- The 15-minute target is a design estimate until the first live run proves it. Per-stage timings are recorded so the slow stage is obvious.
- Startup time per AI call measured about 7 seconds on this machine (with plugins loaded); a flag that skips customisations while keeping the login should cut that, and must be measured.
