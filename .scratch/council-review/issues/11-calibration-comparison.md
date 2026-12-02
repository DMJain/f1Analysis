# 11: Calibration comparison

**What to build:** A tool, usable from the admin and from the command line, that compares any run with the calibration reference for its round: the six chat models' score tables in `calibration/` and the adjudicated `calibration/verdicts.md`. It reports per driver, team and the race: the run's score, the six-model median and range, the verdict where one exists, and whether the run is within one point. The same data becomes regression test data. Spec: "Calibration comparison", story 86.

**Blocked by:** 03

**Status:** resolved

- [ ] Parses the score table at the end of each calibration file (tab- or pipe-separated, as pasted), tolerating file-name typos already in the folder (`bharain`, `abu-dhani`, `copy`) and team-name variants ("Red Bull" vs "Red Bull-Renault"); driver names matched without accents and by surname within the round.
- [ ] Reads `calibration/verdicts.md` score verdicts ("about X" and ranges) per subject.
- [ ] Report: per subject, the run's score, median, range, verdict, and within or outside one point. Plus the share within one point, the run's mean offset from the median, and a list of the five biggest misses. NR handled (NR against a number is a miss unless the verdict says NR).
- [ ] Admin: on a run of a calibration round, a "Calibration" view shows the report. Rounds without calibration files show nothing.
- [ ] Extracts the facts settled in `verdicts.md` into a fixture that later tickets' tests use as recorded research answers and number-check cases.
- [ ] Tests:
  - parsing every file in `calibration/`: all 7 races, 6 models each, expected row counts
  - Bahrain 2010 median for Alonso is 8.5
  - run 5's recorded scores give 7 of 24 within one point
  - a missing calibration round shows nothing
  - an NR against a number counts as a miss

## Comments

- 2026-12-02: Implemented on branch `ticket-11-calibration`. Module `f1pipeline.calibration` (`tables`, `parse_verdicts`, `parse_facts`, `report`, `for_run`); API `GET /runs/{id}/calibration` (404 when the round has no calibration files, so the admin shows nothing); command line `uv run --directory pipeline python -m f1pipeline.calibration <run_id> [--data-dir DIR]`; admin round review gets a "Calibration" tab only on calibration rounds (`admin/app/runs/[id]/calibration.tsx`).
- **"7 of 24" does not reproduce; the test asserts 11.** Run 5 (2010 Bahrain, v3, the only rated v3; quoted scores Alguersuari 8.5, Bruno Senna 8, Rosberg 9, Hamilton 6.5, Petrov 3.5, Ferrari 7.5 all match) is copied from the local `data/f1.sqlite3` into `pipeline/tests/fixtures/run5_2010_bahrain_v3.json`. Against the six-model median of the weekend column (NR cells left out), |run − median| ≤ 1 holds for 11 of 24 (Alonso, Barrichello, Chandhok, Glock, di Grassi, Hülkenberg, Kobayashi, Kubica, Massa, Vettel, Webber; Chandhok, Hülkenberg and Kubica are exactly 1.0 off). Readings tried, none defensible as "the" rule giving 7: strict < 1 gives 8; run race score vs median race 5, vs weekend 5; mean instead of median 10; low/high median 12/13; run 1 (v1) 11. Only strict < 1 with Gemini 3.1 Pro or Hydrogen dropped gives 7, which uses five models, not six. The spec's and verdicts.md's "7 of 24" is most likely a miscount; the ten per-driver medians verdicts.md lists all match. Mean offset +0.48.
- "Within one point" is inclusive everywhere (report, share, tests), as decided for ticket 14.
- Report covers driver **weekend** scores, team scores and the race score (the tables' Weekend column; the run's driver `weekend` and team/race `race` rows). The share within one point counts drivers only; the five biggest misses rank drivers, teams and the race together by |offset| (an NR miss ranks as 10 off; ties by subject).
- NR: a run NR against a median is a miss unless the verdict says NR; a run score against an all-NR median is a miss too. The median and range leave NR cells out; the row shows how many models said NR.
- Verdicts: `within_verdict` is true when the run is within one point of the verdict range (low − 1 ≤ run ≤ high + 1), or both are NR. Verdict keys are surnames / one-word teams / "race"; parsed by regex from the **Scores** bullets ("X is about A( to B)", lists with "and", "X: session A, ...", "...: race NR"). Prose like "must not get 8" or "Ferrari's strategy score is 3 to 4" is ignored on purpose.
- Matching: drivers by surname without accents ("Jr." dropped), teams by the first word of the name before "-" ("BMW "/"Team " dropped), which also matches the run's ids (`red_bull`, `lotus_racing`, `toro_rosso`).
- Facts fixture for tickets 05/09: `pipeline/tests/fixtures/verdict_facts.json`, written by `python -m f1pipeline.calibration --facts`; a test keeps it equal to verdicts.md. Each fact: `id` ("2010-1-01", stable per round order), `season`, `round`, `text`, `uncertain` (*(uncertain)* or *(likely)*), `numbers` (as written, e.g. "2:01.5", "0.639"), `subjects` (driver surnames and team ids as in the round's tables, in order of mention).
- Not done: the admin view has no rendering test (admin has no page-test setup yet, ticket 12); checked by typecheck only.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
