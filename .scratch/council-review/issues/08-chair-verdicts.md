# 08: Chair and verdicts

**What to build:** The Chair turns the council's work into the round's verdict: the final score and "why" for every score, paragraphs, teams, the race, stewarding, the Benchmark, three things a casual viewer missed, and the round's **headline**. Code holds the Chair inside the council's range. Spec: "Chair", stories 46–63; framework §3, §7, §8, §9; glossary: Headline.

**Blocked by:** 07

**Status:** resolved

- [ ] Input: the council outputs with members anonymised, medians and spreads, the round folder. Default model Opus at low effort; switching the Chair role to Haiku in the config works with no other change. The stage may split into parallel calls by section (drivers; teams, race, stewarding, Benchmark, headline).
- [ ] Output per score: final score, "why" (car's level, decisive act and its owner, which way luck ran), a 3–6 sentence paragraph in the owner's voice (`voice.md`), and the breakdown fields (car potential, on-course result, luck removed, mistakes with fault share, occasion).
- [ ] Code bound: a final score outside the council's range by more than half a point, or outside the range at all without a fact ID, is clamped to the bound and flagged.
- [ ] Stewarding: each decision that changed a result, with precedents (dated before the race, as research gave them), the §8 verdict and, for a result-deciding race-control call, the normal-procedure outcome, the effect neutralised for every driver it moved, what was learned later in its own field, and an integrity flag on the race.
- [ ] Benchmark: 5–10 divergences (lap, who, what they did, the ideal call on the information then, cost).
- [ ] Headline: names the defining story as a fan would remember it (for example "Hamilton masterclass", "Mercedes takes it all"). It must be true (checked against the data sheet by the ticket 09 number check where it has numbers) and is never a verdict on a disputed call. Stored with the run and fed to the season dossier (ticket 04).
- [ ] A "why" that just restates the result (grid-to-finish only, no car level or cause) is caught by a simple code check and sent back once.
- [ ] Tests through the run seam with the fake AI CLI:
  - a Chair score 1 point above the council's maximum, clamped and flagged
  - a score moved within range with a fact ID, accepted
  - a 2021 Abu Dhabi-shaped round: integrity flag set, Hamilton and Verstappen neutralised both ways, procedurally inconsistent verdict, later findings in their own field
  - the Chair role switched to the Haiku preset
  - a restating "why" sent back
  - the headline saved and in the season dossier

## Comments

- 2026-12-02: Implemented on branch `ticket-08-chair` (module `pipeline/src/f1pipeline/chair.py`, tests `pipeline/tests/test_chair.py`). Decisions made without the owner:
  - Two parallel Chair calls (agent name `chair`, role `chair`): subject `drivers` (every session's score and why, paragraph, breakdown fields) and subject `verdicts` (teams, race, stewarding, Benchmark, missed, headline). Not `round`: that is the stage record's subject.
  - Anonymised input: the stage writes `council_review.json` into the round folder: `{members: ["Member A".."E"], scores: [row with member keys replaced], reasoning: {subject: {Member X: that member's own entry}}}`. Member names and lenses are both dropped (a lens names the member); the admin breakdown still shows real names.
  - A null Chair score keeps the council's median (unrounded, as ticket 07 left it); an NR row stays NR whatever the Chair says.
  - "Fact ID" for the bound = an ID in the data sheet (timing and research facts, D…), not ledger or dossier IDs. Inside the range no fact ID is needed. Beyond it with a fact ID: clamped to range ± `chair_bound`; without: clamped to the range. Either way `breakdown.bound` says "clamped from X to Y: …".
  - Restating check (`chair.restates`): fewer than three words left once positions, numbers, fact IDs and result words are taken out. Sent back once with the other code checks; still restating → kept with `breakdown.why_flag = "restates the result"` and a log line. Shortcut: a word count, not a reading.
  - Also sent back once: an occasion beyond ±`occasion_max`, a stewarding verdict naming an unknown R id (then dropped), and a result-deciding call (`deciding_call: true`) without `normal_procedure`, without every ledger driver in `neutralised`, or without the race's integrity flag. Still failing → logged in `chair.json` `log`, not failing the round.
  - Precedents are not written by the Chair: code attaches the ledger's (research already rejected those dated on or after the race). Fewer than two → verdict forced to `insufficient_precedent`, nothing neutralised (§8 step 2).
  - Storage: `runs.headline` and `runs.integrity_flag` (migration), set by the chair stage's `store` (fresh and reused outputs); `season_dossier.record_round` at the end of the workflow picks the headline up. Stewarding, Benchmark, missed and the log live in the chair stage output (step `chair`, subject `round`; `chair.json` in the folder) and are read by `readers.verdicts` / `GET /runs/{id}/verdicts` (404 for older runs). Old `readers.stewarding`/`benchmark` are unchanged for old runs. The §8 bias log rows are not written (left for a later ticket).
  - The Abu Dhabi-shaped test uses Verstappen and Leclerc: the recorded test grid has no Hamilton.
  - Headline edits (and calling `record_round` on an edit) are ticket 10's: there is no headline edit action yet.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
