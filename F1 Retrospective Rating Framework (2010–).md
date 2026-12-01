# F1 Retrospective Rating Framework (2010–)

Nov 22, 2026 · @Darshan

## 1. Scoring flow

Each score starts from the result the driver or team actually controlled. It then moves up for difficulty overcome and down for mistakes, all judged against the Benchmark (§3).

1. **Fill the context card** (§2) before looking at scores or opinions.
2. **Neutralise uncontrollable events** (§2) in both directions: bad luck is removed, and so is good luck.
3. **Set Expected** (pace model, §2) and **Ceiling** (Benchmark, §3) as position ranges.
4. **Take the starting point** from the controlled result (table below).
5. **Add** for difficulty: beating Expected on merit, strong racecraft, managing damage or problems.
6. **Deduct** for mistakes: impact × fault share (§5).
7. **Eye test**: ±1 maximum, with a written reason.

| Controlled result | Starting point | Can rise to |
| --- | --- | --- |
| Win | 8 | 10 (clean, contested, at Ceiling) |
| Clearly beat Expected on merit | 7.5 | 10 |
| Matched Expected | 6.5 | 8 |
| Below Expected | 5 or lower, by size of gap | 6.5 |

**Inherited wins** (won only because faster cars hit trouble the driver didn't cause) still start at 8. They earn additions only if the driver also matched the leaders' pace (race pace no slower than theirs; unknown pace counts as not matched).

**Expected wins:** if Expected was P1 and the teammate finished close behind (P2), the win starts at 7.5. Wins against a faster car or a strong teammate keep 8 and can earn additions.

**On-course result rule:** a self-inflicted loss starts from the result the driver was on course for, then takes the §5 deduction once. An uncontrollable loss starts from the on-course result with no deduction. A mistake is never counted twice. The win checks above use this same controlled result: a driver on course for the win counts as the winner.

**Below Expected, by gap** (positions below the bottom of the Expected range): 1–2 → 5 · 3–4 → 4.5 · 5–6 → 4 · 7+ → 3.5. Mistake deductions come on top.

**Addition sizes** (starting values, to tune in the pilot). The value inside each range is a judgment of how the weekend actually went, with a written reason:

| Addition | Range |
| --- | --- |
| Beat Expected on merit | +0.5 per position above the top of the Expected range, max +1.5 |
| Racecraft (attacking, defending, battle management) | 0 to +1 |
| Managing damage or a car problem | 0 to +1 |
| Tyre & energy management, adaptability, racing IQ | 0 to +0.5 each |

Additions stop at the "Can rise to" cap. The eye test is applied after the cap and may pass it, by ±1 at most, with a written reason.

**Qualifying and sprint** use the same table: for qualifying the controlled result is the grid slot vs the one-lap Expected range, and pole counts as the "Win" row. The sprint uses the race rows.

## 2. Context card

The card is filled before rating. It separates what a driver or team controlled from what happened to them, and sets Expected from several pace signals rather than gap to pole alone.

### 2.1 Base context

| Layer | Fields |
| --- | --- |
| Era / regs | 2010 refuelling ban · 2011 Pirelli, DRS, KERS · 2014 hybrid V6 · 2015 VSC introduced · 2017 wider cars · 2021 cost cap · 2022 ground effect · 2026 new PU and aero |
| Car | Pace rank, upgrades, track-type fit, works vs customer PU |
| Driver | Rookie, new team, substitute, grid penalty, illness or injury, seat pressure |
| Event | Weather, SC / VSC / red flags, track type, new circuit, sprint format |
| Stakes | Championship position, what was needed, points system that year |
| Team dynamics | Team orders, No.1 / No.2 status, strategy split between cars |

### 2.2 Uncontrollable events

Each event gets logged with its effect in positions or time, then neutralised for the party that didn't cause it.

| Event | Driver treatment | Team treatment |
| --- | --- | --- |
| Hit by another car (fault split per §5) | Neutralise in proportion: the other driver's fault share of the loss is removed; the driver's own share is deducted via §5 | Not counted against the team |
| Mechanical failure | Neutralised; rate laps completed | Counted against the team if in its control (§6) |
| Team error (slow stop, wrong call, unsafe release, wrong tyres) | Neutralised | Counted in full |
| Safety car / red-flag timing | Neutralised: positions lost **or gained** purely by timing are removed | Strategy reaction is still judged |
| Debris puncture, blocked in qualifying, weather timing | Neutralised | Reaction still judged |
| Team orders | Neutralised; note pace shown before the order | Judged under driver management |

The reaction to an event is always rated: how the driver recovered, how the team adapted.

**Safety-car credit:** a gain from the driver's own call is rated for the driver; a gain from the team's call goes to team strategy; pure timing luck is neutralised.

**Ignored team orders:** the driving is rated on merit. The disobedience is flagged in the driver's rating notes, and under driver management for the team.

### 2.3 Pace model (sets Expected)

Gap to pole alone misleads, because a car can be set up for qualifying or for the race. Expected combines these signals:

| Signal | What it shows |
| --- | --- |
| Qualifying gap to pole and to teammate, per session | One-lap potential |
| Race long-run pace: median clean-air laps per compound, fuel-corrected | True race potential |
| Practice long runs | Pre-race race pace |
| Speed trap vs sector times | Setup direction: low drag vs high downforce |
| Tyre degradation rate | Whether pace was sustainable |
| Teammate deltas | Driver vs car |

**Pace corrections:** fuel effect set per track (≈0.03s per kg is a common rule of thumb, approximate), plus tyre age and track evolution. Clean air = more than \~2s behind the car ahead. Starting values, to tune in the pilot: race fuel load 100 kg, burnt evenly over the race; a pace signal needs at least 5 clean laps, otherwise it is unknown; a gap of 2 or more ranks between qualifying and race pace sets the setup bias flag.

**Setup bias flag:** compare the car's qualifying rank with its race-pace rank.

- Qualifying-biased: a fall in the race is partly expected.
- Race-biased: a weak qualifying is partly a choice. Judge qualifying against what that setup allowed, using the teammate on the same setup.
- Balanced.

**Expected** is a position range. For race ratings it leans on race pace, and for qualifying ratings on one-lap pace.

**Separating driver from car:** car pace comes from **both** drivers (the faster of the two per session) plus the car's season form, never from one driver's laps alone.

**Teammate strength adjustment:** beating a weak teammate is worth less than beating a strong one. Build a teammate strength rating by linking teammate comparisons across seasons.

## 3. Benchmark persona

The Benchmark is the best humanly possible execution with no error allowance. It sets the Ceiling. Human allowance is applied later, when scoring mistakes (§5), never by lowering the Benchmark.

**Benchmark Driver:** perfect execution within real human limits, in that exact car, with those tyres, that information and that grid slot.

**Benchmark Team:** the optimal strategy and operations, using only the data visible at that moment.

Limits the Benchmark must respect (otherwise it becomes a robot):

1. **Information:** only what was knowable then. No hindsight.
2. **Physical:** g-load, heat and humidity, visibility, mirrors, radio lag, fatigue.
3. **Car:** pace, damage, PU modes, upgrade state, the setup chosen.
4. **Tyres and energy:** degradation, allocation, fuel and battery limits.
5. **Rules:** track limits, driving guidelines, team orders in force.
6. **Racing:** overtaking difficulty (§4.2). A faster car is not automatically a pass.
7. **Probability:** a call is judged on its expected value at the time, not on how it turned out.

**Output per race (feeds the video's "what should have happened" segment):**

- Ceiling as a position range per driver and team
- The ideal decisions: tyre calls, stop laps, when to attack or yield, when to save tyres
- Where the real driver or team diverged, and what it cost

## 4. Driver categories

A category is rated only if it was relevant that weekend; otherwise it is N/A, not zero. Racecraft is judged as context-adjusted quality, not a count of passes.

### 4.1 Categories

| Category | What it measures | Key evidence |
| --- | --- | --- |
| Qualifying | One-lap extraction vs the car's potential under its setup | Teammate gap, gap vs pace model, session progression |
| Start & lap 1 | Launch, positioning, avoiding chaos | Positions gained/lost, avoidable contact |
| Race pace | Speed per stint, in clean air and traffic | Fuel-corrected laps vs teammate on same tyre and tyre age |
| Tyre & energy management | Making tyres, fuel and battery last without losing pace | Degradation curve, stint length vs others |
| Racecraft: attacking | Quality and timing of overtakes (§4.2) | Classified overtakes, attempts, opportunities missed |
| Racecraft: defending | Holding position cleanly and efficiently | Positions held, time lost while defending |
| Battle management | Choosing which fights to take | Time cost of battles vs result gained (§4.2) |
| Adaptability | Wet or changing conditions, damage, restarts | Lap times through transitions, restart gains |
| Racing IQ | Reading the race, input on strategy | Radio requests, calls that proved right on the info available |
| Execution | Mistakes | §5 |

**Not rated per race:** setup work and development feedback can't be seen from outside. They show only indirectly, through season trends and teammate comparisons.

### 4.2 Racecraft in context

**Classify every position change** before scoring. Only merit passes earn full credit.

| Type | Credit |
| --- | --- |
| On-track merit pass (similar tyres, no large car advantage) | Full |
| Pass with a big tyre or pace offset | Partial: the expected pass done cleanly and quickly |
| DRS-assisted on an easy DRS straight (from 2011; within 1.0s of the car ahead on the lap before) | Partial |
| Pit-cycle, team order, or gifted by a rival's mistake | None |
| Lap-1 gains | Rated under Start & lap 1 |

**Overtaking difficulty factors** decide whether a pass "should" have happened:

- Track: overtaking difficulty at the circuit (Monaco vs Bahrain)
- Straight-line speed: a slower car with a top-speed advantage can be near impossible to pass
- DRS trains: a car with DRS from the car ahead cuts the attacker's advantage
- Dirty air: worse in 2017–2021 cars than 2022 ground-effect cars, though part of the 2022 gain faded by 2023–24
- Teammates or allied cars ahead working together
- Tyre state and pace delta: the delta needed to pass varies by track and era; use a per-track overtaking difficulty rating built from historical merit passes at that circuit in that era
- Defender's skill and the risk of contact in that title situation

**Battle management.** Credit good choices and deduct poor ones:

- Credit: letting a much faster car through to protect tyres or the race; waiting for a better moment; a clean, decisive move.
- Deduct: a long fight with a car on a different strategy that cost more time than it gained; defending so hard the pack behind closes in; holding back when the pass was on.
- Measure: time lost per lap during the battle vs pace before and after.

**Missed opportunities** count only when the Benchmark could clearly have made the move under these factors.

## 5. Fault split and mistake impact

Fault is split as any percentage that adds up to 100% across those involved, in 10% steps (e.g. 60/40, 70/30, 85/15). Deduction = impact band × fault share × stakes.

### 5.1 Deciding the split

| Factor | Question |
| --- | --- |
| Initiating action | Who made the first error or the move that set it off? |
| Avoidability | Could each party reasonably have avoided it at racing speed? |
| Reaction | Was each response reasonable, or did it add a mistake of its own? |
| Rules | What do the sporting regulations and the driving guidelines in force that year say? |
| Chain effect | If A's error provoked B's error, A takes the larger share, but B keeps a share for their own misjudgement |

Stewards' verdicts are an input, not the answer (§8). A self-inflicted solo error is 100% on that driver.

### 5.2 Impact bands (deduction at 100% fault)

| Impact | Typical case | Deduction |
| --- | --- | --- |
| Minor | Lock-up or small off, no position lost | 0.25–0.5 |
| Moderate | Spin or off that cost 1–2 positions or recoverable time | 0.5–1.5 |
| Major | Damage or a mistake that cost a podium or a big points haul | 1.5–3 |
| Severe | DNF or a lost win | 3–5 |

**Stakes multiplier:** ×1.0 normally, up to ×1.25 when the mistake swung a title fight.

**Human allowance:** softens a deduction only for listed, verified conditions: sudden rain or changing grip (−25%), confirmed damage or car problem (−25 to −50%), confirmed illness or extreme heat (−25 to −50%). Combined cap −50%. Starting values, to test in the pilot. The Benchmark doesn't change.

**Teammate incidents:** each driver's deduction also reflects the cost to the team (lost points, lost win), not only their own result.

**Pattern rule:** a repeated mistake type across a season is flagged in the season rating as a weakness (starting value: the same mistake type 3 or more times in a season).

## 6. Team categories

Per race, a team is rated on execution against the Benchmark Team. Raw car pace is mostly a season-level grade.

| Category | Measures | Notes |
| --- | --- | --- |
| Strategy | Quality of calls on the info available at the time | Includes reacting to SC/VSC, weather and rivals; judged on process, not outcome |
| Pit stops | Speed and consistency vs **that era's** median | Slow stops logged with time lost |
| Race operations | Comms, release safety, correct tyres, team-caused penalties |  |
| Reliability | Failures the team controls | Customer-PU failures are only partly the team's fault |
| Car fit & upgrades | Setup suited to the track; did the upgrades deliver | Lower weight per race |
| Driver management | Team orders clear and fair, equal machinery | Note any unequal parts |

**Scoring:** each category is scored 1–10. Pit stops are scored from data against the era median: 6.5 at the median, ±2 per second the team's mean stop is faster or slower (the era median comes from that season's earlier rounds; round 1 uses that race's own field median). Reliability is 10 minus 4 per failure the team controls (a customer-PU failure counts half). These are starting values, to tune in the pilot. The other categories are judged from the evidence. The team score is the weighted mean (equal weights, car fit & upgrades at half weight), rounded to the nearest half point.

**Season-level context:** budget (before and after the 2021 cost cap), wind-tunnel allocation (2021 on), staff changes, works vs customer status.

## 7. Race categories

A race is rated on the quality of its racing and what was at stake. Chaos counts only when it produced genuine racing.

| Category | Measures |
| --- | --- |
| Fight for the win | Lead contested, lead changes, final gap |
| Battles through the field | Merit passes (§4.2), normalised by era: DRS from 2011 inflates counts |
| Unpredictability | Actual podium vs a pre-race expectation built only from grid, practice and form (never race pace) |
| Strategic intrigue | Different strategies, undercut/overcut battles |
| Stakes | Championship impact |
| Significance | Historic moments: first win, title decider, comeback drive |

**Pre-race expectation** (for Unpredictability): expected top 3 from grid (50%), practice long-run pace rank (25%, when available) and average finish over the last 5 races (25%).

**Scoring:** each category is scored 1–10 from the evidence; the race score is the equal-weight mean, rounded to the nearest half point.

The stewarding review (§8) is shown alongside the race score but doesn't change it.

## 8. Stewarding and controversy review

Every penalty, non-penalty and race-control decision that changed a result gets checked against precedent. A decision the rules permit can still be inconsistent.

**Process per decision:**

1. Rate the incident on its merits first (§5), before reading the verdict.
2. Find 2–3 comparable incidents, same season first, then nearby seasons. Fewer than 2 found: mark "insufficient precedent" and neutralise nothing. Steward panels change race to race, so note who sat on each.
3. Check the regulations and driving guidelines in force at the time.
4. Check procedure: was the decision applied the way the rules and past practice describe?
5. Classify the decision.

| Verdict | Meaning | Effect on ratings |
| --- | --- | --- |
| Consistent | Matches precedent and rules | Result stands |
| Too harsh | Heavier than precedent | Positions lost to the excess penalty are neutralised for the driver |
| Too lenient | Lighter than precedent | Positions gained from the leniency are neutralised |
| Missed | Should have been penalised, wasn't | Gain neutralised; flagged |
| Procedurally inconsistent | Allowed by the rules but applied unlike past practice | Effect neutralised for those affected; flagged in the race video |

**Post-session penalties:** the positions a verdict neutralises are limited to what the penalty actually moved, measured from the on-track order before it. Where that order isn't in the data (qualifying, sprint, or missing laps), nothing is neutralised and the decision is flagged.

**Bias log:** record every verdict with driver, team and nationality. A claim that stewarding favours any driver, team or nationality is only made when the log shows a consistent pattern across enough comparable cases. The same test applies to every team and nationality.

## 9. Scale

Scores use half points, from 1 to 10, with no cap on how many high scores a season can have.

| Score | Meaning |
| --- | --- |
| 10 | Flawless and extraordinary: beat the Ceiling, or hit it in exceptionally hard conditions |
| 9.5 | Flawless at the Ceiling |
| 9 | Near-flawless, a tiny margin left |
| 8–8.5 | Strong; small margins left or one minor error |
| 7–7.5 | Solid, did the job |
| 6–6.5 | Par, unremarkable |
| 5–5.5 | Below par |
| 3–4.5 | Poor: clear errors or well below Expected |
| 1–2.5 | Disastrous and self-inflicted |
| NR | Not rated: too little seen to judge (§11) |

**Ceiling caps** apply to race ratings only: a race result short of the Ceiling caps at 9, one at the Ceiling at 9.5, and only beating it (or hitting it in exceptionally hard conditions) reaches 10. Qualifying and the sprint have no Benchmark Ceiling; their §1 caps apply.

**Season-end check:** if high scores cluster, re-check the evidence behind them. Scores are never forced down to fit a quota.

## 10. Bias controls and source reliability

Data decides the score; opinion can only add context. Web research is filtered through source tiers so that sentiment and partisan claims don't move ratings.

### 10.1 Rating discipline

- **Data first, eye test second.** The eye test moves a score by ±1 at most, with a written reason.
- **Lock the rubric per season** before rating it.
- **Rate teammates side by side**, and confirm the machinery was equal.
- **Name-swap test:** would the score be the same with another driver's name?
- **One-line reason per score.** It doubles as the video script.
- **Watch for:** result bias, champion halo, fandom or nationality, recency, narrative ("his title year"), hindsight.

### 10.2 Source tiers

| Tier | Sources | Use |
| --- | --- | --- |
| 1. Official data | Timing data, FIA documents, stewards' decisions, results | Decides facts and scores |
| 2. Technical reports | Pirelli reports, team technical briefings, journalists' reporting with named sources | Fills data gaps; cross-check where possible |
| 3. Interested statements | Team and driver post-race quotes, team PR | Shows intent and claimed problems; needs Tier 1–2 support before it affects a score |
| 4. Opinion | Pundits, ex-drivers and champions, commentators, fans | Context only; never moves a score |

### 10.3 Web research rules

- **Fact vs claim:** log every web finding as a fact (verifiable) or a claim (someone's view).
- **Two independent sources** for any fact not in Tier 1.
- **Conflict of interest check:** note ties to a driver or team: former teammate, team ambassador, management, family, sponsor, broadcaster link.
- **Verify excuses:** a claimed car problem or damage needs data support (lap times, team confirmation, images).
- **Sentiment filter:** emotional language, legacy narratives and "he deserved it" framing are discarded.
- **Unresolved disagreement** between credible sources is shown in the video as uncertain, not settled.

## 11. Edge cases

| Case | Treatment |
| --- | --- |
| Out on lap 1, not at fault (other driver 100% at fault) | NR for the race; qualifying still rated. Partly at fault: rated, with the §5 deduction for their share |
| Mechanical DNF | Rate laps completed if enough to judge (suggested: ≥ 25% of race distance), else NR |
| Grid penalty | Expected comes from pace, not grid slot |
| Pit-lane start / setup change under parc fermé | Expected adjusted; note the reason |
| Rookie or substitute | Same scale, context shown; no grading on a curve. Rated only for the sessions they drove |
| Regular driver who drove no session | No rating for that weekend; the season view counts only weekends driven |
| Shortened or red-flagged race | Rate what was run; note reduced points |
| Sprint weekends | Sprint rated as its own session, feeding the weekend score |
| Weekend score | Normal weekend: race 70%, qualifying 30%. Sprint weekend: race 60%, qualifying 25%, sprint 15% (sprint qualifying folds into the sprint). N/A or NR sessions drop out and the rest are scaled back to 100%; then round to the nearest half point |
| Season rating | Median, peak performances and consistency, with the §5 pattern flags; not a plain average |
| Points-system changes | Fastest-lap point 2019–2024, sprints from 2021, double points Abu Dhabi 2014: feed the stakes and impact factors |

## 12. Per-race data checklist

This is the list of what to collect for every race. APIs come first, and the web fills gaps under the §10 rules. FastF1 detailed timing covers 2018 on; 2010–2017 needs more web research.

| Data item | Feeds | Source |
| --- | --- | --- |
| Grid, results, status / retirement reason | Scoring flow, edge cases | Jolpica API |
| Qualifying times per session (Q1/Q2/Q3) | Pace model, qualifying | Jolpica; FastF1 (2018+) |
| Lap times, every lap | Race pace, battles, overtakes | Jolpica; FastF1 (2018+) |
| Lap-by-lap positions | Overtake classification, battles | Jolpica lap data (position every lap, back to 1996); FastF1 (2018+) for detail |
| Pit stops: lap, stationary / pit-lane time | Pit stops, strategy | Jolpica (pit data from the early 2010s; confirm the first season covered); Tier 2 reports for stationary times |
| Tyre compounds and stints | Tyre management, strategy, pace model | FastF1 (2018+); Pirelli race reports (web) before |
| Sector times, speed traps | Setup bias flag | FastF1 (2018+); FIA timing documents / web before |
| Practice long runs | Pace model | FastF1 (2018+); web analysis before |
| SC / VSC / red-flag periods | Uncontrollable events, strategy | FastF1 track status (2018+); race reports (web) before |
| Weather, track temperature | Event context, adaptability | FastF1 weather (2018+); web before |
| Race-control messages, track limits | Stewarding review | FastF1 (2018+); FIA documents |
| Stewards' decisions, penalties | Fault split, stewarding review | FIA event documents; press reports for older seasons |
| Championship standings before the race | Stakes | Jolpica |
| Upgrades, setup direction | Car context, setup bias | Team and journalist reports (Tier 2–3) |
| Damage, illness, car problems | Uncontrollable events, human allowance | Team statements verified against data (Tier 3 → 1–2) |
| Team radio | Racing IQ, team orders, operations | Broadcast and F1 media (web) |
| Team orders, No.1 status | Team dynamics, driver management | Radio plus reporting (web) |
| Incident footage | Fault split, overtake classification, eye test | Video highlights |
| Regulations and driving guidelines that year | Fault split, stewarding review | FIA regulations archive |

## 13. Data sources by year

The sources below cover every season from 2010. Coverage gets thinner the further back you go, so 2010 needs the most web work and 2023+ the least. None of them need an API key.

### 13.1 Databases and APIs

| Source | Seasons | What it gives | Notes |
| --- | --- | --- | --- |
| [Jolpica F1 API](https://github.com/jolpica/jolpica-f1) | 1950–now | Results, grid, qualifying, standings, lap times with position per lap (1996+), pit stops (2011+) | Free, no key; drop-in successor to Ergast (shut down at the start of 2025). Base: `https://api.jolpi.ca/ergast/f1/`. Pit "duration" is pit-lane time, not stationary time. Some docs say pit data starts 2012: check 2011 coverage |
| [FastF1](https://docs.fastf1.dev/data_reference/index.html) (Python) | 2018–now | Lap and sector times, speed traps, tyres and stints, track status (SC/VSC), weather, race-control messages, telemetry, position | Free; uses F1 live timing. Before 2018 it only passes through Jolpica data |
| [OpenF1 API](https://openf1.org/docs) | 2023–now | Laps, positions, intervals, stints, pit stops, team radio, race control, weather, telemetry | Historical data free, no key. Live data is paid (not needed) |
| [F1DB](https://github.com/f1db/f1db) | 1950–now | All-time database: results, grids, standings, pit stops, fastest laps, drivers, teams, circuits | Free download (CSV, JSON, SQLite). Use to cross-check Jolpica |
| [TracingInsights data](https://github.com/TracingInsights/2026) | 2018–now | Processed telemetry, timing, weather, race-control files per season | Built from the same F1 timing data as FastF1; useful backup |
| [FIA archived event pages](https://www.fia.com/events/fia-formula-one-world-championship/season-2014/2014-united-states-grand-prix-race-0) | Older seasons (e.g. 2014) | Official PDFs: race history chart, lap analysis, lap chart, pit stop summary, speed trap, max speeds, classifications | Key source for 2010–2017 speed traps and sector data. Check coverage season by season |
| [FIA documents portal](https://www.fia.com/documents/championships/fia-formula-one-world-championship-14/season) | 2019–now (plus 2015) | Stewards' decisions, penalties, parc fermé changes, scrutineering, classifications | Earlier decisions: FIA archived event pages, then Tier 2 press |
| [Pirelli press archive](https://press.pirelli.com/en/?h=1&t=f1) | 2011–now | Compound choices, race strategy reports, tyre data | 2010 used Bridgestone: tyre data for 2010 comes from race reports |
| [Formula1.com results archive](https://www.formula1.com/en/results.html/2014/races/905/austria.html) | 1950–now | Official results, qualifying, fastest laps, pit stop summaries | Cross-check only |
| [F1 TV archive](https://formula1.com/en/page/what-is-f1-tv-pro) | Varies | Full-race and highlight video for incidents and the eye test | Paid; regional limits. Use the world feed, not a national broadcaster's commentary |

### 13.2 Coverage by era

| Era | Fully covered by data | Gaps filled from FIA PDFs / web |
| --- | --- | --- |
| 2010 | Results, grid, qualifying, lap times and positions | Pit stops, tyres (Bridgestone), SC periods, weather, speed traps, stewards' decisions |
| 2011–2017 | + pit stops (pit-lane time) | Tyres and stints (Pirelli), SC/VSC periods, weather, sector times and speed traps (FIA PDFs), stewards' decisions (2015 on portal) |
| 2018–2022 | + full timing, tyres, track status, weather, race control (FastF1) | Stewards' decisions before 2019, upgrades, radio |
| 2023–now | + team radio, intervals (OpenF1) | Upgrades, setup direction, damage reports |

## 14. Context sources and exclusion list

Context comes first from official documents, then from technical reporting in several countries, so that no single country's media frames the story. Excluded sources are never used, even when quoted by another outlet.

Where this conflicts with §15, §15 wins: outlets below are used for news only, never analysis.

### 14.1 Approved sources

| Type | Source | Country | Tier (§10.2) | Use for |
| --- | --- | --- | --- | --- |
| Official | FIA documents and archived event pages | — | 1 | Decisions, penalties, timing PDFs, regulations |
| Official | Pirelli press releases (2011+) | Italy | 2 | Tyre choices, strategy reports |
| Official | Team press releases and technical briefings | Various | 3 | Claimed problems, upgrades: verify before use |
| Video | F1 TV archive, official F1 highlights (world feed) | — | 1 for what's visible | Incidents, eye test, overtake classification |
| Technical | Motorsport.com (incl. Giorgio Piola technical drawings) | International | 2 | Upgrades, technical context |
| Technical | Auto Motor und Sport | Germany | 2 | Technical and paddock reporting |
| Reporting | Motorsport-Total.com | Germany | 2 | Race and paddock reporting |
| Reporting | Formu1a.uno | Italy | 2 | Technical and race reporting |
| Reporting | SoyMotor | Spain | 2 | Race and paddock reporting |
| Reporting | RACER | USA | 2 | Race and paddock reporting |
| Reporting | Speedcafe | Australia | 2 | Race reporting |
| Reporting | Autosport, RaceFans | UK | 2 | Race reporting, historical race reports |
| Reference | Wikipedia race articles | — | 2 (only via its cited sources) | SC timelines and older-season gaps; always follow the citation |

### 14.2 Exclusion list

| Source | Reason |
| --- | --- |
| The Race (articles, videos, podcasts) | Editorial choice (owner's decision) |
| Sky Sports F1 (articles, analysis, commentary) | Editorial choice (owner's decision) |
| Fan forums, Reddit, social media posts | Unverifiable; official FIA/team accounts are the only exception |
| YouTube opinion and reaction channels | Opinion, not reporting |
| Betting, fantasy and tipping sites | Commercial interest in outcomes |
| Content farms and AI-rewritten aggregators | Copy other outlets without checking |

### 14.3 Balance rule

Every country's press tends to favour its own drivers and teams. So any outlet's claim about a driver or team from its own country needs support from Tier 1 data or an outlet from a different country. Wherever possible, a context claim cites sources from at least two different countries.

## Sources

- [Jolpica F1 — README](https://raw.githubusercontent.com/jolpica/jolpica-f1/main/README.md)
- [FastF1 — Jolpica-F1 API interface (Ergast shutdown)](https://docs.fastf1.dev/api_reference/jolpica.html)
- [FastF1 — data availability](https://docs.fastf1.dev/data_reference/index.html)
- [Jolpica data coverage by type (lap times 1996+, pit stops 2011+)](https://www.mintlify.com/TracingInsights-Archive/Stats/data-collection/overview)
- [pitlaneR docs (states pit stops 2012+)](https://benjackman.github.io/pitlaneR/articles/pitlaneR.html)
- [OpenF1 — docs](https://openf1.org/docs)
- [F1DB — GitHub](https://github.com/f1db/f1db)
- [TracingInsights — season data](https://github.com/TracingInsights/2026)
- [FIA documents portal](https://www.fia.com/documents/championships/fia-formula-one-world-championship-14/season)
- [FIA archived event page, 2014 US GP](https://www.fia.com/events/fia-formula-one-world-championship/season-2014/2014-united-states-grand-prix-race-0)
- [Pirelli press archive](https://press.pirelli.com/en/?h=1&t=f1)
- [Formula1.com results archive](https://www.formula1.com/en/results.html/2014/races/905/austria.html)
- [What is F1 TV](https://formula1.com/en/page/what-is-f1-tv-pro)

## 15. Sources: data, context and blocklist

Data comes only from official or community-maintained timing sources, and context only from primary documents and factual news. The blocklist below overrides §10.2: a listed source is never used for anything, even a fact. If a fact appears only there, mark it unverified.

**Supersedes:** where this section conflicts with §13 or §14, this section wins. Outlets in §14.1 are news-only (§15.2).

### 15.1 Data sources (whitelist)

| Source | Covers | Use for |
| --- | --- | --- |
| [Jolpica F1 API](https://github.com/jolpica/jolpica-f1) (`api.jolpi.ca/ergast/f1/`) | 1950 on: results, qualifying, grid, lap times with position per lap, pit stops, standings, retirement status | Backbone for every season |
| [FastF1](https://docs.fastf1.dev) (Python) | 2018 on: sectors, speed traps, tyres and stints, track status (SC/VSC), weather, race-control messages, telemetry | Pace model, tyre analysis, setup bias |
| [OpenF1 API](https://openf1.org/docs) | 2023 on, free historical data: laps, stints, pit stops, positions, intervals, race control, team radio, weather | Cross-check FastF1; team radio |
| [FIA documents](https://www.fia.com/documents) | Stewards' decisions, classifications, timing documents, car presentation (upgrade) submissions in recent seasons | Fault split, stewarding review, upgrades |
| FIA regulations archive | Sporting and technical regulations per year | Rules in force at the time |
| [Formula1.com results archive](https://www.formula1.com/en/results) | Official results, grids, pit stop summaries, fastest laps | Cross-check Jolpica |
| Pirelli F1 press releases | Compound allocation, race strategy and stint summaries | Tyre data, especially 2010–2017 |

**Access and rate limits (checked 29 Nov 2026):**

| Source | Key | Limit | How to avoid it |
| --- | --- | --- | --- |
| Jolpica API | None; API keys with higher limits not launched yet | 4 requests/s burst, 500/hour | Download the free **database dumps** (CSV, no key, released 14 days after upload) and query locally: zero API calls |
| Jolpica dumps, commercial use | Supporter API key, via the maintainers on Ko-fi | None stated | Needed if the series is monetised: the free tier is non-commercial |
| FastF1 | None | Built-in limits | Turn on its local cache; each session downloads once |
| OpenF1 | None for historical (2023+) | About 3/s, 30/min (third-party figure) | Paid tier is for live data only; FastF1 covers the same seasons |

### 15.2 Context sources

| Source | Allowed use | Tier |
| --- | --- | --- |
| FIA stewards' decision text | Incident facts, reasoning, precedent | 1 |
| FIA car presentation submissions | What each team upgraded, per event | 1 |
| Pirelli reports | Tyre behaviour, degradation, strategy options | 2 |
| News wires: Reuters, AP, AFP | Confirmed facts and direct quotes | 2 |
| Other F1 news outlets not on the blocklist | **News only**: direct quotes, confirmed facts. Never their analysis, opinion columns, ratings or "verdicts" | 2 |
| Wikipedia race articles | Pointer for 2010–2017 events (SC laps, weather); always confirm with another source | 2 |
| Team and driver statements, team press releases | Claimed problems and intent; must be verified against data | 3 |

### 15.3 Blocklist

Your editorial rule names three sources. To keep the filter neutral, the same rule is applied to every source of the same type, from any country.

| Excluded | Why excluded | Same type, also excluded |
| --- | --- | --- |
| **The Race** | Opinion-led incident and driver reviews | Driver ratings and end-of-season rankings from any outlet; "winners and losers" and "verdict" pieces |
| **Sky Sports F1** (incident and driver review) | Broadcaster punditry | Punditry and commentary from every broadcaster: Sky Sport Italia, Sky Deutschland, Ziggo Sport, Canal+, F1 TV commentary, and others |
| **AWS F1 Insights** | Black-box model outputs presented as fact | EA Sports F1 game ratings, betting odds, any score whose method isn't published |
|  |  | F1.com Power Rankings, team-boss driver votes, Driver of the Day (fan vote) |
|  |  | Quote-rewrite and aggregator sites: PlanetF1, GPFans, Sportskeeda, EssentiallySports |
|  |  | Ex-driver and pundit columns, podcasts and YouTube reaction channels, of any nationality |
|  |  | Social media, Reddit, fan forums, team and driver social posts (except as a pointer to an official document) |

### 15.4 Noise filter rules for the AI pipeline

1. **Domain blocklist first:** drop every result from a §15.3 domain before reading it.
2. **Content-type filter:** drop pages labelled opinion, column, analysis, podcast, ranking or ratings, or titled "verdict", "winners and losers", or "talking points".
3. **Facts need Tier 1, or two independent Tier 2 sources.** One outlet repeating another counts once.
4. **Quotes:** direct quotes only, attributed to a named person, confirmed by a second outlet or by the original video or transcript.
5. **Time window:** context comes from race-week reporting. Later retrospectives are opinion and are dropped.
6. **Log every source used** per race, with its tier, so each score can be audited.

### 15.5 Full blocklist for the pipeline

The AI drops these before reading. Every other media outlet is news-only (§15.2) and goes through the §15.4 content-type filter.

| Group | Blocked |
| --- | --- |
| Named by the series | the-race.com · skysports.com (F1 section) · AWS F1 Insights (aws.amazon.com/f1 and on-screen graphics) |
| Broadcaster punditry, all countries | Sky Sport Italia (sky.it) · Sky Deutschland (sky.de) · Ziggo Sport · Viaplay · Canal+ · DAZN · ESPN · Channel 4 · F1 TV commentary and shows |
| Quote-rewrite and aggregator sites | planetf1.com · gpfans.com · gpblog.com · sportskeeda.com · essentiallysports.com · thesportsrush.com · f1oversteer.com · totalmotorsport.com · grandprix247.com |
| Tabloids | express.co.uk · dailymail.co.uk · thesun.co.uk · mirror.co.uk |
| Ratings, rankings, votes | Any outlet's driver ratings or season top-10s · F1.com Power Rankings · team-boss driver votes · Driver of the Day · fan "rate the race" polls |
| Black-box scores | EA Sports F1 game ratings · betting odds sites · any score without a published method |
| Dramatised content | Netflix *Drive to Survive* and other docu-series |
| Opinion audio and video | Ex-driver and pundit columns, podcasts, YouTube reaction channels, any nationality |
| Social and forums | reddit.com · x.com / twitter.com · instagram.com · tiktok.com · facebook.com · fan forums · team and driver social posts |
| AI content farms | Unbylined, mass-produced articles with no named author or sources |

**Allowed exception:** official race footage from the Formula 1 and FIA YouTube channels, used only for incident footage, never their commentary.
