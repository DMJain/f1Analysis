# 17: Review actions: override, eye test, edit, re-run, compare

**What to build:** On the round review, the owner can act on any item:
- **override** a score with a reason
- apply the **eye test**: ±0.5 or ±1 with a reason, allowed to pass the cap
- **edit text** by hand
- **re-run** one driver, one team or one step

Every action is saved without losing anything. Re-runs create a new version that copies all other outputs. The owner can compare any two versions side by side.

See the spec: Admin screens (Round review), Storage (overrides), Workflow (partial re-runs).

**Blocked by:** 15

**Status:** resolved

- [ ] Override: a new value and a required reason. The original is kept, the breakdown shows both, and the weekend, team and season figures that depend on it are recomputed.
- [ ] Eye test: owner only, ±1 max, may pass the cap, reason required, clamped to 1–10.
- [ ] Edit text: changes only that field, records old and new, and triggers no re-run.
- [ ] Re-running one driver, team or step creates a new version with reason "partial re-run". It copies every unaffected output unchanged (the test compares them) and re-runs only that part and what depends on it.
- [ ] Compare versions: scores and reasons side by side, with differences highlighted.
- [ ] Edge: overriding a score on a published run creates a new version that needs publishing again. The published one doesn't change silently.
- [ ] Edge: re-running after the framework fingerprint changed records the new fingerprint and warns that the run now mixes two framework versions.
- [ ] Edge: an override on a score that a later re-run changes. The override carries forward, marked "check: underlying value changed".
- [ ] Edge: the eye test on an NR or N/A score is not allowed.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
