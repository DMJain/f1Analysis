# 18: Feedback re-runs and calibration notes

**What to build:** On any rating, reason or the race story, the owner types plain-English feedback ("Charles was more at fault, he was told to hold position"). Only the agent(s) behind that item re-run, with the note as owner input, and a new version shows what changed.

A "remember for future races" tick turns the note into a **calibration note**. It is scoped to an agent and optionally a circuit, team or driver, and added to future runs. Settings lists calibration notes for editing or switching off. Each run records which notes it used.

See the spec: Feedback and calibration notes.

**Blocked by:** 17

**Status:** resolved

- [ ] Feedback re-runs only the agent(s) behind the item, then re-scores and re-writes what depends on it. The new version has reason "feedback", links to the feedback, and shows a visible diff.
- [ ] Feedback is stored with the rating, shows in its breakdown history, and is never published.
- [ ] "Remember" creates a calibration note with a scope: agent, plus optional circuit, team or driver. The note is shown for confirmation before saving.
- [ ] Calibration notes appear in the prompts of matching future runs. Each run records the ids of the notes used.
- [ ] Settings lists calibration notes with edit and on/off.
- [ ] Calibration notes never appear in the site export.
- [ ] Edge: two active notes contradict each other. Both are shown in Settings with a conflict warning when they share a scope. The newer one wins in prompts, and that is stated.
- [ ] Edge: a note scoped to a circuit with no analysed races yet is kept and applied when that circuit comes up.
- [ ] Edge: feedback that would change a fact (not a judgment) goes to research to verify, like an owner observation. It doesn't just overwrite.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
