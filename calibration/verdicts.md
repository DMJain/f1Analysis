# Calibration verdicts

What we concluded after reading all 42 calibration reviews (7 races × 6 chat models: Claude Haiku, Sonnet, Opus; Gemini 3.1 Pro, Hydrogen, Neon). Use it as test data and as the acceptance reference, alongside each file's score table.

How these were reached: by comparing the six reviews against each other, plus general F1 knowledge. They were **not** checked against timing data. Items marked *(uncertain)* need the data sheet to settle. A verdict written "about X" is the score we think is right; the acceptance check compares a run to the six-model median, and to these verdicts where they differ from it.

## Across all races

- **Model tendencies.** Average offset from the six-model median:

  | Model | Offset |
  | --- | --- |
  | Haiku | −0.44 |
  | Sonnet | −0.28 |
  | Opus | −0.24 |
  | Gemini 3.1 Pro | +0.28 |
  | Neon | +0.28 |
  | Hydrogen | +0.37 |

  The average gap between the highest and lowest weekend score for a driver is 1.35 points, and 22% of drivers are split by 2 points or more.
- **Grid centre.** The median of the drivers' median weekend scores is 6.0 to 6.75 in every race. Par is 6 to 6.5.
- **Reliability.**
  - **Opus** is the most accurate and the best calibrated, and it hedges where it is unsure.
  - **Sonnet** is accurate, but makes computation slips.
  - **Haiku** is honest but thin: it leaves facts out, squeezes scores into 5 to 6.5, and uses NR for research gaps.
  - **Gemini 3.1 Pro** makes the most factual errors, while claiming high confidence.
  - **Hydrogen and Neon** are detailed but invent specifics. Neon is the more accurate of the two.
- **Big score splits come from facts, not judgment.** Where the models split by 1.5 points or more, a missing or wrong fact explains most of the gap: a missed puncture, a flipped fault split, an off-by-one pit lap, positions taken from before or after a disqualification, or a safety-car drive-through read as a stop.
- **Good luck is often not removed.** Only Opus and Sonnet consistently removed luck that helped a driver: safety cars, red flags, attrition. The Gemini models mostly removed only bad luck.
- **Occasion is misused.** It was applied to:
  - storylines and statistics ("seventh winner in seven races", "rolled back the years")
  - sympathy after the race
  - a podium on its own
  - negatively, to a driver failing a pass the review itself called impossible
  - negatively, to a mistake that had already been scored, counting it twice
- **Precedents are anachronistic.** Reviews cited stewards' decisions that came after the race being judged: Italy 2022 for Abu Dhabi 2021, Qatar 2023 for Imola 2021, the 2023 US GP for São Paulo 2021.
- **One-liners.** The good ones give the car's level, the decisive act and who owned it, and which way luck ran. The bad ones restate the result, use the passive voice, or lean on adjectives.
  - Good: "P4 on the grid in an AlphaTauri, ahead of both Ferraris. Then the car fell back to where it belonged."
  - Bad: "Started thirteenth and finished seventh."

## 2010 Bahrain (round 1)

