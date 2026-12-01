# 14: Live end-to-end acceptance

**What to build:** Prove the whole system with real data, the real network and the real CLIs. No fakes, no manual steps between Run and review. This replaces the old pilot ticket (`.scratch/f1-analysis-system/issues/22-pilot-definition-of-done.md`). Spec: "Testing Decisions", Acceptance.

**Blocked by:** 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13

**Status:** ready-for-agent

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
