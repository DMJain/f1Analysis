# 09: Source gate, Researcher, owner observations and Sources tab

**What to build:** Web research that can't break the framework's source rules.
- A local MCP fetch tool refuses blocklisted sites and opinion pages before the AI can read them.
- The **Researcher**, the only agent with web access, answers questions with logged findings.
- Code then checks every finding: was it actually fetched, does it have two sources, does it pass the country-balance rule, is it a retrospective.

The owner can add observations to a round before running it. The Sources tab shows every finding with its tier and status.

See the spec: Source gate, Workflow (initial research); framework §10, §14.3, §15.

**Blocked by:** 06

**Status:** resolved

- [ ] The MCP fetch tool refuses, using the lists in the numbers file: blocklisted domains, their subdomains and blocked paths, plus any URL or title containing a blocked content keyword. It returns allowed pages as text and logs every fetch.
- [ ] The Researcher gets web search and this fetch tool only; the built-in web fetch is disallowed. Each finding records: fact or claim, tier, URL, domain, outlet country, quote, date.
- [ ] Post-validation on every finding:
  - its source must be in the fetch log
  - a blocked domain is rejected even when cited second-hand
  - a fact not from Tier 1 needs 2 independent sources; the same outlet, or syndicated copies of one story, count once
  - a claim from an outlet in the subject's own country needs Tier 1 support or an outlet from another country
  - a page dated more than 30 days after the race is marked retrospective
- [ ] Findings that fail are stored as unverified, and are kept out of scoring and publishing.
- [ ] The initial research questions are built from the §12 checklist items still unknown for the round's era, plus the owner's observations.
- [ ] Owner observations: an optional notes box per round on the Calendar. Notes are sent to research as hints and stored as Tier 3 claims until verified.
- [ ] The Sources tab lists findings with tier, kind, status, URL and the judgments that used them.
- [ ] Edge: an allowed URL that redirects to a blocked domain is refused. The final URL is the one checked.
- [ ] Edge: a blocked domain under www., amp. or mobile subdomains is refused.
- [ ] Edge: a page with no detectable date is flagged as unknown date, not treated as race-week.
- [ ] Edge: wire copy syndicated on several sites counts as one source.
- [ ] Edge: Wikipedia is only a pointer. A fact sourced only to Wikipedia stays unverified.
- [ ] Seam-3 tests cover every rule above.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