**Facts**
- Vettel's spark-plug failure began around lap 33 or 34; the lap times jump from about 2:01.5 to 2:04. Haiku's "around lap 28" is wrong. His margin was about 5.5 s, not 8 s.
- On pace the win was Vettel's. Alonso was on course for P2 and inherited the win. He made the decisive pass at the start, on Massa.
- Ferrari changed both engines on Sunday morning (Neon says only Massa's).
- McLaren was a race car and Mercedes a qualifying car.
- Hamilton had a brake or hub problem on Saturday (Sonnet only, *uncertain*).
- Sutil hit Kubica on lap 1. Gemini 3.1 Pro's 0% for Sutil is wrong; the fault split is between 20% and 100% Sutil *(uncertain)*.
- Pit laps (Hamilton 15, Alonso 16, Vettel 17, or one lap later) depend on which source's lap count is used. The pipeline must use one convention.
- Petrov's retirement may have been a Renault ride-height fault, as Renault claimed *(uncertain)*.
- Kovalainen gained places through attrition, not by "driving through the field".
- Gemini 3.1 Pro inverts the Buemi and Trulli qualifying results. Alguersuari was not a rookie in 2010.

**Scores**
- Ferrari is about 8.5: first one-two since 2008, fast and consistent. All six models gave it 8 to 9.
- Alonso is about 8.5 (inherited win from a clear P2, flawless), with occasion only for his decisive start.
- Vettel's weekend is about 8.5 to 9 (fastest car, pole, a clean lead lost to a failure). Not 9.5 or more without the win.
- Sutil is about 5.5 to 6 and Petrov about 5.5 to 6.5.
- The race is about 4.5 to 5.

**Run 5 (v3) against the six-model median, weekend scores**

| Driver | v3 | Median |
| --- | --- | --- |
| Alguersuari | 8.5 | 6 |
| Bruno Senna | 8 | 5.75 |
| Rosberg | 9 | 7.5 |
| Hamilton | 6.5 | 7.75 |
| Button | 4.5 | 6 |
| Petrov | 3.5 | 6 |
| Kovalainen | 8.5 | 6.75 |
| Liuzzi | 8.5 | 6.75 |
| Trulli | 8.5 | 6.25 |
| Ferrari (team) | 7.5 | 8.5 |

Only 7 of 24 drivers were within one point of the median.

## 2010 Abu Dhabi (round 19)

**Facts**
- In the title arithmetic, P4 would have given Alonso 258 points to Vettel's 256. Webber was behind Alonso on track, so Alonso only had to stay ahead of him.
- Ferrari's early stop to cover Webber was the decisive mistake. The option tyres' graining cleared up, which is why staying out was right.
- Hamilton was stuck behind Kubica for over 20 laps in a faster McLaren. That shows Alonso's failure to pass Petrov was not a choke.
- Constructors' 6th went to Williams, 69 points to Force India's 68, decided by Barrichello finishing 0.639 s ahead of Sutil. Hydrogen's claim that Force India kept 6th is wrong.
- Kubica most likely started on the primes *(uncertain)*. Hydrogen's "super-softs for 46 laps" is likely wrong.
- The Schumacher/Liuzzi crash was on lap 1, at turn 6. Hamilton stopped once. Haiku gets both wrong.
- Rosberg made one set of hard tyres last 54 laps.

**Scores**
- Vettel is about 9 to 9.5: clean pole to win in a title decider in the fastest car, occasion included.
- Alonso: no −0.5 occasion for failing to pass, since the pass was near-impossible. Ferrari's strategy is charged to the team.
- Webber is about 5 (a wall hit, not on pace).
- Petrov and Kubica are about 8 to 8.5.
- Schumacher is rated about 4 for his own lap-1 crash, never NR.
- Backmarkers who "did what the car allowed" are about 6, never 4.5 (Haiku).

## 2011 Canada (round 7)

**Facts**
- The red flag gave everyone a free tyre change. Kobayashi, Petrov, Heidfeld, di Resta and de la Rosa were in the top 10 because they never pitted. That gain must be removed.
- Sutil hit Rosberg under the safety car and got a drive-through. "Rosberg rear-ended Sutil" (Gemini 3.1 Pro, Hydrogen) is wrong.
- Alonso out-qualified Massa by 0.018 s. Massa ran 3rd at the red flag.
- There were six safety-car periods. The last was for Heidfeld, laps 57 to 60.
- d'Ambrosio's drive-through was for the wrong tyres at the restart.
- Trulli's time loss was a Lotus double-stack stop (51.7 s), not a spin or brakes.
- Webber had no KERS in qualifying.
- Whether McLaren split its downforce settings is *uncertain*.
- The Hamilton/Button contact was on lap 7 or 8, depending on the counting convention.

**Scores**
- Button is about 8: a win despite his own contacts and a penalty, rescued by safety cars.
- Vettel is about 7.5: led dominantly and lost it with one late error, with no occasion deduction on top.
- Massa is about 6. Sutil is about 3.5 to 4 (three errors). Liuzzi is about 6.5 to 7.
- Kobayashi and Petrov must not get 8 with "luck removed: none".
- Kovalainen did 28 laps, mostly behind the safety car: race NR.

## 2012 Canada (round 7)

**Facts**
- The top-10 qualifiers had to start the race on their qualifying tyres. That explains Pérez's podium and Kobayashi's different strategy.
- Massa's identical tyres collapsed first and he pitted on lap 58. Ferrari had that warning and did not react, which is the strongest strategy point of the race.
- Middle-stint averages: Hamilton 1:18.49, Alonso 1:18.56, Vettel 1:18.66 (Opus).
- Pit counts were Vettel 2, Webber 2, di Resta 2, Ricciardo 2, Button 3. Haiku has several of these wrong.
- Maldonado crashed in Q2, not Q3. Vergne had a pit-lane speeding drive-through. Pic finished.
- Rosberg lost an hour of FP2 to a fuel pick-up problem, not all of FP3 *(uncertain)*.
- Hamilton's first stop was an overcut, not an undercut.
- Red Bull had to change its floor after an FIA ruling.

**Scores**
- Hamilton is about 9: a win with a decisive part in the strategy, in a car that was not clearly fastest.
- Alonso and Vettel are about 7.5 each. Pole then 4th: the team's strategy is removed from Vettel's score.
- Button is about 4 to 4.5: lapped in the race-winning car.
- Ferrari's strategy score is 3 to 4 for freezing.
- Webber, di Resta and de la Rosa are about 6.5. Schumacher is about 6. Rosberg is about 7.

## 2021 Emilia Romagna (round 2)

**Facts**
- The red flag rescued Hamilton: without it he was a lapped P8 or P9. That gain must be removed (Opus gave race 6, weekend 7).
- Norris lost P2 or P3 on the grid when his Q3 lap was deleted for track limits. Sonnet missed this.
- Pérez got a 10 s time penalty, not a stop-go *(likely)*. The safety car ran laps 1 to 6.
- Latifi/Mazepin was mostly Latifi's fault. Russell/Bottas was about 70/30 Russell.
- Air temperature was about 13 °C (Pirelli).
- Haiku rated six drivers NR because it could not find their results. That is a research gap, not a reason for NR.
- Whether Gasly's, Ocon's and Haas's full-wet starts were the team's call or the driver's has no evidence either way: treat it as unknown.

**Scores**
- Hamilton is about 7 to 7.5. Norris about 8.5. Leclerc about 8. Pérez about 5. Räikkönen about 6.
- Team scores depend on not counting the drivers' own crashes against the team.

## 2021 São Paulo (round 19, sprint weekend)

**Facts**
- Hamilton was disqualified from qualifying and took a new-engine grid drop. Both are removed from his score, and his qualifying is rated on his lap.
- Fault splits: Norris was about 70% at fault for the Norris/Sainz contact. Tsunoda got a 10 s penalty for his lap-4 contact.
- Mixing positions from before and after the disqualification led every model wrong somewhere, for example Ocon in Q3. Label every position.
- The lap 7 to 8 "pit stops" were safety-car drive-throughs, not stops.
- Track temperature was about 20 °C hotter on Sunday than for the sprint.
- Pérez regained P3 in the luck adjustment after Bottas's VSC stop. Bottas yielded to Hamilton, though their engines were not identical.
- A 5 s penalty at lap 48 would have dropped Verstappen behind Bottas, who was 3.08 s behind him. Sonnet's claim that it would not have changed the order is wrong.
- Ricciardo's retirement cause is *uncertain* (a chassis crack is likely). The Schumacher/Räikkönen fault split is unresolved.

**Scores**
- Hamilton is about 9.5 (a 10 is out of reach in a car with a big advantage).
- Bottas: sprint 8.5, race 6, weekend 7.
- Gasly: qualifying 9, sprint 6, race 7, weekend 7.5.
- Norris is about 6. Leclerc about 7. Ferrari about 7.5 (P5 and P6 was par).

## 2021 Abu Dhabi (round 22)

**Facts**
- Hamilton led by only about 6 s before the lap-36 VSC, so stopping would have handed the lead to Verstappen. Pérez cost Hamilton about 7 s.
- Hamilton led about 51 laps, not 57 of 58. Pérez led around laps 14 to 20. Hamilton was held up by Pérez for two laps, 20 and 21.
- The gap at laps 52 and 53 was about 11 to 12 s (Sonnet's 5 to 6 s is wrong).
- Verstappen started on softs. Norris's puncture was around lap 48, not under the VSC.
- Latifi crashed on lap 53 of the leader's race.
- In the protests, the Art. 15.3 reasoning belongs to the Art. 48.12 protest.
- Verstappen's own errors: a Q2 flat spot and a poor launch.
- Mercedes leaving Bottas out under the safety car was a team error, not luck.
- Leclerc most likely stopped on lap 35, the lap before the VSC *(uncertain)*.
- Lapped cars (Ricciardo, Stroll) stayed between Sainz and the leaders at the restart.

**Scores**
- Hamilton is about 9: on course for the win.
- Verstappen is about 8 to 8.5: on course for P2. He gets partial credit for the restart pass on much fresher tyres and no occasion bonus.
- Pérez is about 8 to 8.5. His qualifying is not raised for the tow he gave.
- Norris is about 7.5 to 8. Ricciardo about 5.5.
- The race is about 8, with a separate integrity flag.
- Stewarding: the lap-57 call was procedurally inconsistent, using precedents from before the race (Eifel 2020; Saudi 2021 is the closest).
- No "robbed" or "gifted" in verdicts.
