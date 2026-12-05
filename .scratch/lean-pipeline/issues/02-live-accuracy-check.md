# 02. Live accuracy check

Status: resolved
Blocked by: 01

Run by the orchestrator, not a subagent: the spec's Phase 1 live acceptance on at least two calibration rounds, one of
them a sprint weekend. Record results here under ## Answer.

## Answer (2026-12-05): pass

Branch code and shipped settings on stored research (council, aggregation, Chair including team/race verdicts), one run per round.

| | Bahrain 2010 current | lean | São Paulo 2021 (sprint) current | lean |
|---|---|---|---|---|
| Drivers within 1 of reference | 97.1% | 97.1% | 100% | 97.5% |
| Driver mean abs error | 0.407 | 0.429 | 0.378 | 0.422 |
| Teams within 1 | 91.7% | 91.7% | 90% | 90% |
| Team mean abs error | 0.521 | 0.479 | 0.475 | 0.625 |
| Race error | 0.25 | 0.25 | 0.50 | 0.00 |
| Scoring cost | | $4.28 | | $3.55 |

Every lean driver and team score is within 1 point of the current design's; none differs by more than 0.5. No stage over budget, no member dropped, no 1-hour cache writes.

Not done: plan meter around one full round (this replayed stored research); the owner has not read the verdicts. São Paulo team scores are further from the reference (within 0.5: 80% to 50%, 10 teams).
