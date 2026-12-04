# F1 Retrospective Rating Framework (2010–)

Nov 22, 2026 · revised Dec 2, 2026 (council scoring, ADR 0004) · @Darshan

## 1. Scoring flow

A score is a judgment on the §9 scale of what the driver or team did with what they had. It is not built from a starting point plus additions: facts come first, then the judgment, and the reason says which facts decided it.

1. **Fill the context card** (§2) before looking at results or opinions.
2. **Fill the incident and luck ledgers** (§2.4): every incident with its fault split and source, and every position gained or lost to things the driver didn't control, **in both directions**.
3. **Set Car potential** (pace model, §2.3) and **Ceiling** (Benchmark, §3) as position ranges.
4. **Find the on-course result**: where the driver would have finished with the luck ledger removed.
5. **Judge the score** on the §9 scale from four parts, each named in the reason:
   - **Car potential**: where this car could realistically qualify or finish that weekend.
   - **Execution**: what the driver did with it: the lap, the start, race pace, tyres, racecraft, mistakes (§5).
   - **Difficulty**: conditions, damage, being out of position, pressure.
   - **Occasion**: see below. Most weekends have none.
6. **Check against the anchors** (§9): would this drive sit naturally next to the anchor for that score?
7. **Eye test**: the owner's ±1 at most, with a written reason. Never the AI's.

**On-course result rule:** an uncontrollable loss or gain is removed: the driver is judged on the result they were on course for. A self-inflicted loss is judged from the on-course result, with the mistake weighed once (§5). A mistake is never counted twice, and never again as negative Occasion.

**Inherited results:** a win or podium handed over by faster cars' trouble is judged as the on-course result (an inherited win from a clear P2 is a P2 drive). It rises above that only if the driver also matched the leaders' pace (unknown pace counts as not matched).

**Occasion** moves a score by at most ±0.5 and must be named:
- It applies only to a drive whose quality the stakes raised: a title decider, a first win earned on merit, a rain masterclass, holding off a much faster car with the race on the line. Negative: a self-inflicted collapse under that same pressure that is not already weighed as a mistake.
- It never applies to storylines, season statistics, reputation, sympathy, post-race demeanour, an ordinary podium, or a result luck created.
- It never takes a score past the Ceiling cap (§9), and never applies as a minus for failing something the review itself calls near-impossible.

**Sessions are judged separately.** Qualifying, sprint and race each get their own score against their own Car potential (one-lap for qualifying). The weekend score is a judgment of the whole weekend, not a fixed weighting (§11). Example: pole in a car that should have been fourth, then a race where the car fell back to where it belonged, is an outstanding qualifying, a race judged on what the car could hold, and a strong weekend.

**Rate the driver, not the car.** Beating Car potential is the heart of a high score; matching it is par (§9). A driver is never marked down for the car falling back to its level, and never marked up for a faster car's advantage.

**Teammates side by side.** Rank the grid by how well each driver used their car before giving numbers. A driver who clearly beat their teammate in equal machinery should not score below them without a named reason.

## 2. Context card

The card is filled before rating. It separates what a driver or team controlled from what happened to them, and sets Car potential from several pace signals rather than gap to pole alone.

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

### 2.3 Pace model (sets Car potential)

Gap to pole alone misleads, because a car can be set up for qualifying or for the race. Car potential combines these signals:

| Signal | What it shows |
| --- | --- |
| Qualifying gap to pole and to teammate, per session | One-lap potential |
| Race long-run pace: median clean-air laps per compound, fuel-corrected | True race potential |
| Practice long runs | Pre-race race pace |
| Speed trap vs sector times | Setup direction: low drag vs high downforce |
| Tyre degradation rate | Whether pace was sustainable |
| Teammate deltas | Driver vs car |

**Pace corrections:** fuel effect set per track (≈0.03s per kg is a common rule of thumb, approximate), plus tyre age and track evolution. Clean air = more than \~2s behind the car ahead. Starting values, to tune in the pilot: race fuel load 100 kg, burnt evenly over the race; a pace signal needs at least 5 clean laps, otherwise it is unknown; a gap of 2 or more ranks between qualifying and race pace sets the setup bias flag. Each lap is compared with the field's median on that same lap, so fuel load and track evolution cancel. A driver whose pace falls 2 s a lap or more behind their own earlier level from some lap to the end had a failure or damage: those laps are left out of the car's pace.

