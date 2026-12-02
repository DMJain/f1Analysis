# 04: Season dossier

**What to build:** Before the first round of a season runs, a once-per-season research job builds the season dossier: the pecking order going in, driver moves and debuts, team storylines, regulation changes, points system, and per-team and per-driver season context, each claim with its URLs and tier. After each round finishes, the dossier is extended with that round's headline, podium and key results, so later rounds know the season's story. Spec: stories 11–13, 28–32; framework §10, §15; glossary: Season dossier.

**Blocked by:** 03

**Status:** resolved

- [ ] The season researcher role (Haiku, web search and fetch allowed, parallel subagents allowed) gets the §10 and §15 rules and the blocklist, and returns claims: statement, kind (fact or claim), tier, URLs, subject, date.
- [ ] Code drops every claim whose only sources are on the blocklist (reuse the existing blocklist data), and logs what it dropped. Published ratings, power rankings, verdict pieces and pundit or YouTube reviews never appear.
- [ ] Stored per season; each run copies the dossier as it stood into its round folder.
- [ ] A run whose season has no dossier waits for the job (shown on the run monitor as its own step, not counted in the round's 15 minutes). The job has its own budget (about 5 minutes) and retry.
- [ ] After a run reaches needs_review, the round's headline (blank until ticket 08), podium and key results are added to the season's running list; a re-run replaces that round's entry rather than adding a second.
- [ ] The owner can rebuild a season dossier from the admin; runs already finished keep their copy.
- [ ] Tests through the run seam with the fake AI CLI: first round of a season triggers the build, the second reuses it; a blocklisted-only claim is dropped; a re-run replaces its round entry; rebuild on demand; the research call failing twice fails the season job with a clear message and the run waits resumable.

## Comments

- 2026-12-02: Implemented on branch `ticket-04-season-dossier`; pipeline suite and admin typecheck pass. Decisions:
  - The wait is the run's first stage, `season_dossier` (budget `stage_budgets.season_dossier: 300`, its own key, never summed into the round's 15 minutes). If the season has no dossier the stage runs the season researcher (step `season_researcher`, subject `season`), else it only copies. Its output, `<round folder>/season_dossier.json`, is the copy: the claims plus the rated rounds *before* this round only, so a re-run of round 3 after round 8 never sees later rounds (no hindsight).
  - Stored in a new table `season_dossiers` (one row per season: dossier JSON, last build status/error, rounds JSON keyed by round), so it is in the database backups. A rebuild keeps the old dossier until the new one is stored, and keeps the running list of rounds (that comes from runs, not research).
  - Retry: the research call is tried twice on `CallFailed`/`InvalidOutput` (an invalid answer already gets one re-prompt inside `llm.call`), then `DossierFailed` fails the run with a clear message, resumable. An overrun is the stage engine's own stop-and-retry-once.
  - Rebuild from the admin (`POST /seasons/{s}/dossier/rebuild`, button on the calendar page) runs the build on a background thread and answers at once; a process-wide lock means a run that needs the dossier waits for a rebuild in progress rather than building twice. Status (`building|ready|failed`) shows on the calendar page; a rebuild interrupted by a restart shows `building` until the owner presses Rebuild again (the button is never disabled).
  - Source rules in code: shared module `f1pipeline.claims` (`CLAIM` schema item, `keep(numbers, claims) -> (kept, dropped)`) uses `source_gate.refusal`, i.e. the §15.5 blocklist domains and paths plus the §15.4 opinion keywords in the URL (ratings, ranking, verdict, column, ...); Tier 1 domains are exempt from the keyword rule as before. A kept claim loses its refused URLs; dropped claims are stored with the reason per URL (`dropped`, shown on `GET /seasons/{s}/dossier`) and never copied into a round folder. YouTube is not on the blocklist data (official F1/FIA channels are allowed for footage, §15.5), so pundit/YouTube reviews are kept out by the researcher's instructions, not by code.
  - Claim IDs `S001`... (season; the data sheet uses `D`). Each season claim has a `topic`: pecking_order, driver_moves, team_storylines, regulations, points_system, team, driver (team/driver = per-team and per-driver context, subject = its id). The researcher is told to describe the season as it stood before the first race; claim dates are not filtered by code.
  - Roles: `season_research` now overrides the claude preset's command to drop `--disallowedTools WebFetch` and grants WebSearch, WebFetch and Task (subagents; tool name to confirm in the pilot), `time_budget: 300`. Other roles unchanged.
  - Running list entry `{round, name, run_id, headline, podium: [{position, driver, name, team}], key_results: {pole, did_not_finish}}` from the run's data sheet, written at the end of `runs.workflow` (after `review.finish`, so a failure there leaves the run resumable instead of a half-recorded review). `season_dossier.record_round(config, run_id)` is idempotent and replaces the round's entry; `headline` is the run's `headline` field when the runs row has one (None until ticket 08). Ticket 08 should add that field and call `record_round` again when the headline is set or edited.
  - Known cosmetic: on a resume or re-run after the dossier was built, the `season_dossier` stage runs once more (its input went from "none yet" to the copy) but only copies; its output is unchanged, so nothing after it re-runs.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
