# 07: Compute: pace model, Expected and race facts

**What to build:** The compute step turns the round bundle into every number the framework lets data decide. The owner sees them in a Data panel on the round review.

See the spec: Computed by code; framework §2.1, §2.3, §4.2, §6, §7.

**Blocked by:** 04

**Status:** resolved

- [ ] The context card base:
  - era and regulations, from the season
  - car pace rank
  - rookie and substitute flags
  - grid penalty (grid vs qualifying position)
  - weather and safety-car flags, where data exists
  - stakes: standings before the race, and that year's points system
- [ ] The pace model:
  - qualifying gap to pole and to the teammate, per session
  - race long-run pace: the median clean-air lap per compound, fuel-corrected (default 0.03 s/kg with an estimate of the track's fuel load), plus tyre age and track evolution
  - practice long runs
  - speed trap vs sector times
  - tyre degradation
  - teammate deltas
- [ ] Clean air means more than 2 s behind the car ahead. Safety car and VSC laps, in-laps, out-laps and lap 1 are left out of pace.
- [ ] Car pace comes from both drivers (the faster of the two per session) plus the car's season form, never from one driver alone.
- [ ] Setup bias flag: qualifying-biased, race-biased or balanced.
- [ ] Expected is a position range: one for the race (leaning on race pace) and one for qualifying (leaning on one-lap pace).
- [ ] Every position change between laps is listed with its context: tyre age and compound difference, pace difference, DRS eligibility, pit cycle, lap 1.
- [ ] Pit stops compared with the era median (from the season's earlier rounds), with the time lost on each stop.
- [ ] Track overtaking difficulty, from historical position changes at that circuit in that era. Provisional if there are fewer than 5 past races.
- [ ] Pre-race expectation: grid 50%, practice long-run rank 25% (when available), average finish over the last 5 races 25%. Missing parts are reweighted.
- [ ] A Data panel in the round review shows all of these numbers.
- [ ] Edge: one driver of a team retires on lap 1. Car pace then uses the other driver plus season form, and is flagged.
- [ ] Edge: a wet or mixed race uses compound-aware pace, with intermediates and wets kept separate. With too few clean laps, that signal is unknown.
- [ ] Edge: pre-2018 there are lap times only, with no compounds, so signals that depend on stints stay unknown until research fills them in.
- [ ] Edge: position-change detection handles lapped cars (unlapping isn't a pass) and pit-lane starts (Expected comes from pace, not the grid slot).
- [ ] Edge: on a new circuit (e.g. Las Vegas 2023), track difficulty is provisional and the era fallback is stated.
- [ ] Edge: a red-flag restart splits the race into segments for the pace calculation.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
