# 15: A full-grid round can't finish in 15 minutes on Haiku

**What to build:** Make a real round with a full grid (24 drivers, 12 teams in 2010) fit the spec's 15 minutes from Run to needs_review on Haiku, without dropping the council's five independent reviews or the Retriever's verified packs. Found by the live acceptance (ticket 14, 2010 Bahrain, runs 7 onwards). Spec: "Stages and time budget"; tickets 06 and 07.

**Blocked by:** none

**Status:** resolved

Measured (2026-12-02, Claude Code 2.1.330, Haiku `--effort low`, 2010 Bahrain, 37 subjects):

| Stage | Budget | Measured |
| --- | --- | --- |
| weekend_research | 240 s | 130 s (one call) |
| evidence | 90 s (now 180) | 13 Retriever calls of 3 subjects at once: 78-180 s each, plus send-backs; 3 calls of 13 subjects never finished in 180 s |
| council | 180 s | each member's single call 370-550 s (55 tool turns, ~84k output tokens of which ~61k thinking), then a send-back of 140-250 s for 3 of 5 members: over 15 minutes for the stage alone |

Causes:
- One member call scores every driver, team and the race: Haiku thinks ~60k tokens for the answer even at `--effort low`. `MAX_THINKING_TOKENS` (unset, 1024, 0) does not change the thinking on this CLI (checked), and the CLI has no thinking flag.
- Members (and the Retriever) read the folder through tool turns: 37 packs (440 KB) plus the 98 KB data sheet (with lap-by-lap facts) and the ledgers. Each turn re-sends the growing context.
- Council send-backs (`council.violations`: unknown evidence IDs, teammate ranking without a note, NR rules) cost a second full-size call.

Options to weigh (not decided):
- [ ] Split each member's work into parallel calls over subsets of subjects (e.g. a team's drivers together, so teammate comparisons stay in one call), keeping the ranking as a merge step or dropping it from the member answer.
- [ ] Put each call's packs in the prompt (the ticket 06 handoff allows it) and drop the lap-by-lap facts from what members read, so a call needs few or no tool turns.
- [ ] Send back only the failing subjects, not the whole answer.
- [ ] Have code assemble most of each pack (facts and ledger entries per subject are already exact), leaving the Retriever only the quotes and dossier claims.
- [ ] Re-measure, then set `stage_budgets` and role `time_budget`s to what is measured, keeping the sum within 15 minutes.

## Comments

- 2026-12-02 (Claude): resolved on `council-review` (commit 76bf126). Taken from the options above:
  - Code assembles each call's evidence and puts it in the input (the RAG step is code's: facts per subject, ledger entries
    naming it, dossier claims, source text). The Retriever, the council, the outlier re-check and the Chair read no files
    through tool turns: live, 2-3 turns a call (the answer), against 18-55 before.
  - Each member's work is split into parallel calls of whole teams, at most 6 drivers (`council.GROUP_MAX`); teammates stay
    in one call; every call gets the whole grid's results and every team's car potential so the scale is shared; the race
    goes with the first call. 5 members x 4 calls = 20 at once (role concurrency 20).
  - A send-back re-asks only the call that broke a rule (a sixth of the member's work).
  - Lap-by-lap facts are summarised in prompts (positions by lap, best and middle lap), the fact ID kept.
  - Budgets set to what was measured (framework.yaml, ai-roles.yaml).
  Measured live, 2010 Bahrain (Haiku; Chair on Opus):

  | Stage | Before | Run 15 (6 a call) | Run 18 (4 a call) |
  | --- | --- | --- | --- |
  | weekend_research | 130 s | 93 s | 89 s |
  | evidence | 180 s+ | 106 s | 88 s |
  | council | over 15 min | 206 s (one JSON retry, one send-back) | 140 s |
  | chair | 85-120 s | 116 s | 107 s |
  | writer | 58-101 s | 88 s | 83 s |
  | checks | | 39 s | 82 s |
  | total | over 25 min | 10.8 min | 8.4 min |

  Calls of 4 drivers are about a minute faster, but the test grid (six drivers) then splits and 19 tests that assume one
  call per member would need rewriting; 6 keeps a round near 11 minutes. To go to 4: set GROUP_MAX and raise
  council_member concurrency to 30, and update those tests.
