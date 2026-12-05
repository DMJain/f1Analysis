# Glossary

The framework doc (`F1 Retrospective Rating Framework (2010–).md`) is the source of truth for rating terms. This glossary adds the terms the analysis system uses on top of it.

## Analysis

**Round**: one Grand Prix weekend in a season's calendar, including its sprint if it has one.

**Analysis run** (run): one full pass of the framework over a round. It produces driver ratings, team ratings, the race rating, the stewarding review and the Benchmark output. Runs are never overwritten. A re-run creates a new version.

**Published version**: the one run per round that the public site shows. Only the owner can publish, after review.

**Framework version**: a fingerprint of the framework doc used by a run, so every score can be traced to the exact rubric that produced it.

**Data confidence**: how complete the data was for a round (full / partial / thin), set by the era coverage table in the framework (§13.2).

**Judgment call**: any decision the framework leaves to judgment: the scores themselves, fault split, Benchmark decisions, stewarding verdict. The Council makes these. It never invents a number the data can compute.

**Reason**: the plain-English explanation attached to a score, written in the owner's voice. Every score has a one-line reason.

**Override**: the owner's change to an AI-proposed score or judgment call, always with a written reason. It is kept next to the original.

**Eye test**: the owner's ±1 adjustment from the framework (§1 step 7). It is human-only, never AI.

**Feedback**: the owner's plain-English note on a rating, reason or race story ("Charles was more at fault"). It re-runs only that judgment, with the note as owner input, and creates a new version.

**Calibration note**: a feedback note the owner marked "remember for future races". It is added to future runs and recorded on each run that used it.

**Owner observation**: an optional note the owner adds to a round before running it. It is only a hint for research. Like any claim, it must be backed by data or sources before it can affect a score.

**Provisional**: a value the framework wants built from many races (e.g. teammate strength) that is only estimated until enough rounds are rated.

**Council**: a panel of AI reviewers, each with a different point of view (one of them a die-hard fan who remembers the context), who rate the same round independently before their views are merged. Disagreements between them are kept and shown. By default three members: Analyst, Bias auditor and Fan (ADR 0006).

**Council member**: one reviewer on the Council, with a fixed point of view: Analyst (the data), Racer (what the car allowed), Engineer (strategy, reliability, car development), Fan (the season's context and history, no favourite team or driver) or Bias auditor (bias, hype and what the others missed). Each scores blind to the others. Which of them sit is a setting.

**Outlier re-check**: the debate over disputed scores: a member far from the Council's median, or off it on a widely split score, looks again, seeing the others' unnamed scores and reasons, and keeps or changes its own. A setting, off by default (ADR 0006): the stage then only takes the median.

**Stage**: one fixed step of a run (data sheet, weekend research, evidence, council, outlier re-check, Chair, story brief, Writer, checks, save) with its own time budget. Each stage saves its output; a retry or resume reruns only the failed stage and those after it.

**Retriever**: the AI role that builds the evidence packs from the round folder. Code retrieves each subject's candidates (its facts, the ledger entries naming it, the dossier claims, the source pages' text) and puts them in the Retriever's input, so it reads no files; code checks every fact ID and quoted passage it gives. The council, the outlier re-check and the Chair get the packs in their input the same way.

**Chair**: the reviewer who merges the Council's views into the final scores and reasons, keeping the disagreements visible. Each of its calls sees only the Council's work on what it is judging. The Judge, a switch that is off by default, argues against its driver scores once.

**Writer**: the AI role that turns the Chair's verdicts into the race story, the video script and the article. It adds no facts; code checks every number it writes. By default it makes one pass from the writing brief (ADR 0006): it chooses up to five storylines from the storyline candidates, and code assembles the documents and score tables. The `lean_writing` setting switches back to the story editor and a draft, critique and rewrite.

**Writing brief**: what the story brief stage builds by code, with no AI call, for the Writer's one pass: the storyline candidates and one results row per driver in finishing order. With `lean_writing` off, the stage is instead the story editor's AI brief of at most five storylines.

**Storyline candidate**: a possible storyline in the writing brief, with its drivers, teams, why it ranks, cited IDs and verdicts. Ranked by fixed rules: championship stakes, milestones, incidents with fault, large grid-to-finish or score-to-result gaps, large luck swings. The Writer chooses which become storylines.

**Benchmark**: the best humanly possible execution in that car, with only what was knowable then (§3). It sets the Ceiling; the round's Benchmark output lists the laps and calls where it differed from what happened.

**Data sheet**: the facts about a round that come from timing data alone (results, gaps, stints, stops, retirements), with no opinion in them.

**Season dossier**: the context of a whole season (pecking order, driver moves, team storylines) plus the story of the rounds already rated. Built once per season and extended after each round.

**Weekend dossier**: the researched context of one round, with a source for every claim.

**Ledger**: a round's list of entries the Council works from (§2.4). The incident ledger holds every contact, off, penalty and failure, with its fault split and source. The luck ledger holds every position each driver gained or lost to things they didn't control, gains as carefully as losses.

**Evidence pack**: everything known about one driver, team or the race for one round (facts, ledger entries, sourced claims and quoted passages), gathered and ordered for the Council.

**Car potential**: where a car could realistically qualify or finish that weekend. A driver is judged against it, not against the result alone.

**Occasion**: a performance that matters to the sport (a first win, a title decider, a rain masterclass). It can move a score by half a point at most, either way, and must be named.

**Headline**: the short title that names a round's defining story, the way a fan would remember it ("Hamilton masterclass", "Mercedes takes it all"). It must be true, and it is never a verdict on a disputed call.

**Calibration race**: a round the owner also has reviewed by other AI models in plain chat, used as a reference to check the pipeline's ratings against, not as answers to copy.

## Apps

**Admin**: the local-only tool where rounds are run, reviewed and published. Never deployed.

**Site**: the public, read-only website. It only ever sees published versions.
