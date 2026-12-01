# 05: Weekend research and ledgers

**What to build:** One research stage per round builds the round folder's research: the weekend dossier, every source page it used saved as text, the incident ledger, the luck ledger, the owner of every strategy call, missing facts the data sheet asked for (pre-2018 stops and tyres, weather, damage), and the stewarding decisions with precedents. It's one agentic session with web tools and parallel subagents, under a 4-minute budget. Code validates what comes back. Spec: "Research outputs", stories 22–34; framework §2.4, §5, §8, §10, §15.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] The research role gets the data sheet (including its list of missing facts), the season dossier when present, the §2.4 checklists, the §10/§15 rules and the owner's observation as a hint. It returns, schema-checked:
  - dossier claims (statement, kind, tier, URLs, subject)
  - incident ledger (lap, drivers, what happened, fault split in 10% steps, source)
  - luck ledger (driver, positions gained or lost, cause, lap)
  - call owners (stop or tyre call, team or driver or unknown, evidence)
  - filled missing facts (added to the data sheet as `research` facts with URLs)
  - stewarding decisions (decision, session, lap, drivers, precedents each with a date and URL)
- [ ] Every source page used is saved as text in the round folder, named so a claim's URL maps to its file.
- [ ] Code drops claims backed only by blocklisted sources, rejects precedents dated on or after the race, marks fault splits without a source as low confidence, and logs every drop.
- [ ] The luck ledger must list gains as well as losses; code flags a ledger with no gains in a round that had a safety car, red flag or retirements ahead of finishers, and the stage retries once with that note.
- [ ] A fact research gives that contradicts a timing fact is not added; the timing fact wins and the conflict is logged.
- [ ] Tests through the run seam with the fake AI CLI, using facts from `calibration/verdicts.md` as recorded research answers:
  - 2011 Canada: red-flag tyre-change gains appear in the luck ledger.
  - 2021 Abu Dhabi: a precedent from 2022 is rejected; Bottas left out under the SC is a team call.
  - 2010 Bahrain: pit laps filled as research facts.
  - A blocklist-only claim is dropped.
  - A research fact contradicting timing is refused.
  - A missing fault-split source is marked low confidence.
