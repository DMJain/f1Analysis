# 12: Admin frontend for the council review

**What to build:** The admin's round review, run monitor, compare and settings show the new pipeline in full, so the owner can review a round in one pass and see why every score landed where it did. Follow the existing design system (DESIGN.md and its sidecar, the shared UI package) and the existing screens; no new visual language. Spec: stories 2, 45, 51, 78, 81–82, 87.

**Blocked by:** 09, 10, 11

**Status:** resolved

- [ ] Round review opens with the headline (editable) and the race's integrity flag when set.
- [ ] Each score shows the final score, its "why", and the council: each member's score by lens, median, spread, the outlier re-check if any, and the Chair's bound flag. Splits of 1.5 or more are highlighted.
- [ ] Opening a score shows its breakdown (car potential, on-course result, luck removed, mistakes with fault share, occasion) and its evidence: the evidence pack with fact IDs resolved to their facts, ledger entries, claims with tier and source links, quoted passages, and gaps.
- [ ] Tabs or sections for the data sheet, the incident and luck ledgers, the season and weekend dossiers with sources, stewarding, Benchmark, the written outputs (story, script, article, evidence file), the number-check summary and wording flags.
- [ ] Run monitor: stages with live elapsed time against budget, per-stage retry, the season-dossier wait.
- [ ] Compare: two runs of a round side by side, including runs with different Chair models; shows score differences and the calibration report for each.
- [ ] Settings: the roles from the config with model, command and health status.
- [ ] Older runs made by the removed pipeline still open, showing what they have.
- [ ] Tests:
  - the existing admin test approach for pages (render with recorded API data)
  - a round with a split, a clamp flag, a gap in a pack, an integrity flag and an old-format run
  - a keyboard and screen-reader pass on the new score detail

## Comments

- 2026-12-02: Implemented on branch `ticket-12-admin`. Decisions (owner away):
  - Page tests: vitest + Testing Library + jsdom in admin (`pnpm --filter admin test` = `tsc --noEmit && vitest run`). Server components are awaited and mounted with recorded pipeline answers served by a fetch stub (`admin/test/setup.tsx`). Fixtures in `admin/test/fixtures/` are recorded from a full fake-AI run by `RECORD_ADMIN_FIXTURES=1 uv run pytest tests/test_admin_fixtures.py` (skipped otherwise): run 1 has a 2.5-point split (Sargeant), a clamped Chair score (Verstappen), a pack with a fact, ledger entry, claim, quote and gaps, and a race integrity flag; run 2 re-runs the Chair on another model for Compare. `old-run.json` (removed-pipeline run) and the calibration reports in the Compare test are written by hand: the recorded round isn't a calibration race, and the old pipeline can't run any more. `/settings/health` is also hand-written (it runs real CLIs, which tests forbid).
  - Keyboard pass: evidence questions are native `<details>`; the test checks the summary is focusable and toggles, but jsdom doesn't emulate Enter/Space activation of a summary, so that part relies on the browser.
  - New read-only pipeline data: `GET /runs/{id}/research` (season dossier copy, weekend research with ledgers, evidence packs; 404 for older runs); `GET /settings/roles` adds each role's last health check (`health: {ok, at, error}` from `llm_calls`, null if never checked).
  - Splits are marked on the score plate ("split" label and ", council split" in its accessible name) and in the council table's Spread row. Council lenses are short labels copied from `council.MEMBERS` (admin has no endpoint for them).
  - Tabs show only when the run has the data: council-review runs get Ledgers, Dossiers, Writing, Checks and the Chair's Stewarding/Benchmark; Audit and Events show only for older runs (or if the Auditor has issues). Older runs keep their old breakdown and tabs.
  - Per-stage retry: a failed stage's row has Retry, which resumes the run (the engine reruns only the failed stage). Re-running any stage of a finished run is "Re-run one stage" in the round review (a new version), as before.
  - Script and article (Markdown) are shown as written, not rendered: no Markdown library added.
  - Visual check done against a mock pipeline serving the fixtures (`next dev` + the built-in browser): round review with split, clamp, evidence pack, ledgers, writing, compare, settings and an old run render. The live monitor with a running stage was checked only in tests.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
