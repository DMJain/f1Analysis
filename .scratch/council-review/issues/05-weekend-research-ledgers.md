# 05: Weekend research and ledgers

**What to build:** One research stage per round builds the round folder's research: the weekend dossier, every source page it used saved as text, the incident ledger, the luck ledger, the owner of every strategy call, missing facts the data sheet asked for (pre-2018 stops and tyres, weather, damage), and the stewarding decisions with precedents. It's one agentic session with web tools and parallel subagents, under a 4-minute budget. Code validates what comes back. Spec: "Research outputs", stories 22–34; framework §2.4, §5, §8, §10, §15.

**Blocked by:** 03

**Status:** resolved

- [x] The research role gets the data sheet (including its list of missing facts), the season dossier when present, the §2.4 checklists, the §10/§15 rules and the owner's observation as a hint. It returns, schema-checked:
  - dossier claims (statement, kind, tier, URLs, subject)
  - incident ledger (lap, drivers, what happened, fault split in 10% steps, source)
  - luck ledger (driver, positions gained or lost, cause, lap)
  - call owners (stop or tyre call, team or driver or unknown, evidence)
  - filled missing facts (added to the data sheet as `research` facts with URLs)
  - stewarding decisions (decision, session, lap, drivers, precedents each with a date and URL)
- [x] Every source page used is saved as text in the round folder, named so a claim's URL maps to its file.
- [x] Code drops claims backed only by blocklisted sources, rejects precedents dated on or after the race, marks fault splits without a source as low confidence, and logs every drop.
- [x] The luck ledger must list gains as well as losses; code flags a ledger with no gains in a round that had a safety car, red flag or retirements ahead of finishers, and the stage retries once with that note.
- [x] A fact research gives that contradicts a timing fact is not added; the timing fact wins and the conflict is logged.
- [x] Tests through the run seam with the fake AI CLI, using facts from `calibration/verdicts.md` as recorded research answers:
  - 2011 Canada: red-flag tyre-change gains appear in the luck ledger.
  - 2021 Abu Dhabi: a precedent from 2022 is rejected; Bottas left out under the SC is a team call.
  - 2010 Bahrain: pit laps filled as research facts.
  - A blocklist-only claim is dropped.
  - A research fact contradicting timing is refused.
  - A missing fault-split source is marked low confidence.

## Comments

- 2026-12-02: Implemented on branch `ticket-05-weekend-research` (stage `weekend_research` between `data_sheet` and `council`; module `f1pipeline.weekend`, claim shape, blocklist filter and IDs in `f1pipeline.claims`, merged with ticket 04's). Decisions:
  - Source pages: the research role reads pages only through the source gate's `fetch` MCP tool (WebFetch stays disallowed), and the gate now saves every page it serves as text in the round folder (`--folder`): `sources/<first 16 hex of sha256(url)>.txt` (`source_gate.page_file(url)`), with a `URL:` / `Title:` / `Published:` header. A redirected page is saved under both URLs. No second fetch, the saved text is exactly what the AI read, and stage tests never touch the network (the fake CLI never fetches; `ran(pages=...)` pre-reads pages through the gate). After the call, code maps every cited URL to its file in `sources/index.json`; a URL the research cited without reading is kept but mapped to null and logged.
  - The gate still refuses blocklisted and opinion-type pages at fetch time. The spec removes the gate as a *fetch filter* in the sense of validating findings against the fetch log; refusing blocklisted pages is the same §15 rule, so it stays as a first line, and code still drops blocklist-only claims afterwards.
  - Research facts are added to a copy of the data sheet with `datasheet.add_research` (IDs continue the D counter). The stage's `store` writes the merged sheet to `data_sheet.json` in the round folder; the council reads `weekend.sheet(data_sheet, weekend_research)` and hashes that, so a changed research fact re-runs it. `GET /runs/{id}/data-sheet` still returns the timing sheet (admin can show research facts from the stage output later).
  - Contradiction rule: a research fact whose kind, subject and session match a timing fact is never added. If any timing fact agrees (dict values: every key both have is equal), it is logged as already in timing; otherwise it is refused as contradicting those timing fact IDs, logged, and the timing fact wins.
  - The research role sees the sheet minus the per-driver lap-by-lap facts (size; they don't help web research) and the missing facts listed separately. Hints = the owner's observation lines plus fact feedback (`ctx.facts`), so fact feedback re-runs research only. Non-fact feedback and calibration notes don't reach research.
  - Season dossier: the stage reads ticket 04's `season_dossier` stage output (also `season_dossier.json` in the round folder) and passes it in full. Claims use 04's `claims.CLAIM` (with `date`) and `claims.keep` (refuses blocklisted and opinion-type URLs); the stage logs each refused URL and dropped claim, and `claims.numbered` gives the IDs.
  - Errors the AI can fix (unknown driver ids, fault split not adding to 100, `fills` not a missing fact ID) go back once through the role runner's check; a second failure fails the stage (resumable). The luck check is separate: no gains in a round with a safety car, red flag (timing or research neutralisation facts) or a retirement running ahead of a finisher (a retirement with no lap data counts) asks once more with a note; if the second answer still has no gains the ledger is kept and flagged (`luck_flag`, logged), not failed.
  - Precedents dated on or after race day are rejected; precedents and other sources on the blocklist are removed. A fault split whose source is missing or blocklisted is kept with `confidence: low` (else `sourced`). Every drop or change is in the stage output's `log` as {what, item, reason}.
  - IDs: dossier claims W001, incidents I001, luck L001, call owners C001, stewarding rulings R001 (S left for the season dossier).
  - The research call is granted WebSearch, Task (parallel subagents) and the gate fetch tool. shortcut: `Task` is Claude Code's subagent tool name; check it in the live pilot and on other CLIs.
  - Tests use calibration facts on the six-car test grid (Race): 2011 Canada's never-pitted red-flag gainers are albon and sargeant; 2021 Abu Dhabi's Bottas team call is perez's; 2010 Bahrain's pit laps 15/16/17 go to verstappen/perez/leclerc and fill the missing pit-stop fact D029.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
