# 05: Scoring engine

**What to build:** A pure scoring module that applies the framework maths using the numbers file: starting points, additions inside ranges and caps, deductions, neutralisation, clamping and half-point rounding, the eye test, NR and N/A, weekend weights, and the team and race means. Every score comes with a full breakdown. There is no AI and no I/O.

See the spec: Scoring; framework §1, §5, §6, §7, §9, §11.

**Blocked by:** 01

**Status:** resolved

- [ ] Starting points:
  - win: 8, cap 10
  - expected win: 7.5
  - beat Expected: 7.5, cap 10
  - matched Expected: 6.5, cap 8
  - below Expected, by gap: 1–2 positions → 5, 3–4 → 4.5, 5–6 → 4, 7+ → 3.5, all capped at 6.5
- [ ] Inherited win: starts at 8. Additions are allowed only if the "matched the leaders' pace" flag is set.
- [ ] On-course result rule:
  - a self-inflicted loss starts from the on-course result and takes one deduction
  - an uncontrollable loss starts from the on-course result with no deduction
  - a test proves a mistake is never counted twice
- [ ] Additions:
  - each must sit inside its range; out-of-range input is rejected, never silently clipped
  - beat Expected is +0.5 per position, up to +1.5
  - the total stops at the cap
- [ ] Deduction = impact value (inside its band) × fault share (in 10% steps) × stakes (1.0–1.25) × (1 − allowance).
  - the combined allowance is capped at 0.5
  - fault shares across the parties must add up to 100%
- [ ] Teammate incident deductions include the cost to the team.
- [ ] Rounding order: clamp to 1–10, then round to the nearest 0.5, then apply the eye test (±1 max, may pass the cap), then clamp again.
  - tie rule: x.25 rounds to x.5, x.75 rounds to x+1
- [ ] Qualifying: grid slot vs the one-lap Expected range, with pole as the win row. The sprint uses the race rows.
- [ ] NR and N/A are distinct from 0 and from each other.
- [ ] Weekend score:
  - normal weekend: race 70%, qualifying 30%
  - sprint weekend: race 60%, qualifying 25%, sprint 15%
  - N/A and NR sessions drop out and the rest are scaled back up
  - if every session is N/A or NR, the weekend is NR
- [ ] Team score: weighted mean, with equal weights and car fit at half weight.
  - pit stops are scored against the era median
  - reliability counts a customer power-unit failure at half weight
- [ ] Race score: equal-weight mean. Team and race scores both round to 0.5.
- [ ] Mechanical DNF: rated only if at least 25% of the distance was run, otherwise NR.
- [ ] Lap-1 retirement: not at fault → NR. Partly at fault → rated, with the deduction for their share.
- [ ] Stakes handle double-points races (Abu Dhabi 2014) and the fastest-lap point era (2019–2024).
- [ ] Every result includes a breakdown:
  - the starting point
  - each addition: range, value, reason reference
  - each deduction, with its factors
  - neutralisations
  - the eye test
  - overrides
- [ ] Unit tests cover every point above, including the boundaries: a gap of exactly 2 or 3, an allowance of exactly 0.5, a score of exactly 10 before the eye test.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
