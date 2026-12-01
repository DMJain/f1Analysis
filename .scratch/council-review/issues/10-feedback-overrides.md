# 10: Feedback, overrides and headline edits on the new breakdown

**What to build:** The owner's existing review actions work on council-made scores. Feedback on one driver or team reruns only that subject's council scores and Chair verdict, with the note as owner input, as a new version. Overrides, the eye test, text edits and calibration notes carry forward as before, and the headline is editable. Spec: "Feedback", stories 63, 83–85.

**Blocked by:** 08

**Status:** ready-for-agent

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
