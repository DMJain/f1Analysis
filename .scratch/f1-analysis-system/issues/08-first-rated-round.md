# 08: First rated round (Driver judge, scoring, Drivers tab)

**What to build:** The first round rated end to end.
- For each driver and session, the **Driver judge** agent proposes a value inside each addition range, marks each category relevant or N/A, writes category notes and gives its read of how the weekend went.
- Code turns that into scores.
- The **Writer** writes each one-line reason in the owner's voice.

The owner sees a Drivers tab with session scores, weekend score, one-liners and an expandable breakdown.

See the spec: Agents (Driver judge, Writer), Scoring, Voice.

**Blocked by:** 05, 06, 07

**Status:** resolved

- [ ] The agent framework: each agent has its own prompt, input slice, output schema and tool access, and pulls the framework sections it needs by § heading at run time.
- [ ] The voice reference (the owner's Las Vegas 2026 sample plus the voice rules) is stored and used by the Writer.
- [ ] The Driver judge runs one call per driver per session, in parallel up to the concurrency limit. Its input contains no other driver's scores.
- [ ] Every judgment cites the bundle fields it used. A value outside its range in the numbers file is rejected and triggers the schema retry.
- [ ] Teammate strength is estimated and labelled provisional.
- [ ] The scoring engine computes the scores. The weekend score is shown.
- [ ] The Drivers tab is a table of qualifying, sprint, race and weekend scores, data confidence and the one-liner. Each row expands to the breakdown and category notes.
- [ ] The run reaches `needs_review`.
- [ ] Edge: a substitute driver is rated only for the sessions they drove. The regular driver is NR for the sessions they missed.
- [ ] Edge: on a sprint weekend the sprint is rated separately. In 2021–22, Friday qualifying is the weekend's qualifying rating.
- [ ] Edge: a driver who set no qualifying time (crash or failure) gets N/A or NR for qualifying, depending on the cause.
- [ ] Seam-1 test: recorded agent responses give stable scores.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
