# 01: Scaffold, test harness, health checks and framework numbers

**What to build:** The owner runs one command and gets the admin app and the pipeline service running locally. Settings shows a health check for each prerequisite. The pipeline loads the framework numbers file, fingerprints it and the framework doc, and warns in Settings when the doc has changed since the numbers were last confirmed.

This ticket also builds the shared test harness used by every later pipeline test:
- a **fake network transport** that serves recorded responses and can inject failures
- a **fake AI CLI** that replays recorded agent responses

See the spec: Architecture, Framework as source of truth, Testing Decisions (seam 1).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [ ] A JS workspace (admin, site, shared UI package) and a Python 3.14 pipeline project managed with uv exist. One command starts the admin and the pipeline together.
- [ ] The pipeline binds to localhost only.
- [ ] SQLite storage is created on first start, with versioned migrations. The data folder (database, caches) is git-ignored; published site data is not.
- [ ] The numbers file loads and is validated:
  - every key the spec lists is present
  - ranges are ordered (min ≤ max)
  - weights are non-negative
  - the scale step is 0.5

  A missing or invalid key stops startup with a clear message naming the key and its §.
- [ ] The framework doc and the numbers file are each fingerprinted (SHA-256). If the doc's fingerprint differs from the last confirmed one, Settings shows "framework changed: check numbers file", with a "Confirmed in sync" button that records the new fingerprint.
- [ ] Framework text can be fetched by § heading (e.g. "§5.2" returns that subsection). An unknown § is an error, not empty text.
- [ ] The old §13 and the new §15 headings both resolve correctly.
- [ ] Settings health checks show pass/fail with a fix hint for:
  - uv present
  - Python dependencies synced
  - `claude` CLI present and logged in
  - opencode present (missing is a warning, not a failure)
- [ ] The fake transport and fake AI CLI exist and a smoke test uses them. Any attempt by a test to reach the real network or the real CLI fails the test.
- [ ] Edge: the framework doc's file name contains an en dash and spaces, and it still loads on Windows.
- [ ] Edge: if the doc is edited while a run is in progress, that run keeps the fingerprints it started with. The next run picks up the change.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
