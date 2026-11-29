# 15: Race judge, race story and full voice

**What to build:**
- The **Race judge** scores the §7 categories 1–10. Unpredictability uses the computed pre-race expectation. Code takes the mean.
- The **Writer** produces the full set of writing in the owner's voice:
  - one-liners for every score
  - a paragraph per driver and per team telling how the weekend went for them
  - the "story of the race" narrative

The owner sees the Race tab with scores and the story.

See the spec: Agents (Race judge, Writer), Voice; framework §7.

**Blocked by:** 12, 13, 14

**Status:** resolved

- [ ] The race categories are fight for the win, battles through the field (merit passes, normalised by era, since DRS from 2011 inflates counts), unpredictability, strategic intrigue, stakes and significance.
- [ ] Chaos counts only when it produced genuine racing.
- [ ] The race score is the equal-weight mean, rounded to 0.5. The stewarding review is shown beside it but doesn't change it.
- [ ] The Writer follows the voice rules: casual, spoken, tells how it went, filler words removed. Lengths: one sentence per one-liner, 3–6 sentences per paragraph, a race story about the length of the sample.
- [ ] Every claim in the writing traces to a cited fact, number or judgment. A test checks that every sentence's citations resolve.
- [ ] The Race tab shows category scores, the race score and the story.
- [ ] Edge: a red-flagged or shortened race (e.g. Spa 2021). What was run is rated and the reduced points are noted.
- [ ] Edge: a race run almost entirely behind the safety car scores low on battles, and the story says why.
- [ ] Edge: a season decider (e.g. Abu Dhabi 2021) gets its stakes and significance from computed standings.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
