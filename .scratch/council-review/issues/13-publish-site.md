# 13: Publish and site

**What to build:** Publishing exports the new verdict to the static site, and the site shows it: each round leads with its headline, every score has its "why", and real council splits are visible. Older published versions keep rendering. Spec: "Storage and contracts", stories 88–92; ADR 0002.

**Blocked by:** 09

**Status:** ready-for-agent

- [ ] The export (the contract with the site) gains, per round: headline, integrity flag, race story; per score: "why", paragraph, council split (median, range, and whether it's a big split at the numbers-file threshold); per stewarding decision: verdict and later findings. The schema version is bumped; the export of older runs fills missing fields as absent.
- [ ] Season pages and the calendar show each round's headline.
- [ ] Round page leads with the headline, then the race story; driver and team tables show score and "why"; a big split shows as "council split 5.5–8" with a short plain explanation of what a split means; stewarding with the integrity flag; Benchmark as before.
- [ ] Methodology page reflects the revised framework (no start table, no 70/30, council and median explained in plain words).
- [ ] Follows the site's design (DESIGN.md, the Season Mixtape design); works on phones; no layout overflow from long headlines.
- [ ] Tests:
  - the existing publish tests extended for the new fields
  - an older published version without headline or splits still builds and renders
  - the static build succeeds with a round that has every new field and one that has none
