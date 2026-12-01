# 07: Full council and aggregation

**What to build:** Five council members (Analyst, Racer, Engineer, Fan, Bias auditor) score the whole round independently and blind to each other, in parallel. Code takes the median, keeps the spread, and sends outliers back for a blind re-check. Spec: "Council output", "Aggregation", stories 35–45, 52–55; framework §1, §9, §9.1, §11; ADR 0004.

**Blocked by:** 04, 06

**Status:** ready-for-agent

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
