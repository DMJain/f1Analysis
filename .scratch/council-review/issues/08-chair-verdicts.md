# 08: Chair and verdicts

**What to build:** The Chair turns the council's work into the round's verdict: the final score and "why" for every score, paragraphs, teams, the race, stewarding, the Benchmark, three things a casual viewer missed, and the round's **headline**. Code holds the Chair inside the council's range. Spec: "Chair", stories 46–63; framework §3, §7, §8, §9; glossary: Headline.

**Blocked by:** 07

**Status:** ready-for-agent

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
