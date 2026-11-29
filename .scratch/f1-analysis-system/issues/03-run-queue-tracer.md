# 03: Run queue tracer

**What to build:** The owner ticks one or more rounds (or "select all") and presses Run. The rounds join a persistent queue and run one at a time.

The first workflow step, **fetch**, pulls the core Jolpica data into a normalised **round bundle**: results, grid, qualifying, status, lap times with positions, pit stops, and standings before the race. The run monitor streams live step status, and the calendar shows each round's status. Every run is a new version.

See the spec: Workflow, Storage (runs), Admin screens (Run monitor).

**Blocked by:** 02

**Status:** resolved

- [ ] Ticking rounds and pressing Run creates queued runs in calendar order. One round runs at a time.
- [ ] A workflow runner that saves each step's output, keyed by run, step, subject and input hash. A step that already succeeded is not redone on resume.
- [ ] The fetch step writes the round bundle. Later steps read only the bundle.
- [ ] The run monitor shows the queue and live step status over server-sent events, with pause, resume, cancel and retry-failed-step buttons.
- [ ] Run statuses: queued, running, paused_offline, paused_limit, failed, needs_review, published, superseded. The calendar chips reflect them.
- [ ] Each run records: version, parent run, reason (new / partial re-run / feedback), framework fingerprints, provider, model, created time.
- [ ] Runs are never deleted or overwritten. Running a round again creates the next version.
- [ ] Edge: if the admin or pipeline is closed mid-run, then on restart the run is resumable from its last saved step and the queue order is intact.
- [ ] Edge: ticking a round that is already queued or running doesn't queue it twice.
- [ ] Edge: cancelling a queued round removes it from the queue. Cancelling a running round stops it after the current call and leaves the run resumable.
- [ ] Edge: if the server-sent events connection drops, the monitor reconnects and shows the current state.
- [ ] Seam-1 test: queue two rounds through the pipeline API with the fake transport. Both reach the end of the current pipeline, in order.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
