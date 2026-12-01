# 4. A council of AI reviewers scores; code owns the facts and checks every number

Date: 2026-12-02 · Status: accepted · Supersedes: 0001, 0003

## Context

Run 5 (Bahrain 2010, v3) made about 580 one-question CLI calls and took about three hours. Its weekend scores matched the consensus of six strong chat models (the calibration races) within one point for only 7 of 24 drivers, and they were erratic in both directions (Alguersuari 8.5 against a consensus of 6, Petrov 3.5 against 6). Two causes:

- 0001 had code build every score from a start table plus additions and deductions, so a score could only be as good as the arithmetic, and the arithmetic had no sense of the car, the season or the occasion.
- 0003 split the work into one agent per purpose per driver per category, so no agent ever saw the whole weekend, and the call count made a 15-minute run impossible.

The writer's cite-path check also failed rounds (it asked a model to name input paths, which it guessed).

## Decision

- **Code owns the facts.** A data sheet built from timing data, with an ID on every fact. No AI touches it.
- **Research runs once per round** (a weekend dossier, from one agentic session under the §15 source rules) on top of a season dossier built once per season. A Retriever agent searches the round's folder and builds one evidence pack per driver, team and the race, and code verifies every ID and quoted passage in it; every reviewer shares the same packs. Reviewers read files; they do not search the web.
- **A council of five reviewers scores directly** on the §9 scale, each with a different evidence lens (Analyst, Racer, Engineer, Fan, Bias auditor), independently and blind to each other. Each ranks the grid before scoring it.
- **Code aggregates:** the median is the score and the spread is kept. A member more than 1.5 from the median re-checks only that score against the data sheet, still blind. There is no debate round: showing reviewers each other's scores makes them conform rather than correct.
- **A chair** (a stronger model) writes the final reasons. It may move a score only inside the council's range, or by half a point beyond it, and must name a fact ID when it does.
- **A writer** turns the chair's verdicts into the race story, video script and article. It adds no facts.
- **Code checks every number** in the written output against the data sheet, and fixes or strips what does not match. This replaces the cite-path check.
- **Each AI role is a command line** in a config file, so any role can move between CLIs (claude, opencode and others) or models without code changes.
- Every stage saves its output; a retry reruns only the stage that failed.

## Consequences

- About 12 to 15 AI calls per round instead of about 580; the target is under 15 minutes, season dossier excluded.
- The AI now gives scores, so scores are less repeatable than code arithmetic. The median of five blind reviewers, the anchors in the framework and the calibration races are what keep them steady, and the council split is shown, never hidden.
- The framework's §1 start table and the §11 weekend weighting become guidance; §9 and the bias controls stay binding.
- Information hiding by construction (for example, the incident judge never seeing the stewards' verdict) is lost; the Bias auditor lens and the prompts carry it instead.
- The source gate is no longer code; the §15 rules live in the research prompt, and every claim in the dossier carries its URL.
