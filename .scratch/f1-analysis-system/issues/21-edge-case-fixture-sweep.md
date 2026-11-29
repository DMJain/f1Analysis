# 21: Edge-case fixture sweep

**What to build:** End-to-end, recorded-fixture runs (seam 1: fake transport plus fake AI CLI) for every awkward kind of weekend, proving the whole workflow handles each one correctly from fetch to export. Any bugs these turn up are fixed in this ticket.

See the spec: Scoring (edge cases), Data layer; framework §11.

**Blocked by:** 18, 20

**Status:** resolved

- [ ] 2010 thin-data race (no pit data, Bridgestone tyres, no FastF1): runs to completion with confidence thin, and research fills the gaps.
- [ ] 2021–22 sprint weekend: Friday qualifying is the qualifying rating, the sprint is rated, the sprint sets the grand prix grid, and Expected for the race comes from pace.
- [ ] 2023+ sprint weekend: the shootout folds into the sprint, with weights 60/25/15.
- [ ] Double-points race (Abu Dhabi 2014): stakes and impact reflect it.
- [ ] Red-flagged or shortened race: what was run is rated, with reduced points noted.
- [ ] Lap-1 retirement not at fault: NR for the race, qualifying still rated. Partly at fault: rated with the deduction.
- [ ] Mechanical DNF below 25% distance: NR for the race, team reliability counted.
- [ ] Substitute driver: rated only for sessions driven. The rookie or substitute context is shown, with no grading on a curve.
- [ ] Pit-lane start or parc fermé change: Expected adjusted and the reason noted.
- [ ] Grid penalty: Expected comes from pace, not the grid slot.
- [ ] Fastest-lap point era (2019–2024): stakes include it.
- [ ] Offline mid-run: the fake transport drops the network partway through fetching, the run pauses, and resume finishes it with zero repeated fetches.
- [ ] Usage limit mid-run: the fake CLI returns the limit signal, the queue pauses, and resume finishes it.
- [ ] Every fixture run's export contains only published data.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
