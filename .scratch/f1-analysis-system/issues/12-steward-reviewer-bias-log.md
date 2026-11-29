# 12: Steward reviewer, bias log and Stewarding tab

**What to build:** Every penalty, non-penalty and race-control decision that changed a result is checked against precedent by the **Steward reviewer**:
- precedents from the owner's own analysed incidents first (same season first), then from research findings
- the rules and driving guidelines in force at the time
- a procedure check
- a §8 verdict and its effect on ratings

Verdicts feed neutralisation. Each verdict adds a bias log row. The Stewarding tab shows all of it.

See the spec: Agents (Steward reviewer); framework §8.

**Blocked by:** 11

**Status:** resolved

- [ ] Decisions come from race-control messages, FIA documents and research findings.
- [ ] The incident is always rated (ticket 11) before the verdict is read. This order is enforced by the workflow.
- [ ] Precedents: 2–3 comparable incidents, own database first (same season, then nearby seasons), then findings. With fewer than 2: mark "insufficient precedent" and neutralise nothing.
- [ ] The steward panel for each precedent is noted where known.
- [ ] Verdicts and effects:
  - consistent: result stands
  - too harsh: positions lost to the excess penalty are neutralised for the driver
  - too lenient: positions gained from the leniency are neutralised
  - missed: the gain is neutralised and flagged
  - procedurally inconsistent: the effect is neutralised for those affected and flagged
- [ ] The stewarding review is shown alongside the race score but never changes it.
- [ ] Each verdict adds a bias log row with driver, team and nationality. The bias log shows counts only and never states a bias claim by itself.
- [ ] The Stewarding tab shows each decision, its precedents, the verdict, the effect and the bias rows.
- [ ] Edge: a penalty applied after the race (a post-race time penalty) changes the classified result, and neutralisation uses the right before and after results.
- [ ] Edge: a decision later overturned on appeal or review uses the final official outcome. The original is noted.
- [ ] Edge: a "missed" decision has no stewards' document, so it comes from the incident judge's rating plus findings.
- [ ] Edge: a precedent from the owner's database that has since been re-rated uses its published version.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
