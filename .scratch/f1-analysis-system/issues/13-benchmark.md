# 13: Benchmark and Benchmark tab

**What to build:** The **Benchmark** agent produces the framework's "what should have happened":
- the Ceiling as a position range for every driver and team
- the ideal decisions: tyre calls, stop laps, when to attack or yield, when to save tyres
- where the real driver or team diverged, and what it cost

It uses only information knowable at each moment. The Ceiling feeds scoring: the "at Ceiling" condition for a win to reach 10, missed opportunities, and the 9.5/10 meanings. The owner sees it in the Benchmark tab.

See the spec: Agents (Benchmark); framework §3, §9.

**Blocked by:** 10

**Status:** resolved

- [ ] The Benchmark respects the §3 limits: information, physical, car, tyres and energy, rules, racing (§4.2 overtaking difficulty), and probability.
- [ ] No hindsight: the input for each decision point contains only data up to that lap. The test inspects the prompt slices.
- [ ] Output per driver: a Ceiling range, ideal decisions with laps, divergences with their cost in positions or time. The same per team, for strategy and operations.
- [ ] The Ceiling feeds scoring and the missed-opportunity check (ticket 11's pending items are resolved).
- [ ] The Benchmark tab shows Ceiling against actual result, the ideal decisions, and the divergences.
- [ ] Edge: a gamble that worked and a gamble that failed are both judged on their expected value at the time, not on the outcome.
- [ ] Edge: a changing-weather call is judged on the radar and the information available on that lap.
- [ ] Edge: a car with damage has its Ceiling set for the damaged car, not the healthy one.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
