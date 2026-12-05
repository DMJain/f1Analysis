# Lean pipeline: the same ratings for about a quarter of the plan limit

Status: ready-for-agent

## Problem Statement

I run analysis runs on my Claude subscription, and one round costs so much of the plan limit that I can't get through a season. A full round costs about $30 at API-equivalent prices, so a 19-round season is about $600, roughly a whole week's limit. I want to run one or two seasons without losing the accuracy and the depth of data I have now.

Where it goes (2010 rounds, measured from the call log): the council (5 members, about 30 to 50 calls), the Chair on Opus (each driver call is sent every subject's council reasoning), the outlier re-check and the Judge with the Chair's reply, then the story editor and a draft-critique-rewrite Writer. Most calls also pay a 1-hour cache write that is rarely read again.

Replaying saved runs showed that the debate, the Judge and the Chair barely move scores, and that accuracy came from the better inputs (research in batches, the fact verifier, the digest, milestones), which the council's first answers already show.

## Solution

Keep the facts and research exactly as they are. Make scoring and writing smaller.

- **Scoring:** three council members (Analyst, Bias auditor, Fan) and the Chair, all on Sonnet. No outlier re-check or debate, no Judge, no Chair reply. Bigger driver groups, compact input, and the Chair only sees what it is judging.
- **Writing:** code builds the Writer's brief from the Chair's structured verdicts, standings and milestones. The story editor and audience research go. The Writer makes one pass.
- **Everything:** short-lived prompt caching.

Expected, per round: scoring from about $21 to $24 down to about $4, writing from about $4 to about $1 (estimate), research unchanged at about $3. About $8 a round and $150 a season, which is a season in about two to three 5-hour windows.

It ships in two phases. Phase 1 is scoring. Phase 2 is writing, and starts only after Phase 1 passes its live check.

## User Stories

### Cost and throughput
1. As the owner, I want a round to cost about $8 or less at API-equivalent prices, so that a season fits in a few 5-hour windows.
2. As the owner, I want to see each run's cost per stage and in total, so that I can tell whether a change really saved anything.
3. As the owner, I want short-lived prompt caching on every AI call, so that I don't pay a premium to cache text that is not read again.
4. As the owner, I want to queue a batch of rounds and trust the cost per round to be stable, so that I can plan a season around my limit.
5. As the owner, I want a round that hits the usage limit to pause and resume without redoing finished calls, so that nothing is paid for twice.

### Scoring
6. As the owner, I want three council members (Analyst, Bias auditor, Fan) to score each round blind, so that I keep more than one point of view at a lower cost.
7. As the owner, I want the council's member list to be a setting, so that I can go back to five members without a code change.
8. As the owner, I want a run to survive one member failing (minimum two of three), so that one bad call doesn't fail the round.
9. As the owner, I want drivers scored in groups of up to eight (six on a sprint weekend), whole teams together, so that shared context is sent fewer times and teammates are still compared side by side.
10. As the owner, I want the group sizes to be settings, so that I can shrink them if calls run over their time budget.
11. As the owner, I want the median of the members to remain the council's score and the spread to be kept, so that council splits are still visible.
12. As the owner, I want the outlier re-check, the debate and the Judge off, so that I stop paying for steps that did not move scores.
13. As the owner, I want the debate and the Judge to be switches, so that I can turn them back on if accuracy drops.
14. As the owner, I want the Chair on Sonnet, so that final scores and reasons cost half as much per token as on Opus.
15. As the owner, I want each Chair driver call to receive only its own drivers' council scores and reasoning, so that its input is a fraction of today's.
16. As the owner, I want the Chair's team, race and stewarding call to receive only team and race council work, so that it isn't sent every driver's reasoning.
17. As the owner, I want the Chair to keep its bounds (the council's range, the data guards, fact IDs), so that a smaller council can't drift a settled score.
18. As the owner, I want the Chair's output to keep its current fields, so that the review screens, publishing and the site keep working.
19. As the owner, I want input data sent compactly, so that I don't pay for indentation.
20. As the owner, I want the round folder files to stay one entry per line, so that I can still read them and roles with file tools can still search them.

### Writing (Phase 2)
21. As the owner, I want code to build the writing brief from the Chair's verdicts, so that no AI call is spent collecting what is already structured.
22. As the owner, I want the brief to hold finishing order, scores, teammate comparisons, scores far from the result, incidents with fault, the biggest luck swings, championship stakes and milestones, so that the Writer has the story material in one place.
23. As the owner, I want code to rank storyline candidates by fixed rules, each with its drivers' verdicts and fact IDs, so that the Writer starts from the strongest material.
24. As the owner, I want the Writer to choose up to five storylines from the candidates and return them in the same shape as today, so that the video script grouping and the admin editing keep working.
25. As the owner, I want every driver to appear exactly once, in a storyline or in the one-line list, so that nobody is dropped.
26. As the owner, I want the Writer to write the race story, article, video lines and shorts in one call with fixed fields and my voice guide in its input, so that it doesn't spend turns opening files.
27. As the owner, I want code to assemble the Markdown article and video script and insert the score tables, so that formatting costs no tokens.
28. As the owner, I want the number and name checks to run on the new writing as before, so that it still adds no facts.
29. As the owner, I want to compare the old and new writing for the same round side by side before the old Writer is removed, so that I decide on quality, not on cost.
30. As the owner, I want to keep the old writing path selectable until I accept the new one, so that I can fall back.

### Existing runs and workflows
31. As the owner, I want runs made before this change to open, compare and publish as before, so that I lose no work.
32. As the owner, I want a partial re-run of a run made before this change to work, so that old outputs for removed stages don't break it.
33. As the owner, I want a feedback re-run of one driver, team or the race to work without the debate stage, so that my notes still change that judgment only.
34. As the owner, I want a new run to record the member list, switches and models it used, so that I can tell which design produced a score.
35. As the owner, I want the admin's run progress to show only the stages that run, so that it doesn't look stuck on a removed step.
36. As the owner, I want a clear warning if the numbers file changed, so that I confirm it is in sync in Settings.

### Trust
37. As the owner, I want a calibration comparison on live rounds before I queue a season, so that I know accuracy held.
38. As the owner, I want to read one full round's reasons, paragraphs, team and race verdicts, so that I judge the quality that numbers don't show.
39. As the owner, I want to note the plan meter before and after one round, so that I know how much of a window a season will take.

## Implementation Decisions

### Phase 1: scoring
- The council's member list, driver group size and sprint group size move to the numbers file's council settings. Defaults: Analyst, Bias auditor, Fan; 8; 6. Minimum successful members: 2.
- Two switches in the same settings, both off by default: debate (outlier re-check) and Judge (including the Chair's reply). With debate off, the stage's result is the code aggregation of the members' first scores in the same shape as today, with no re-checks, so later stages read it unchanged.
- The Chair's role moves to Sonnet in the AI roles file. Council members stay on Sonnet.
- Chair input is scoped by what the call judges: a driver call gets its drivers' score rows and reasoning; the team and race call gets team and race rows and reasoning.
- Input JSON in prompts is serialised without indentation. The round folder format does not change.
- Every claude command in the AI roles file sets the 5-minute cache setting (`FORCE_PROMPT_CACHING_5M=1`) through the role's environment. Verified on CLI 2.1.330. It is not in the official docs, so the cost report is how we notice if it stops working; `DISABLE_PROMPT_CACHING` is the fallback.
- Research, verifier, evidence, digest, data sheet, data guards and checks are unchanged.

### Phase 2: writing
- A code module builds the writing brief from the Chair's output, the data sheet with research facts, the ledgers, standings stakes and milestones. It replaces the story editor's AI call and the audience research call. It makes no AI call.
- The brief carries ranked storyline candidates. The ranking rules are fixed and deterministic: championship stakes and milestones first, then incidents with fault, large grid-to-finish or score-to-result gaps, and large luck swings.
- The Writer is one call whose schema returns up to five storylines (title, drivers, teams, wanted, obstacle, outcome, why it mattered), one sentence for every other driver, the race story, what should have happened, what was missed, the article and the shorts. The existing rules on lengths and voice apply.
- Code assembles the Markdown documents from those fields, in the formats the admin edits and publishes today.
- A setting selects the old or the new writing path until the owner accepts the new one. Removing the old path is a follow-up.

### Compatibility
- Stored runs keep their step outputs. Screens and exports tolerate the presence or absence of re-checks, Judge objections, story editor output and audience claims.
- A partial or feedback re-run of an older run must not require outputs from a stage that no longer calls AI.
- A run records its member list and switches with the roles it already records.
- Changing the numbers file raises the existing "framework changed" warning; the owner confirms it.

### Documentation
- A new ADR records this design, amending 0004 and 0005, with the measured evidence below.
- The glossary is updated: Council, Council member, Outlier re-check, Chair, Writer, Stage. Its text still says there is no debate round, which is already out of date.

## Testing Decisions

- One seam for automated tests: the pipeline API with the fake AI CLI and recorded data, running whole rounds. No new seam. Agreed with the owner.
- Good tests assert what the owner can observe: the run's status, stages, ratings, written documents, and the calls the fake CLI received (how many, which role and model, what they were sent). They don't assert internal functions.
- Cover: three members and their calls; one member failing still finishes and two failing fails the run; no re-check or Judge calls when off, and both come back when on; a Chair driver call holds no other driver's reasoning; sprint group size; prompts are compact; roles carry the cache setting; a feedback re-run and a partial re-run, including of a run stored in the old shape; in Phase 2, no story editor or audience calls, one Writer call, every driver exactly once, and the documents and checks as before.
- Prior art: the staged run, council, Chair, weekend debate, Writer, review actions and AI roles tests.
- Live acceptance, not part of the test suite, run by hand and spending quota:
  - Phase 1: at least two calibration rounds, one of them a sprint weekend. Pass: driver scores within 1 point of the reference median at least 95% on each round; mean absolute error no more than 0.05 above the current design on the same round; no stage over budget.
  - Team and race ratings and the verdicts have not been tested at all; report their calibration and have the owner read them.
  - Cost: scoring about $4.50 or less per round. Record the plan meter before and after one full round.
  - Phase 2: the owner compares old and new writing for the same round and accepts or rejects it. Writing cost about $1 or less.

## Out of Scope

- Scoring on Haiku. Tested on stored rounds: one or three Haiku members scored 85% to 97% within 1 point.
- A single council member. Cheaper (about $5 a round) but not chosen.
- Replacing AI web research with scripted page fetches, or cutting research calls.
- Trimming the shared race notes and claims to each group's drivers. Possible later saving, to be tested for accuracy first.
- Running the Writer only on publish.
- New data sources, a database rewrite, formula-based baseline ratings, the API or Batch.
- Licensing of data sources for monetised use. Raised by a third-party document, not verified.

## Further Notes

### Evidence (2026-12-05)
Replayed stored research and evidence with live calls, one run per round, three members, no debate or Judge, compact input, driver groups of 8 and 6, 5-minute cache:

| | Bahrain 2010 current | Bahrain 2010 lean | São Paulo 2021 current | São Paulo 2021 lean |
|---|---|---|---|---|
| Driver scores within 1 point | 97.1% | 97.1% | 100% | 96.7% |
| Mean absolute error | 0.41 | 0.44 | 0.40 | 0.44 |
| Council calls, cost | 35, $10.13 | 12, $3.02 | 50, $10.88 | 12, $2.43 |
| Chair cost (lean: driver calls only) | $10.02 | $0.82 | $8.12 | $0.86 |

No driver score differed from the current design by more than half a point. The lean Chair prompts were also scoped to their drivers. The team, race and stewarding call was not run; its $0.50 is an estimate.

### Limits of the evidence
- The calibration reference is the median of other AI models, not ground truth, and re-running the same round already moves some scores by more than a point.
- Two rounds, once each. Costs are API-equivalent; how the plan meter counts them is inferred from one rough reading.
- Sonnet calls took about 60 seconds each in the test, in parallel.

### Related uncommitted work
The working tree already holds two research fixes (keep an incomplete first answer when the retry is invalid; retry a timed-out research call once). Commit them separately before starting.