**Setup bias flag:** compare the car's qualifying rank with its race-pace rank.

- Qualifying-biased: a fall in the race is partly expected.
- Race-biased: a weak qualifying is partly a choice. Judge qualifying against what that setup allowed, using the teammate on the same setup.
- Balanced.

**Car potential** is a position range. For race ratings it leans on race pace, and for qualifying ratings on one-lap pace.

**Separating driver from car:** car pace comes from **both** drivers (the faster of the two per session) plus the car's season form, never from one driver's laps alone.

**Teammate strength adjustment:** beating a weak teammate is worth less than beating a strong one. Build a teammate strength rating by linking teammate comparisons across seasons.

### 2.4 Ledgers and checklist

Most wrong scores come from a wrong or missing fact, not a wrong judgment. So the facts are settled before anyone scores.

**Incident ledger:** every contact, off, spin, penalty, failure and damage, with lap, who was involved, the fault split (§5) and its source. A fault split without a source (stewards' wording, a driver's admission, footage, timing) is marked low confidence.

**Luck ledger:** for each driver, every position gained or lost to safety car, VSC or red-flag timing, attrition ahead, a rival's mistake, a team error, a failure or another driver's fault. Gains are listed as carefully as losses.

**Owner of each call:** every strategy call (tyre choice, stop lap, staying out) names who made it, the team or the driver, with evidence. If nobody can show whose call it was, it moves neither score and is marked unknown.

**Checklist, every driver:**

- Car potential on one lap and on long runs, and whether the car was qualifying- or race-biased
- Gap to teammate in qualifying and race pace, and whether the machinery was equal (engine age, upgrades, damage)
- On-track qualifying position vs grid, and any penalties, labelled (on-track, after disqualification, after penalty)
- Start tyre and why; the start and lap 1: positions gained or lost, and who caused it
- Each stop: lap, whose call, and whether under SC/VSC
- Every incident, with fault split and source; every penalty served and what it changed
- Luck gained and luck lost, in positions
- Damage, illness, practice time lost, reliability problems (claims verified against data, §10.3)
- Passes made with or without a tyre or DRS advantage, and how hard passing was here
- Role: team orders, wingman duties, tows; stakes in the championship or for the seat
- Laps of green-flag running (for NR, §11)

**Checklist, every team:**

- Car pace vs expectation; upgrades, rulings and setup direction
- Every strategy call, judged on what was known at the time
- Pit stops (stationary and pit-lane times) and race operations
- Reliability, in practice and the race
- Whether both cars got equal treatment and clear orders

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

Fault is split as any percentage that adds up to 100% across those involved, in 10% steps (e.g. 60/40, 70/30, 85/15). How much a mistake weighs is roughly impact band × fault share × stakes. This guides the Execution judgment (§1); it is not subtracted from a starting point.

Fault is for the driver's own driving and conduct only. A car that fails scrutineering, a part or engine change and its grid penalty, a mechanical failure or a pit-wall error is the team's: the driver's share is 0, the session is judged on what they did on track, and the drive back from it is difficulty in their favour. A fight the stewards take no action on is not a mistake unless a source shows the driver erred.

Every fault split names its source (stewards' wording, a driver's admission, footage, timing). Without one it is marked low confidence.

### 5.1 Deciding the split

| Factor | Question |
| --- | --- |
| Initiating action | Who made the first error or the move that set it off? |
| Avoidability | Could each party reasonably have avoided it at racing speed? |
| Reaction | Was each response reasonable, or did it add a mistake of its own? |
| Rules | What do the sporting regulations and the driving guidelines in force that year say? |
| Chain effect | If A's error provoked B's error, A takes the larger share, but B keeps a share for their own misjudgement |

Stewards' verdicts are an input, not the answer (§8). A self-inflicted solo error is 100% on that driver.

A split no source states, or one the team disputes (it blames the car), is low confidence: the mistake counts at half its band.

### 5.2 Impact bands (weight at 100% fault)

| Impact | Typical case | Weight, in score points |
| --- | --- | --- |
| Minor | Lock-up or small off, no position lost | 0.25–0.5 |
| Moderate | Spin or off that cost 1–2 positions or recoverable time | 0.5–1.5 |
| Major | Damage or a mistake that cost a podium or a big points haul | 1.5–3 |
| Severe | DNF or a lost win | 3–5 |

