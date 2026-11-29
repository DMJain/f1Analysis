# 11: Pass classifier and Incident judge

**What to build:**
- The **Pass classifier** classifies every computed position change per §4.2. It sees driver ids, not names, as the name-swap test.
- The **Incident judge** rates each incident (fault split, impact value inside its band, verified allowances, stakes) *without* seeing the stewards' verdict.

Racecraft credit and mistake deductions now come from these two agents.

See the spec: Agents; framework §4.2, §5.

**Blocked by:** 10

**Status:** resolved

- [ ] Pass classes:
  - merit pass: full credit
  - big tyre or pace offset: partial credit
  - easy-DRS pass: partial credit
  - pit cycle, team order or gifted by a rival's mistake: no credit
  - lap 1: goes to Start & lap 1
- [ ] Classification takes into account track overtaking difficulty, straight-line speed, DRS trains, dirty air by era, allied cars ahead, and tyre and pace differences.
- [ ] Missed opportunities are recorded only where the Benchmark could clearly have made the move. They are marked pending until ticket 13 supplies the Benchmark.
- [ ] Battle management is measured as time lost per lap during the battle compared with pace before and after.
- [ ] The Pass classifier's input contains no driver names. The test inspects the prompt.
- [ ] Incident judge output: the parties, fault shares in 10% steps adding up to 100, impact band and value, each allowance condition with its verification evidence, and the stakes multiplier.
- [ ] The Incident judge's input never contains the stewards' verdict or penalty. The test inspects the prompt.
- [ ] Deductions feed into scoring. Racecraft additions use the classified passes.
- [ ] Edge: a multi-car incident with fault split across three or more parties.
- [ ] Edge: a chain effect. If A's error provokes B's, A takes the larger share and B keeps a share.
- [ ] Edge: in a teammate collision, both drivers' deductions include the cost to the team.
- [ ] Edge: a position swap from team orders earns no credit. An ignored order is flagged.
- [ ] Edge: a solo spin is 100% on the driver.
- [ ] Edge: an allowance that is claimed but not verified is not applied.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
