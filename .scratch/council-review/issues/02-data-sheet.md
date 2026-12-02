# 02: Data sheet with fact IDs

**What to build:** For any round, code builds a data sheet from the existing fetchers, caches and compute: the facts the timing data settles, each with a stable ID (unique within the run), a kind, a value and a source (timing, or research with a URL once research adds facts). It follows the framework's data hygiene rules (§12) and car potential (§2.3). The owner can open it in the admin. Spec: "Data sheet", stories 14–21; framework §2.3, §11, §12.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] One classification per session (qualifying, sprint qualifying, sprint, race), every position labelled `on_track`, `after_disqualification` or `after_penalty`; grid with the reason for any difference from qualifying.
- [ ] One lap-counting convention (the leader's lap, as the timing data counts it) used for stops, incidents and SC/VSC/red-flag periods.
- [ ] Pit stops exclude safety-car drive-throughs and penalty drive-throughs; each stop has lap, time and an empty `owner` field for research to fill.
- [ ] Car potential per team: one-lap rank and long-run rank as position ranges, the setup-bias flag; teammate gaps in qualifying and race pace; laps of green-flag running per driver; pit-stop and reliability guides (§6).
- [ ] "What if" gaps: code can answer "gap between A and B at lap N" and "would a stop at lap N have kept position" from summed lap times; the sheet includes these for every lead change and SC/VSC period.
- [ ] Where timing data doesn't cover a fact (2010 pit stops, pre-2018 tyres), the sheet records it as missing, so research knows what to fill. Facts research adds later are marked `research` with URLs.
- [ ] Shown in the admin run view as a readable table grouped by session and driver (a simple view; the full review UI is ticket 12).
- [ ] Tests through the run seam with recorded data: 2010 Bahrain (no pit data: stops marked missing), a sprint weekend (2021 São Paulo shape: all four sessions), a disqualification from qualifying (positions labelled, grid reason given), a safety-car drive-through not counted as a stop, a red flag (periods recorded), a lapped car, a driver who did not start. IDs are stable when the same data is built twice.

## Comments

- 2026-12-02: Built on branch `ticket-02-data-sheet` (`pipeline/src/f1pipeline/datasheet.py`, step `data_sheet`/`round` after compute, `GET /runs/{id}/data-sheet`, admin Data tab table). Decisions:
  - Fact IDs are `D` + a counter in build order (`D001`...); research findings keep `F<id>`, so they can't clash. Research facts added later continue the counter (`add_research`, source `research`, `urls` list, optional `fills` = the missing fact's ID).
  - Missing facts are facts with `source: "missing"`, `value: null` and a `note` saying what research must fill (2010 pit stops, pre-2018 stints, SC/VSC/red flags and green-flag laps without track status).
  - Lap convention: the leader's lap = laps the leader had completed when the car completed that lap (own lap unless lapped); laps facts keep `own_lap` too. Gaps (`gap`, `stop_keeps_position`) compare both cars' own lap N (same distance), summed from the race segment start (red-flag restart).
  - Labels: a driver disqualified (race control "DISQUALIFIED", FastF1 result status, or Jolpica `D`/`E`) is `after_disqualification`, as are cars that moved up exactly by the disqualified cars ahead; any other difference from the on-track order is `after_penalty`. Pre-2018 a qualifying exclusion without race-control data shows as `after_penalty`. Without on-track data (a sprint with no timing) positions are `on_track` with `on_track_checked: false`.
  - On-track orders: qualifying-style sessions from times (deepest session, then time); race from laps completed then summed time; sprint from the sprint timing's last-lap positions.
  - Sessions: the fetch also asks FastF1 for Q, the sprint (2021 identifier `SQ`, the old name; else `S`) and sprint qualifying (`SS` 2023, `SQ` 2024+), and the adapter returns session results. On 2021-22 sprint weekends there is no separate sprint qualifying: Friday qualifying sets the sprint grid and the sprint sets the race grid (the "four sessions" test uses the 2023 shape; the 2021 São Paulo shape is the disqualification test).
  - Stops are checked against the tyre stints: a pit visit without a tyre change is a `pit_passage` (`safety_car_drive_through`, `penalty` when race control says a drive-through/stop-go was served, else `no_tyre_change`), not a stop. 2011-17 stops can't be checked (`checked_against_tyres: false`).
  - Pit loss for what-ifs is measured: in-lap + out-lap minus two median green laps, median over green-flag stops (shortcut: also used under SC/VSC). What-ifs: every lead change (gaps before and after) and, for each SC/VSC period, every running car's "would a stop at its first lap keep position". No stop question for red flags.
  - Car potential ranges use compute's ranks with the existing 2r-1..2r shortcut; the pit-stop guide follows the §6 numbers; the reliability guide lists retirements whose status isn't a driver or contact cause and leaves fault to research.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
