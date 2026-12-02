# 14: Live end-to-end acceptance

**What to build:** Prove the whole system with real data, the real network and the real CLIs. No fakes, no manual steps between Run and review. This replaces the old pilot ticket (`.scratch/f1-analysis-system/issues/22-pilot-definition-of-done.md`). Spec: "Testing Decisions", Acceptance.

**Blocked by:** 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13

**Status:** ready-for-human

- [ ] Build the 2010 season dossier, then run **2010 Bahrain** from the Calendar. It must:
  - finish in under 15 minutes from Run to needs_review (season dossier excluded), with per-stage times recorded
  - have zero failed stages and zero manual retries
  - pass the number check with nothing left unverified, or every unverified item listed with its reason
  - land each driver's weekend score within one point of the six-model median for at least 80% of drivers, with the rest explained in the run against `calibration/verdicts.md`
  - give Ferrari about 8.5 and Alonso's inherited win about 8.5 with the luck removed
- [ ] Rerun 2010 Bahrain with the Chair switched to Haiku in the config. Record the comparison (scores, "why" quality, time) for the owner.
- [ ] Run the other six calibration races: 2010 Abu Dhabi, 2011 Canada, 2012 Canada, 2021 Emilia Romagna, 2021 São Paulo (sprint), 2021 Abu Dhabi. Each under 15 minutes. Record the calibration report for each, and check the verdict cases from `calibration/verdicts.md`:
  - 2011 Canada: red-flag gains removed
  - 2021 Emilia Romagna: Hamilton's red-flag rescue removed
  - 2021 São Paulo: positions labelled around the disqualification; sprint scored separately
  - 2021 Abu Dhabi: integrity flag, no "robbed" or "gifted", both title rivals neutralised
  - 2012 Canada: Ferrari's strategy charged to the team
- [ ] Publish one round and build the site locally; check the round page, the headline and a split on desktop and phone.
- [ ] Write up the results as a comment on this ticket: timings per stage, calibration shares per race, the five biggest misses overall with causes, any failures and their fixes, the Opus vs Haiku Chair comparison. Fixes found here become new tickets if they are not small.
- [ ] The owner reads the Bahrain review, script and article and decides whether they would publish them; their decision is recorded on this ticket.

## Comments

- 2026-12-02 (Claude): live results on `council-review` after ticket 15 (evidence in the prompt, council split by teams).
  Haiku everywhere, Chair on Opus (low effort). Season dossier reused (built earlier, outside the 15 minutes).

  | Run | Round | Total | research | evidence | council | Chair | Writer | checks | Drivers within 1 pt | Mean offset |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | 7 (old path) | 2010 Bahrain | over 25 min | 132 s | ~180 s | 15+ min | 120 s | 101 s | | 21/24 (88%) | -0.44 |
  | 15 | 2010 Bahrain | 10.8 min | 93 s | 106 s | 206 s | 116 s | 88 s | 39 s | 21/24 (88%) | -0.23 |
  | 18 (+ §6/§7 prompt rules) | 2010 Bahrain | 8.4 min | 89 s | 88 s | 140 s | 107 s | 83 s | 82 s | 22/24 (92%) | -0.19 |
  | 19 | 2010 Abu Dhabi | 10.5 min | 131 s | 112 s | 178 s | 117 s | 58 s | 35 s | 23/24 (96%) | -0.28 |

  Every stage succeeded with no manual retries; the 80% driver bar is met on both races. (Runs 18 and 19 used calls of 4
  drivers; the committed default is 6, as run 15.)
  - Race score: the council called 2010 Bahrain "processional" yet scored it par (6.5-7); after the §7 rule it is 5.5
    (reviewers 4.5-5.5); 2010 Abu Dhabi, a title decider, scores 6.0 (reviewers 7.0-8.0): inside the range, low.
  - Teams are the weak spot: 9/12 within a point at Bahrain, 7/12 at Abu Dhabi. The council compresses teams toward par:
    top teams too low (Bahrain Ferrari 7.0 vs 8.5, McLaren 6.5 vs 8.0; Abu Dhabi Red Bull 7.0 vs 8.5, Renault 7.0 vs 8.5,
    McLaren 7.0 vs 8.25) and the bottom too high (Bahrain HRT 5.5 vs 3.0; Abu Dhabi Ferrari's strategy blunder 6.0 vs
    4.25). Cause: the framework has §9.1 anchors for drivers only; teams have none. Suggested fix for the owner to decide:
    team anchors in §9.1 (e.g. a 1-2 with clean stops and calls about 8.5-9; the slowest stops plus a failure the team
    controls about 3-4; a race lost to the team's own strategy call about 4). Not shipped: untested.
  - Persistent driver miss: Petrov (Bahrain 4.5 vs 6.0; Abu Dhabi 6.5 vs 8.25) - the council weighs his qualifying gap to
    Kubica and his kerb strike harder than the reviewers did.
  - Ferrari "about 8.5" and the Haiku-Chair rerun, the other five calibration races, the publish/site check: not done in
    this pass.
  Owner: read run 18 (Bahrain) and decide whether you would publish it; decide on team anchors.
