# 14: Team judge and Teams tab

**What to build:** Every team is rated per race.
- **Pit stops** and **reliability** are scored by code.
- The **Team judge** scores the judgment categories 1–10 from evidence: strategy, race operations, car fit and upgrades, driver management.
- Code takes the weighted mean.

The Writer adds a team paragraph and a one-liner. The owner sees the Teams tab.

See the spec: Scoring (team), Agents (Team judge); framework §6.

**Blocked by:** 10

**Status:** resolved

- [ ] Pit stops are scored against that era's median, from the season's earlier rounds and history. Slow stops are logged with the time lost.
- [ ] Reliability is scored from failures the team controls. A customer power-unit failure counts half.
- [ ] Team errors neutralised for drivers (ticket 10) are counted in full against the team.
- [ ] The Team judge scores strategy (process, not outcome, on the information known at the time), race operations, car fit and upgrades, and driver management (team orders clear and fair, equal machinery), each with notes and citations.
- [ ] The team score is the weighted mean from the numbers file, rounded to 0.5.
- [ ] The Teams tab shows category scores, the team score, the one-liner and an expandable breakdown.
- [ ] Edge: a double DNF from separate causes. Each failure is assessed for team control separately.
- [ ] Edge: in 2010 there's no pit data, so the pit-stop category is N/A or researched and the mean is reweighted.
- [ ] Edge: a team running one car in a session (substitute or DNS) is still rated, and the one-car context is noted.
- [ ] Edge: unequal parts between teammates are noted under driver management.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
