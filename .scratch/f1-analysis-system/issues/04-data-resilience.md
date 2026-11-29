# 04: Data resilience, fallbacks, history on demand, data confidence

**What to build:** Data fetching that survives flaky sources and lost Wi-Fi.
- Failed calls are retried with growing waits, then the next source in that item's fallback chain is tried.
- If every source fails because the network is down, the run pauses as `paused_offline` and resumes from the exact item.
- Data that genuinely doesn't exist is marked unknown.

The fetch step also adds FastF1 data (2018+) and OpenF1 data (2023+). It fetches only the history the round needs, and sets the round's **data confidence**.

See the spec: Data layer.

**Blocked by:** 03

**Status:** resolved

- [ ] Retries: network errors, 5xx and 429 responses are retried 5 times with waits of 2, 4, 8, 16 and 32 s, honouring Retry-After. Tested with the fake transport and a fake clock.
- [ ] The fallback chains per item match the spec: Jolpica → FastF1 → OpenF1 → a placeholder that research fills later. The fetch log records which source was actually used.
- [ ] Offline: when every source fails with network errors, the run goes to `paused_offline`. Resume continues from the exact item and fetches nothing that's already cached. The test counts transport calls.
- [ ] Unknown: when sources answer "no such data" (rather than a network error), the item is marked unknown and passed to research later. Nothing is guessed.
- [ ] FastF1 runs with its cache inside the project data folder. It loads: laps with compounds and stints, sectors, speed traps, track status, weather, race-control messages, practice sessions.
- [ ] OpenF1 (2023+) loads team radio and intervals.
- [ ] History on demand, each cached:
  - past races at the same circuit in the same era (for track difficulty)
  - the season's earlier rounds (for the pit median)
  - the last 5 races (for pre-race form)
- [ ] Data confidence is stored on the run:
  - full: 2018+ with FastF1 loaded
  - partial: 2011–2017, or gaps
  - thin: 2010, or key items unknown
- [ ] "Refresh data" on one round clears only that round's cache entries and fetches them again.
- [ ] Edge: a run of 429 responses across many calls stays within limits and doesn't hammer the source.
- [ ] Edge: a cache file only partly written (crash mid-write) is never read as valid. Write to a temp file, then rename.
- [ ] Edge: pit data missing for 2010, and possibly 2011, falls through the chain to unknown or research. It never stops the run.
- [ ] Edge: if FastF1 has no session data for a round, the run continues with partial confidence.
- [ ] Edge: a round under 14 days old works through the live API.
- [ ] Edge: Jolpica lap data comes in pages, and all pages are fetched and joined in order.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
