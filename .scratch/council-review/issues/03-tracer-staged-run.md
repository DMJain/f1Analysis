# 03: Tracer: the new staged run, end to end

**What to build:** The thinnest full path of the new design. A queued round runs through a fixed sequence of **stages**: data sheet, then a single council member who scores every driver's weekend with a "why" from the data sheet alone, then save. The scores show in the round review. The stage engine is complete in this ticket, because every later stage relies on it. The old judge agents and their workflow are removed. Spec: "Stages and time budget", stories 1–10; ADR 0004 supersedes 0001 and 0003.

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] Each stage declares its inputs, budget (from the role config or the numbers file) and output. Output is saved per run as a file in the round folder (per run, in the data directory) and as a step record. A stage whose saved output matches its inputs is skipped.
- [ ] Inputs are stable: a stage's input hash covers only what it reads. Retrying a failed stage reruns only that stage and what follows, never the stages before it (this fixes "retry starts from the beginning").
- [ ] Resume after cancel, pause or restart continues from the last finished stage. Cancel still kills in-flight calls at once.
- [ ] A stage over budget is stopped and retried once; a second overrun fails the run at that stage with a clear message, resumable.
- [ ] Per-stage elapsed time and budget are recorded and shown live on the run monitor; per-call durations as before.
- [ ] The tracer council member (Haiku) reads the data sheet in the round folder with file tools only and returns per driver: weekend score (half points or NR) and a "why". Saved as ratings; the round review lists them.
- [ ] Removed: pass classifier, incident judge, steward reviewer, Benchmark agent, driver/team/race judges, auditor, research-request loop, the old §1/§11 score arithmetic and the writer's cite validation, with their tests. Review screens that read removed data show "not in this run" rather than breaking. Older runs in the database still open read-only.
- [ ] The framework numbers file drops the start table, addition sizes and weekend weights, and gains stage budgets.
- [ ] Tests through the run seam with the fake AI CLI: a round reaches needs_review with scores; a failure in the council stage, retried, reruns only that stage (the data sheet stage is not called again); resume after a restart mid-stage; cancel mid-stage; a budget overrun retried once then failed; a malformed council answer retried once then failed.
