# 11: Calibration comparison

**What to build:** A tool, usable from the admin and from the command line, that compares any run with the calibration reference for its round: the six chat models' score tables in `calibration/` and the adjudicated `calibration/verdicts.md`. It reports per driver, team and the race: the run's score, the six-model median and range, the verdict where one exists, and whether the run is within one point. The same data becomes regression test data. Spec: "Calibration comparison", story 86.

**Blocked by:** 03

**Status:** ready-for-agent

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
