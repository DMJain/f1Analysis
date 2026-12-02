# 13: Publish and site

**What to build:** Publishing exports the new verdict to the static site, and the site shows it: each round leads with its headline, every score has its "why", and real council splits are visible. Older published versions keep rendering. Spec: "Storage and contracts", stories 88–92; ADR 0002.

**Blocked by:** 09

**Status:** resolved

- [ ] The export (the contract with the site) gains, per round: headline, integrity flag, race story; per score: "why", paragraph, council split (median, range, and whether it's a big split at the numbers-file threshold); per stewarding decision: verdict and later findings. The schema version is bumped; the export of older runs fills missing fields as absent.
- [ ] Season pages and the calendar show each round's headline.
- [ ] Round page leads with the headline, then the race story; driver and team tables show score and "why"; a big split shows as "council split 5.5–8" with a short plain explanation of what a split means; stewarding with the integrity flag; Benchmark as before.
- [ ] Methodology page reflects the revised framework (no start table, no 70/30, council and median explained in plain words).
- [ ] Follows the site's design (DESIGN.md, the Season Mixtape design); works on phones; no layout overflow from long headlines.
- [ ] Tests:
  - the existing publish tests extended for the new fields
  - an older published version without headline or splits still builds and renders
  - the static build succeeds with a round that has every new field and one that has none

## Comments

- 2026-12-02: Implemented on branch `ticket-13-publish-site`. Decisions:
  - Export schema 2. Round: `headline`, `integrity_flag` (both from the runs row), `race.story` (unchanged: the Writer's story). Every score (driver sessions, teams, race) gains `why` (= the stored one-liner, which for council runs is the Chair's why) and `split: {median, min, max, big}`; `big` is the breakdown's `split` flag, computed at aggregation with the run's own numbers file (`council.big_split`), so a later numbers change doesn't silently re-label old splits. Paragraphs stay where they were (driver row = weekend paragraph, team row, race story). Older runs export `split: null`, `integrity_flag: null`.
  - Stewarding and Benchmark: runs with a Chair export the (checked) Chair stewarding verdicts as they are (`verdict`, `learned_later` = the later findings, `what`, precedents, neutralised…) and the Chair's Benchmark list; older runs keep their old shapes. The site renders both shapes.
  - Season file `published` gains `headline` and `race_status`. "NR" fix: the site shows "NR" only for an NR race; a missing race score (older council runs, older exports with no `race_status`) shows "not scored" on the round page and no plate in the calendar/shelf.
  - Round page: the headline is the `h1` (one size smaller when longer than 32 characters) with the race name moved into the meta line; older rounds keep the race name. A big split shows "council split 5.5–8" on the row and, with a plain explanation, in the working; the integrity flag heads the Stewarding sheet.
  - Methodology: a short "in plain words" section (council of five, median, Chair bounds, code checks numbers, split threshold read from the exported numbers) above the framework doc; the doc itself is the revised one. Home "How we rate" copy no longer describes the start table.
  - Test fixture: `rounds/2018-1.json` is schema 2 with every new field; `rounds/2018-2.json` stays schema 1 with no race score. Checked in a browser at 375px and 1440px: no horizontal overflow.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
