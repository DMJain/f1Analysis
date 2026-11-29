# 19: Publish, the static site and backups

**What to build:** The owner presses Publish on a reviewed run. It becomes the round's published version (the old one is superseded), and a versioned JSON export of published data is written for the site. The static public site builds from that export alone and has every page. The database is backed up on every publish and daily.

See the spec: Publish contract, Admin screens, Storage (backups); ADR 0002.

**Blocked by:** 16, 17

**Status:** resolved

- [ ] Publish marks the run published and any earlier published run of that round superseded. One published run per round.
- [ ] The export holds published runs only, with a schema version: the season list, per-season index, per-round detail, per-driver and per-team histories, the team lineage map, and a copy of the framework.
- [ ] The export never contains drafts, prompts, raw AI output, unverified findings, feedback or calibration notes. Tests check this.
- [ ] Site pages:
  - Home: seasons
  - Season: calendar
  - Round: race story, race score, driver and team tables with one-liners, each expanding to the breakdown, data confidence and any override or eye test with the owner's reason, plus the stewarding review, the Benchmark and sources
  - Driver and Team: scores across seasons
  - Methodology: the framework
- [ ] Drivers are keyed by Jolpica driver id and teams by constructor id. Renamed teams are separate pages linked through the lineage map.
- [ ] The site build fails if it imports from the admin or the pipeline (boundary test).
- [ ] After publishing, the admin shows the site build command.
- [ ] Backups: SQLite online backup to the folder set in Settings, on every publish and once a day while the admin runs. The last 30 are kept.
- [ ] Seam-4 test: build the site from a fixture export and check the pages render.
- [ ] Edge: publishing an older version (not the latest) is allowed, with a confirm step. The latest stays as a draft.
- [ ] Edge: the backup folder is missing or unwritable (e.g. OneDrive offline). The publish still succeeds, a warning shows, and the backup is retried next time.
- [ ] Edge: a team renamed mid-season links both entries through the lineage map.
- [ ] Edge: unpublishing isn't supported. Publishing a newer version is the only way to replace one (stated in the UI).
- [ ] Edge: a round with open audit issues asks for confirmation before publishing.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
