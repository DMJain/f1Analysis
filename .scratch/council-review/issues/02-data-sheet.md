# 02: Data sheet with fact IDs

**What to build:** For any round, code builds a data sheet from the existing fetchers, caches and compute: the facts the timing data settles, each with a stable ID (unique within the run), a kind, a value and a source (timing, or research with a URL once research adds facts). It follows the framework's data hygiene rules (§12) and car potential (§2.3). The owner can open it in the admin. Spec: "Data sheet", stories 14–21; framework §2.3, §11, §12.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] One classification per session (qualifying, sprint qualifying, sprint, race), every position labelled `on_track`, `after_disqualification` or `after_penalty`; grid with the reason for any difference from qualifying.
- [ ] One lap-counting convention (the leader's lap, as the timing data counts it) used for stops, incidents and SC/VSC/red-flag periods.
- [ ] Pit stops exclude safety-car drive-throughs and penalty drive-throughs; each stop has lap, time and an empty `owner` field for research to fill.
- [ ] Car potential per team: one-lap rank and long-run rank as position ranges, the setup-bias flag; teammate gaps in qualifying and race pace; laps of green-flag running per driver; pit-stop and reliability guides (§6).
- [ ] "What if" gaps: code can answer "gap between A and B at lap N" and "would a stop at lap N have kept position" from summed lap times; the sheet includes these for every lead change and SC/VSC period.
- [ ] Where timing data doesn't cover a fact (2010 pit stops, pre-2018 tyres), the sheet records it as missing, so research knows what to fill. Facts research adds later are marked `research` with URLs.
- [ ] Shown in the admin run view as a readable table grouped by session and driver (a simple view; the full review UI is ticket 12).
- [ ] Tests through the run seam with recorded data: 2010 Bahrain (no pit data: stops marked missing), a sprint weekend (2021 São Paulo shape: all four sessions), a disqualification from qualifying (positions labelled, grid reason given), a safety-car drive-through not counted as a stop, a red flag (periods recorded), a lapped car, a driver who did not start. IDs are stable when the same data is built twice.