**Stakes multiplier:** ×1.0 normally, up to ×1.25 when the mistake swung a title fight.

**Human allowance:** softens a mistake's weight only for listed, verified conditions: sudden rain or changing grip (−25%), confirmed damage or car problem (−25 to −50%), confirmed illness or extreme heat (−25 to −50%). Combined cap −50%. Starting values, to test in the pilot. The Benchmark doesn't change.

**Teammate incidents:** each driver's mistake weight also reflects the cost to the team (lost points, lost win), not only their own result.

**Pattern rule:** a repeated mistake type across a season is flagged in the season rating as a weakness (starting value: the same mistake type 3 or more times in a season).

## 6. Team categories

Per race, a team is rated on execution against the Benchmark Team, including what it made of its car: both cars home at or above the car's level is part of execution. Raw car pace is mostly a season-level grade, so a fast car alone earns nothing. A category whose call or owner is unknown moves the score neither way, and a rival's failure that promoted the team's cars is never charged against clean execution.

| Category | Measures | Notes |
| --- | --- | --- |
| Strategy | Quality of calls on the info available at the time | Includes reacting to SC/VSC, weather and rivals; judged on process, not outcome |
| Pit stops | Speed and consistency vs **that era's** median | Slow stops logged with time lost |
| Race operations | Comms, release safety, correct tyres, team-caused penalties |  |
| Reliability | Failures the team controls | Customer-PU failures are only partly the team's fault |
| Car fit & upgrades | Setup suited to the track; did the upgrades deliver | Lower weight per race |
| Driver management | Team orders clear and fair, equal machinery | Note any unequal parts |

**Scoring:** each category is judged 1–10 from the evidence. Two have a data guide: pit stops sit around 6.5 at the era median, about ±2 per second the team's mean stop is faster or slower (the era median comes from that season's earlier rounds; round 1 uses that race's own field median), and reliability loses about 4 per failure the team controls (a customer-PU failure counts half). The team score is a judgment of the whole weekend on the §9 scale, informed by the categories (car fit & upgrades count for less), not a fixed mean.

**What a team is charged with:** strategy and pit-wall calls (wrong tyres, a missed SC stop, leaving a car out) are charged to the team and removed from the driver (§2.2). A driver's own crash does not lower the team score. A call whose owner can't be shown moves neither score and is marked unknown (§2.4).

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

**Scoring:** each category is scored 1–10 from the evidence; the race score is a judgment of the whole race on the §9 scale, informed by the categories, rounded to the nearest half point.

The stewarding review (§8) is shown alongside the race score but doesn't change it. A race decided by a disputed race-control call keeps a race score for its racing and carries a separate **integrity flag**.

## 8. Stewarding and controversy review

Every penalty, non-penalty and race-control decision that changed a result gets checked against precedent. A decision the rules permit can still be inconsistent.

**Process per decision:**

1. Rate the incident on its merits first (§5), before reading the verdict.
2. Find 2–3 comparable incidents **from before this race**, same season first, then earlier seasons. Later cases are never precedent. Fewer than 2 found: mark "insufficient precedent" and neutralise nothing. Steward panels change race to race, so note who sat on each.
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

**What was learned later** (an FIA review, a rule change the next season) is recorded in its own field, never used to judge the call, and stated in the review: "allowed by the rules at the time, applied unlike past practice, and changed afterwards" is a complete verdict.

**A race-control call that decided the result** (Abu Dhabi 2021 type): classify it against the rules and practice of that time; state what the normal procedure would have produced; neutralise its effect for every driver it moved, in both directions, so no driver's score is raised or lowered by it; rate each driver on their own driving. Loaded words ("robbed", "gifted") are kept out of verdicts; how it felt to fans may be told, framed as their reaction.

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
| 3–4.5 | Poor: clear errors or well below Car potential |
| 1–2.5 | Disastrous and self-inflicted |
| NR | Not rated: too little seen to judge (§11) |

**Ceiling caps** apply to race ratings only: a race result short of the Ceiling caps at 9, one at the Ceiling at 9.5, and only beating it (or hitting it in exceptionally hard conditions) reaches 10. Qualifying and the sprint have no Benchmark Ceiling. A 10 is never reached by a driver whose car was clearly the fastest, unless they beat the Ceiling in exceptionally hard conditions.

