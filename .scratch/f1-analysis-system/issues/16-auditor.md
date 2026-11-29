# 16: Auditor, fix pass and Audit tab

**What to build:** Before a run reaches review, the **Auditor** checks the full draft against the §10.1 bias controls:
- the name-swap test
- every claim cited
- no sentiment used as evidence
- no hindsight
- teammates rated side by side on equal machinery
- no mistake counted twice
- champion halo, recency and narrative bias

Each issue sends the flagged agent back for one fix pass. Issues still open, and low-confidence items, are shown in an Audit tab.

See the spec: Agents (Auditor), Workflow (fix pass); framework §10.1.

**Blocked by:** 15

**Status:** resolved

- [ ] The Auditor returns issues, each tied to an agent, a subject and a field.
- [ ] Each issue re-runs the flagged agent once with the issue attached. The outputs that depend on it (score, writing) are redone.
- [ ] Issues still open after the fix pass are stored as open and shown in the Audit tab with the low-confidence items. Nothing is hidden.
- [ ] The run reaches `needs_review` with its audit status visible on the calendar chip (e.g. "2 open").
- [ ] Edge: the fix pass creates a new issue. It isn't looped again, and is shown as open.
- [ ] Edge: the Auditor finds no issues, and the fix pass is skipped.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
