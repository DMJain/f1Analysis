# 07: Full council and aggregation

**What to build:** Five council members (Analyst, Racer, Engineer, Fan, Bias auditor) score the whole round independently and blind to each other, in parallel. Code takes the median, keeps the spread, and sends outliers back for a blind re-check. Spec: "Council output", "Aggregation", stories 35–45, 52–55; framework §1, §9, §9.1, §11; ADR 0004.

**Blocked by:** 04, 06

**Status:** resolved

- [ ] Each member is the council role with its lens added to its instructions as which evidence it weighs more, never as an attitude; no member is told to disagree. The Fan brings season context and history from the season dossier; the Bias auditor applies the name-swap test and checks halo, result, nationality and narrative bias.
- [ ] Every member reads the evidence packs, the data sheet and ledgers in full, the anchors (§9.1) and the framework sections (§1, §2.4, §5, §6, §7, §9, §11), and may search the round folder with file tools. No web.
- [ ] Output per member, schema-checked:
  - a ranking of the grid by how well each driver used their car
  - per driver: qualifying, sprint (sprint weekends only), race and weekend scores (half points, or NR with the §11 reason), car potential, on-course result, luck removed, mistakes with fault share, occasion if used with its reason, 2–3 evidence points citing IDs, a draft "why"
  - per team: score, category notes (§6), evidence, draft "why"
  - the race: score, category notes (§7), integrity flag
- [ ] Code checks each member's output against rules it can check:
  - NR only where §11 allows (green-flag laps, did not start, at fault)
  - occasion within ±0.5 and named
  - evidence IDs exist
  - a driver ranked above their teammate isn't scored below them without a note

  Violations go back once; what still fails is that member's score dropped for that subject.
- [ ] Aggregation per score: median of the members who scored it, minimum, maximum and each member's score. A member more than 1.5 from the median (threshold in the numbers file) re-checks all its outliers in one call, seeing the data sheet and its own reasoning but no other score; the median is recomputed.
- [ ] A member failing twice is dropped for the round with a note; fewer than 3 successful members fails the run at the council stage, resumable.
- [ ] Budget: council 3 minutes, re-check 1 minute.
- [ ] Tests through the run seam with the fake AI CLI:
  - medians and spreads for an odd and an even number of members
  - an outlier re-checked and moved
  - a member dropped after two failures
  - two members failing, which fails the run
  - an NR given for a research gap, rejected
  - occasion of +1, rejected
  - a sprint weekend scored per session
  - an innocent lap-1 DNF (race NR, weekend judged on qualifying)
  - members never receive each other's scores (asserted on the prompts the fake CLI received)

## Comments

Implemented on branch ticket-07-council. Decisions (owner away):
- **"Two members failing fails the run"**: the spec's rule is "fewer than three successful members fails". With five members two failures leave three, so the tests cover both sides: two failing members still finish (3 left), three failing fail the run at the council stage (resumable; members that succeeded are reused on resume). `council.min_members: 3` is in framework.yaml.
- **Failing twice**: a CLI failure (CallFailed) is retried once; an InvalidOutput already means two rejected answers (the runner retries schema/structure once), so the member is dropped. Structure errors (a driver, team or ranking missing, an NR cell without its reason) go through the runner; the rule checks (§11 NR, occasion, evidence IDs, teammate note) are code checks with one send-back, then the subject is dropped for that member.
- **NR reasons** are an enum: `did_not_start` or `few_green_flag_laps` (the §11 cases code can check). few_green_flag_laps needs green-flag share under `mechanical_dnf_min_distance` (0.25, already in the numbers file) and no fault share > 0 in the incident ledger; never allowed for qualifying. did_not_start needs the session's classification to show it (or no lap time in qualifying, or no classification row). The weekend is NR only when every session is NR. "No readable pace" (§11) is not offered: code can't check it.
- **Occasion** is per driver, bound `council.occasion_max` (0.5), non-zero and named; not schema-bounded so a violation is a rule send-back, not a member failure.
- **Median** is the plain median (an even count gives the mean of the middle two, e.g. 7.75): not rounded to half points; the Chair (ticket 08) sets the final half-point score. Status is NR when more members gave NR than a score.
- **Outliers**: strictly more than `council.outlier_distance` (1.5) from the first median. The re-check input has the member's own score and its own reasoning (its driver/team/race entry) and the data sheet file; no median, no direction, no other score. An unanswered flagged score is kept (logged); a failed re-check call keeps the member's scores. One re-check round only.
- **Big split**: `spread >= council.big_split` (1.5) sets `split: true`. `council.chair_bound: 0.5` is in framework.yaml for ticket 08.
- **Blindness and the round folder**: the council and outlier_recheck stage outputs are NOT written to the round folder (new `Stage(folder=False)`), so no member reading files can find another's scores. The Chair stage should write what it needs (anonymised) itself.
- **Why before the Chair**: each rating's one_liner is the why of the member closest to the median (an NR row: a member who gave NR); `breakdown.why_from` names it.
- **Teams and the race** are now saved as ratings (team: subject = team id, session "race"; race: subject "race", session "race"), so /runs/{id}/teams and /race return them; the race story stays empty until the Writer.
- The voice guide (`voice.md`) and the active calibration notes (`calibration_notes.json`) are copied into the round folder by the council stage.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
