# Glossary

The framework doc (`F1 Retrospective Rating Framework (2010–).md`) is the source of truth for rating terms. This glossary adds the terms the analysis system uses on top of it.

## Analysis

**Round**: one Grand Prix weekend in a season's calendar, including its sprint if it has one.

**Analysis run** (run): one full pass of the framework over a round. It produces driver ratings, team ratings, the race rating, the stewarding review and the Benchmark output. Runs are never overwritten. A re-run creates a new version.

**Published version**: the one run per round that the public site shows. Only the owner can publish, after review.

**Framework version**: a fingerprint of the framework doc used by a run, so every score can be traced to the exact rubric that produced it.

**Data confidence**: how complete the data was for a round (full / partial / thin), set by the era coverage table in the framework (§13.2).

**Judgment call**: any decision the framework leaves to judgment: pass classification, fault split, impact band, Benchmark decisions, stewarding verdict. The AI proposes these. It never invents a number the data can compute.

**Reason**: the plain-English explanation attached to a score, written in the owner's voice. Every score has a one-line reason.

**Override**: the owner's change to an AI-proposed score or judgment call, always with a written reason. It is kept next to the original.

**Eye test**: the owner's ±1 adjustment from the framework (§1 step 7). It is human-only, never AI.

**Feedback**: the owner's plain-English note on a rating, reason or race story ("Charles was more at fault"). It re-runs only that judgment, with the note as owner input, and creates a new version.

**Calibration note**: a feedback note the owner marked "remember for future races". It is added to future runs and recorded on each run that used it.

**Owner observation**: an optional note the owner adds to a round before running it. It is only a hint for research. Like any claim, it must be backed by data or sources before it can affect a score.

**Research request**: what a judge asks for when it lacks the evidence to decide. It triggers another targeted round of web research.

**Provisional**: a value the framework wants built from many races (e.g. teammate strength) that is only estimated until enough rounds are rated.

## Apps

**Admin**: the local-only tool where rounds are run, reviewed and published. Never deployed.

**Site**: the public, read-only website. It only ever sees published versions.
