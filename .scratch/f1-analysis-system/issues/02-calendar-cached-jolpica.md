# 02: Calendar from cached Jolpica data

**What to build:** In the admin Calendar, the owner picks any season from 2010 to now and sees its rounds: name, date, circuit and sprint flag. Calendar data comes from the Jolpica API through a shared fetch client that rate-limits and caches. Once fetched, data is read from the cache. Rounds that haven't happened yet can't be selected.

See the spec: Data layer, Admin screens (Calendar).

**Blocked by:** 01

**Status:** resolved

- [ ] A season picker from 2010 to the current year. The round grid shows name, date, circuit and sprint flag.
- [ ] Every fetch goes through the shared fetch client:
  - disk cache first, with each response written to disk before it's used
  - Jolpica limited to 2 requests/s and 400 per hour
  - a generic user agent with no personal details
- [ ] A cached item is never fetched again. Test: loading a season a second time makes zero transport calls.
- [ ] Rounds in the future, or today's round before the race has finished, are disabled.
- [ ] Edge: for a season still in progress, completed rounds are selectable and future ones disabled. The current season's calendar is re-checked at most once a day, so newly completed rounds appear. Past seasons are cached forever.
- [ ] Edge: the 2020 rebuilt calendar shows exactly as Jolpica reports it, without the cancelled races and with the added ones.
- [ ] Edge: the sprint format type is recorded: 2021–22 sprint qualifying, or 2023+ sprint shootout.
- [ ] Edge: rounds are keyed by season and round number, so two races at one circuit in the same season stay distinct (2020 Austria/Styria, Bahrain/Sakhir).
- [ ] Rounds are stored in the database.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
