# 04: Season dossier

**What to build:** Before the first round of a season runs, a once-per-season research job builds the season dossier: the pecking order going in, driver moves and debuts, team storylines, regulation changes, points system, and per-team and per-driver season context, each claim with its URLs and tier. After each round finishes, the dossier is extended with that round's headline, podium and key results, so later rounds know the season's story. Spec: stories 11–13, 28–32; framework §10, §15; glossary: Season dossier.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] The season researcher role (Haiku, web search and fetch allowed, parallel subagents allowed) gets the §10 and §15 rules and the blocklist, and returns claims: statement, kind (fact or claim), tier, URLs, subject, date.
- [ ] Code drops every claim whose only sources are on the blocklist (reuse the existing blocklist data), and logs what it dropped. Published ratings, power rankings, verdict pieces and pundit or YouTube reviews never appear.
- [ ] Stored per season; each run copies the dossier as it stood into its round folder.
- [ ] A run whose season has no dossier waits for the job (shown on the run monitor as its own step, not counted in the round's 15 minutes). The job has its own budget (about 5 minutes) and retry.
- [ ] After a run reaches needs_review, the round's headline (blank until ticket 08), podium and key results are added to the season's running list; a re-run replaces that round's entry rather than adding a second.
- [ ] The owner can rebuild a season dossier from the admin; runs already finished keep their copy.
- [ ] Tests through the run seam with the fake AI CLI: first round of a season triggers the build, the second reuses it; a blocklisted-only claim is dropped; a re-run replaces its round entry; rebuild on demand; the research call failing twice fails the season job with a clear message and the run waits resumable.
