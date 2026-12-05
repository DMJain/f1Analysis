# Lean pipeline: three members, no debate or Judge, a Sonnet Chair, one-pass writing

Status: accepted (2026-12-05). Amends 0004 and 0005.

A round cost about $30 at API-equivalent prices, so a season took about a week of the plan limit; scoring was $21 to $24 of it. Replaying saved runs showed the debate, the Judge and the Chair barely move scores: the accuracy came from the better inputs (research batches, the fact verifier, the digest, milestones).

- Three members (Analyst, Bias auditor, Fan) score blind; at least two must succeed. The list is `council.members` in the numbers file.
- Driver groups of 8 (sprint weekends 6), whole teams together.
- The outlier re-check and debate, and the Judge with the Chair's reply, are off: `council.debate`, `council.judge`. With debate off the stage only takes the median, in the same output shape.
- The Chair runs on Sonnet. A driver call gets only its drivers' council rows, reasoning and guards; the round call only the team and race ones.
- Prompt input is compact JSON; round folder files are unchanged.
- Claude roles use the 5-minute prompt cache (`FORCE_PROMPT_CACHING_5M`, undocumented: checked on CLI 2.1.330; the run's cost shows if it stops working, `DISABLE_PROMPT_CACHING` is the fallback).
- A run records members and switches with its roles, and shows its AI cost per stage and in total.

Research, evidence, data guards and checks are unchanged.

## Writing (2026-12-05)

Writing was about $4 a round, much of it collecting what the Chair had already structured. `lean_writing: true` (numbers file):

- The `story_editor` stage makes no AI call: code builds the brief (results, scores, teammate gaps, ranked storyline candidates with verdicts and fact IDs: championship stakes, milestones, incidents with fault, grid-to-finish or score-to-result gaps, luck swings). No audience research.
- The Writer is one call with the voice guide and verdicts in its input: it chooses up to five storylines and writes everything. Code puts each driver in exactly once, assembles the script and adds the article's score tables; the number and wording checks are unchanged.

The old path stays behind `lean_writing: false` until the owner has compared both on one round (flip it, re-run the `writer` stage: scoring is copied) and accepted the new one; removing it is a follow-up. Cost (about $1 expected) and quality are not yet measured.

## Evidence (2026-12-05)

Stored research and evidence replayed with live calls, once per round, against the calibration median:

| | Bahrain 2010 current | lean | São Paulo 2021 current | lean |
|---|---|---|---|---|
| Driver scores within 1 point | 97.1% | 97.1% | 100% | 96.7% |
| Mean absolute error | 0.41 | 0.44 | 0.40 | 0.44 |
| Council calls, cost | 35, $10.13 | 12, $3.02 | 50, $10.88 | 12, $2.43 |
| Chair cost (lean: driver calls only) | $10.02 | $0.82 | $8.12 | $0.86 |

No driver score differed from the current design by more than half a point. Limits: the reference is the median of other AI models, not ground truth; two rounds, once each; team, race and stewarding verdicts were not tested.