**Par is 6–6.5:** a clean weekend that finished where the car belonged. A grid's scores naturally centre around 6.5; that is a check, never a quota.

### 9.1 Anchors

Reference drives for each band, drawn from the calibration races. A score should sit naturally next to its anchor; if it doesn't, the reason must say why.

| Score | Anchor |
| --- | --- |
| 9.5–10 | A weekend set back by the team's or car's failure or penalty, won or taken far beyond the car's level by passing, with no error of consequence |
| 9.5–10 | Clean pole-to-win in a title decider in a car that wasn't clearly fastest; a rain drive that beat the car by several places with no errors |
| 9 | A win with no errors and a decisive part in the strategy, in a car that was not clearly fastest. Clean pole-to-win in the fastest car in a title decider (occasion included) |
| 8.5–9 | Fastest car, pole, a clean lead lost to a failure. Held off a much faster car for 35–40 laps cleanly with the race on the line |
| 8–8.5 | Inherited win from a clear P2 with a flawless drive. A win despite two or more of their own contacts and a penalty, rescued by safety cars |
| 7–7.5 | Recovery from an innocent lap-1 hit to just outside the points. A car maximised a place or two above its level |
| 6.5–7 | A backmarker car maximised with no errors, teammate beaten, result partly from attrition (7.5 or more only if it beat faster cars on pace) |
| 6–6.5 | Par: finished where the car belonged, nothing notable. "Did what the car allowed" is 6, never below 5.5 |
| 5–5.5 | In the same top car as the teammate, half a second or more off in qualifying, no recovery |
| 4.5–5.5 | Own crash that threw away a podium in a top-two car (race score; weekend 5–6) |
| 4–4.5 | Lapped in the race-winning car with no mechanical cause. Rookie unforced error that cost a lap (race 4–5) |
| 2.5–3.5 | At-fault lap-1 retirement (race score; weekend about 4). Rated, never NR |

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
| Out on lap 1, not at fault (other driver 100% at fault) | NR for the race; qualifying still rated, and the weekend is judged on it. Partly or fully at fault: rated, with the mistake weighed for their share (§5) |
| Mechanical DNF | Rate the laps completed if there is readable pace and at least about 25% of green-flag laps, else NR |
| NR in general | Only for: did not start; under about 25% of green-flag laps and not at fault; or no readable pace. Never for missing research: a gap in the facts is researched or the score is given with low confidence |
| Grid penalty | Car potential comes from pace, not grid slot |
| Pit-lane start / setup change under parc fermé | Car potential adjusted; note the reason |
| Rookie or substitute | Same scale, context shown; no grading on a curve. Rated only for the sessions they drove |
| Regular driver who drove no session | No rating for that weekend; the season view counts only weekends driven |
| Shortened or red-flagged race | Rate what was run; note reduced points |
| Sprint weekends | Sprint rated as its own session, feeding the weekend score |
| Weekend score | A judgment of the whole weekend on the §9 scale, not a fixed weighting. The race usually matters most, but an outstanding qualifying in a car that then fell back to its level keeps its weight (§1). On a sprint weekend the sprint is one more session (sprint qualifying folds into it). NR sessions drop out. The reason names which sessions decided it |
| Season rating | Median, peak performances and consistency, with the §5 pattern flags; not a plain average |
| Points-system changes | Fastest-lap point 2019–2024, sprints from 2021, double points Abu Dhabi 2014: feed the stakes and impact factors |

## 12. Per-race data checklist

This is the list of what to collect for every race. APIs come first, and the web fills gaps under the §10 rules. FastF1 detailed timing covers 2018 on; 2010–2017 needs more web research.

**Data hygiene** (where the calibration reviews went wrong most):

- **One classification per session**, with every position labelled: on track, after disqualification, or after penalty. Never mix them.
- **One lap-counting convention** (the leader's lap, as in the timing data) for stops, incidents and safety cars.
- **Safety-car drive-throughs and penalties are not pit stops.** Check the stop list against the timing before reading strategy from it.
- **Gaps for "what if" questions** (would a stop have kept the lead?) come from summed lap times, never from estimates.
- **Facts from research are marked as such**, with their source, wherever timing data doesn't cover them (pit stops and tyres before 2011–2018, §13.2).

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
