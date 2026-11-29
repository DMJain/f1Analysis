# 20: Export script and season view

**What to build:**
- **Export script:** a button on a reviewed round that writes a Markdown video script. It contains the race story, the Benchmark "what should have happened", driver one-liners in finishing order, team one-liners, and the stewarding verdicts.
- **Season view:** in the admin Calendar and on the site's Season page. Per driver, built from published runs: median weekend score, best 3 weekends, consistency (interquartile range) and pattern flags (the same mistake type 3+ times in a season). There's no single combined number.

See the spec: Admin screens (Export script, Season view), Publish contract; framework §5.2 pattern rule, §11 season rating.

**Blocked by:** 19

**Status:** resolved

- [ ] Export script writes one Markdown file per round, named by season and round, containing the sections above in that order.
- [ ] The export script works on draft and published runs. The file states which version it came from.
- [ ] The season view computes median, best 3, interquartile range and pattern flags from published runs only, and is included in the site export.
- [ ] Mistake types are tagged consistently by the Incident judge so pattern flags can count them.
- [ ] Edge: a season with only 1–2 published rounds shows the view with a "few rounds" note and no consistency figure below 4 rounds.
- [ ] Edge: a driver who changed team mid-season is counted across both teams, with the team per round shown.
- [ ] Edge: NR weekends are left out of the median and consistency, and listed separately.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
