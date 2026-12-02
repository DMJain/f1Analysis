# 10: Feedback, overrides and headline edits on the new breakdown

**What to build:** The owner's existing review actions work on council-made scores. Feedback on one driver or team reruns only that subject's council scores and Chair verdict, with the note as owner input, as a new version. Overrides, the eye test, text edits and calibration notes carry forward as before, and the headline is editable. Spec: "Feedback", stories 63, 83–85.

**Blocked by:** 08

**Status:** resolved

- [ ] Feedback on a subject creates a new version: data sheet, research and packs copied; the five members rescore that subject only (with the owner's note); aggregation and the Chair rerun for it; the Writer and checks rerun for the round's texts; other subjects copied unchanged.
- [ ] Feedback marked as a fact goes to research as a hint to check, as before; it changes a score only if backed.
- [ ] Calibration notes are added to the council and Chair prompts where they match (agent, circuit, team, driver), and each run records which notes it used.
- [ ] Overrides, the eye test (owner only, ±1) and text edits, including the headline, are kept next to the original and carried to new versions with the existing check notes.
- [ ] Tests through the run seam with the fake AI CLI:
  - feedback on one driver reruns only that subject's council calls (asserted on the fake CLI's call log) and the Chair
  - other drivers' scores unchanged
  - an override carried to the new version
  - a headline edit kept and published
  - a calibration note reaching the council prompt

## Comments

- 2026-12-02 (implementer, owner away; decisions made conservatively):
  - **What a feedback re-run rescores.** The subjects named by the feedback that created this version (non-fact, `feedback.run_id == run`), as `ctx.focus` (driver id, `team:<id>`, `race`). Feedback from earlier versions in the chain is already baked into the parent's copied outputs, so it doesn't widen the focus; it still reaches the calls when they judge its subject (`feedback.behind` now checks the call's `drivers`/`teams`).
  - **How.** The council, outlier_recheck and chair stages get `{focus, parent: <parent's saved output of that stage>}` in their params (`ctx.focused(stage)`), so the hash covers them. Council calls score only the focus subject (all five members); `council.merge` puts the new entries into the parent's answers. The re-check runs only for focus rows; the parent's re-checks for other subjects are reapplied, so their rows come out identical. `chair.merge` replaces only the focus rows/verdicts. Save (and the Writer/checks of ticket 09, which read these outputs) re-run normally.
  - **The race is always answered by a council call** (council.score's schema needs it); on a driver or team feedback the new race answer is discarded and the parent's kept. Likewise team feedback needs the Chair's round call (teams live there), but only the team's verdict is taken: the race, stewarding, Benchmark, missed and headline stay the parent's. Race feedback takes all of those new.
  - A member that fails in the subset call but scored in the parent keeps its other subjects; the failure is logged against the focus subject. `council_review.json` in a feedback version's folder holds only the focus rows (the Chair's own input).
  - The Chair's drivers call (subject `drivers`) gets owner feedback on its drivers; its round call gets team and race feedback. Calibration notes: `feedback.matches` now also matches a team-scoped note on a call whose `teams` include the team (council and Chair round calls); driver notes already matched via `drivers`. Notes used are recorded per run as before (`runs.calibration_notes`).
  - shortcut: a partial (non-feedback) re-run whose parent is a feedback version hashes the council stage without `focus/parent`, so its council redoes all subjects rather than reusing the parent's merged output. Correct, just slower; partial re-runs of a driver already redo the council.
  - **Headline edit**: `POST /runs/{id}/actions` with `{kind: race, subject: race, session: race, action: edit, field: headline, value}` (non-empty; race row only). Stored in `overrides` like any edit (old = the Chair's headline), applied to `runs.headline` by `review.refresh`, then `season_dossier.record_round`. Carried to new versions by `review.finish` with the usual check note. Publish now exports `headline` (from `runs.headline`) in `rounds/<s>-<r>.json`; ticket 13 extends the rest of the export. Schema version unchanged (an added key; older runs export `null`).
  - Eye test left as it was (±0.5 or ±1, framework `eye_test`), owner-only by being an API action.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
