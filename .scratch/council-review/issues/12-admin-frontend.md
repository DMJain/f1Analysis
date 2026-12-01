# 12: Admin frontend for the council review

**What to build:** The admin's round review, run monitor, compare and settings show the new pipeline in full, so the owner can review a round in one pass and see why every score landed where it did. Follow the existing design system (DESIGN.md and its sidecar, the shared UI package) and the existing screens; no new visual language. Spec: stories 2, 45, 51, 78, 81–82, 87.

**Blocked by:** 09, 10, 11

**Status:** ready-for-agent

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
