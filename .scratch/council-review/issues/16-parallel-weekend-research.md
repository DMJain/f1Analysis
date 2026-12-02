# 16: Weekend research in parallel calls

**What to build:** Split the weekend research stage into a few parallel Haiku calls so it fits a steady ~2 minutes. Today it is one call that runs every web search in sequence and writes the dossier claims, the four ledgers and the research facts in one answer. Spec: "Stages and time budget"; ticket 05.

**Blocked by:** none

**Status:** needs-triage

Measured live (2026-12-02, Haiku `--effort low`, 9-17 searches, 18-33k output tokens a call):

| Run | Round | weekend_research |
| --- | --- | --- |
| 15, 18, 19, 20 | 2010 Bahrain, Abu Dhabi | 89-157 s |
| 21 | 2010 Abu Dhabi | first attempt passed 240 s, second 127 s |
| 23 | 2012 Canada | passed 240 s twice: the run failed |
| 28 | 2012 Canada | 323 s (budget raised to 360 s) |

It is now the slowest stage and the one that can push a round past 15 minutes.

Options to weigh (not decided):
- [ ] Two or three calls at once: (a) incidents, stewarding and luck; (b) call owners, pit stops and stints, (c) dossier claims. Code numbers the IDs after merging, as it does now.
- [ ] Fetch the race's report pages once in code (the source pages are already saved) and give them to every call, so the calls search only for what the pages don't cover.
- [ ] Re-measure, then bring the stage budget back from 360 s towards the spec's 240 s.
