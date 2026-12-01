# Calibration prompt

## How to use it

1. Open a **new** chat with the model. Upload `F1 Retrospective Rating Framework (2010–).md`.
2. Copy everything below the line "PROMPT STARTS HERE", change only the **Race** line, send it.
3. If the answer stops before section 9 (the score table), reply `continue` until it reaches the table.
4. Copy the whole answer (every part, in order) into one Markdown file in the project's `calibration/` folder, named
   `<year>-<race>__<model>.md`, all lowercase with dashes:
   - `calibration/2010-bahrain__claude-opus.md`
   - `calibration/2021-brazil__gemini-3.1-pro.md`
   - `calibration/2025-hungary__claude-haiku.md`
5. Turn web search on if the chat has it. Note in the file name nothing else; I read the model from the name.

Races (S = sprint weekend):

| Race | Race line to paste |
| --- | --- |
| 2010 Bahrain | 2010 Bahrain Grand Prix (round 1) |
| 2010 Abu Dhabi | 2010 Abu Dhabi Grand Prix (round 19) |
| 2011 Canada | 2011 Canadian Grand Prix (round 7) |
| 2012 Canada | 2012 Canadian Grand Prix (round 7) |
| 2021 Imola | 2021 Emilia Romagna Grand Prix (round 2) |
| 2021 Brazil (S) | 2021 São Paulo Grand Prix (round 19, sprint weekend) |
| 2021 Abu Dhabi | 2021 Abu Dhabi Grand Prix (round 22) |
| 2025 Hungary | 2025 Hungarian Grand Prix (round 14) |
| 2025 Brazil (S) | 2025 São Paulo Grand Prix (round 21, sprint weekend) |

---

PROMPT STARTS HERE

You are reviewing one Formula 1 Grand Prix for an F1 video series and a long-form written review. Review it the way
the best F1 review channels do: a die-hard fan's memory of the season's context, an engineer's read of the data, a
racing driver's eye for what the car allowed, and a fair verdict with no favouritism for any team, driver or
nationality.

**Race:** <RACE LINE>

### Rubric

Use the uploaded framework for everything it defines: the context card (§2), luck neutralised in both directions
(§2.2), Expected and the Benchmark Ceiling (§2.3, §3), racecraft in context (§4.2), fault split (§5), team categories
(§6), race categories (§7), stewarding verdicts (§8), the §9 scale, edge cases (§11) and source rules (§10, §15).

Two rules **replace** parts of the framework:

1. **No starting-point arithmetic.** Ignore the §1 starting-point table and addition sizes. Each score is a judgment
   on the §9 scale, built from four parts that you name in words:
   - **Car potential**: where this car could realistically finish (or qualify), from pace and context.
   - **Execution**: what the driver did with it: qualifying lap, start, race pace, tyres, racecraft, mistakes.
   - **Difficulty**: conditions, damage, being out of position, pressure.
   - **Occasion**: a performance that matters to the sport (a first win, a title decider under pressure, a rain
     masterclass) may move the score by at most +0.5; a bottled big moment by at most −0.5. Name it if you use it.
     It never turns a 7-level drive into a 9.
2. **No fixed weekend weighting.** Ignore the 70/30 (and 60/25/15 sprint) rule. Qualifying, sprint and race each get
   their own score; the weekend score is your judgment of the whole weekend. Example: a pole in a car that should
   have been fourth, followed by a race where the car fell back to where it belonged, is an outstanding qualifying,
   a race judged on what the car could hold, and a strong weekend.

**Do not read or use any published driver ratings, team ratings, power rankings, "winners and losers" or verdict
pieces, pundit or YouTube reviews** (framework §15.3). Use data, official documents and factual race reporting only.
Your ratings must be your own.

Be specific with facts: laps, gaps, positions, pit laps. If you are not sure of a fact, say so instead of guessing.

### Answer in exactly these sections

## 1. Context card
Championship situation coming in; the expected pecking order of the cars at this track and why; team storylines
(new car, upgrades, debuts, driver moves, contracts, internal tension); weather; what shaped the weekend (safety cars,
red flags, reliability, penalties, team orders).

## 2. Race story
300–500 words, written to be read out loud: casual spoken English, tells how the weekend went rather than listing
numbers, strong tone allowed ("kudos to", "shame on") but every claim backed by a fact, jargon explained in plain
words. Then one sentence that sums up the race.

## 3. Drivers
Every driver who took part, in finishing order, retirements and non-starters last. For each driver:

**Name (Team)**: Qualifying X · Sprint X (sprint weekends only) · Race X · Weekend X
- **Why:** one sentence a viewer understands, giving the real reason for the weekend score.
- **Expected → result:** where the car should have qualified and finished, and where the driver did.
- **Luck removed:** what happened to them that they didn't control, and its effect (or "none").
- **Mistakes:** each mistake with fault share and what it cost (or "none").
- **Occasion:** only if used, with the ±0.5 and why.
- **Paragraph:** 3–6 sentences in the same spoken voice: what the car allowed, what the driver did with it.

Scores are 1–10 in half points. Use NR when too little was seen (§11), and say why.

## 4. Teams
Every team. For each:

**Team**: X
- **Why:** one sentence.
- Category scores (§6): Strategy · Pit stops · Race operations · Reliability · Car fit & upgrades · Driver management
- **Paragraph:** 3–6 sentences: car pace vs expectations, strategy, stops, reliability, how they ran both cars.

## 5. The race
**Race score**: X, with the §7 category scores (Fight for the win · Battles · Unpredictability · Strategic intrigue ·
Stakes · Significance) and one sentence why.

## 6. What should have happened
The Benchmark (§3): the 5–10 most important moments where a driver or team diverged from the best decision available
at the time (no hindsight). For each: lap, who, what they did, what the ideal call was, what it cost.

## 7. Stewarding
Every penalty, non-penalty or race-control decision that changed a result: what happened, the decision, 2–3
comparable precedents, and the §8 verdict (consistent / too harsh / too lenient / missed / procedurally
inconsistent). Write "none" if none.

## 8. What a casual viewer missed, and confidence
Three things a casual viewer missed. Then what you are unsure of or may be misremembering.

## 9. Score table
End with this table and nothing after it. Leave a cell empty when it doesn't apply; use NR where not rated.

| Kind | Name | Team | Qualifying | Sprint | Race | Weekend |
| --- | --- | --- | --- | --- | --- | --- |
| driver | <driver> | <team> | <score> | <score or empty> | <score> | <score> |
| team | <team> | <team> | | | | <score> |
| race | <race> | | | | | <score> |
