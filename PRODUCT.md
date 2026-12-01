# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **The owner (admin app, local only).** One person who makes an F1 video series. They pick a season, run analyses of one or more rounds, review every score, correct what's wrong, and publish. Sessions are long and detailed: a full round means 20+ drivers, 10 teams, the race itself, stewarding and sources, and a season can be 20+ rounds.
- **F1 fans in general (public site).** Anyone browsing ratings, races, careers and seasons since 2010, whether or not they watch the videos. They read a round's story and scores, open a score to see why it landed there, and follow drivers and teams across seasons.

Working name: **F1 Analysis** (the repo name, used until a public name is chosen).

## Product Purpose

Rate every Formula 1 race since 2010 (drivers, teams, the race itself, and stewarding consistency) faithfully to the owner's written framework, `F1 Retrospective Rating Framework (2010–).md`, and explain every score in plain, spoken English. The output feeds both the video series and the public site.

Success: ratings a fan can trust and audit. Every score traces to its data, sources and the framework rule that produced it, and reads like the owner explaining how the weekend actually went.

## Positioning

Not opinion rankings. The code does the scoring maths from the owner's published framework, and the AI judges only choose values inside ranges the code sets. Every score opens into its full breakdown (start, each addition and deduction with its factors, neutralised luck, data confidence) with cited sources. Human adjustments by the owner (overrides and the eye test) are shown with their reasons, never hidden. Each round also gets a "what should have happened" Benchmark built only from what was known at the time.

## Operating Context

- **Admin:** a local-only web app, started with `pnpm dev` (admin at 127.0.0.1:3000, pipeline API at 127.0.0.1:8000). Main screens: Calendar (season picker, round grid with status and data confidence, tick boxes, Run, season view), Run monitor (queue, live steps, pause, resume, retry, cancel), Round review (tabs for drivers, teams, race, stewarding, Benchmark, sources and audit; feedback, override, eye test, edit text, re-run, compare versions, export script, publish), and Settings (health checks, AI provider and models, concurrency, calibration notes, backup folder, framework sync).
- **Publishing:** publishing a run exports JSON, and the static site is built from it with `pnpm build:site` and deployed by hand to any static host.
- **Site:** static and read-only. Pages: season list, season calendar and season view, round page (race story, race score, driver and team tables with one-liners, stewarding review, Benchmark, sources), driver and team history pages, and a methodology page showing the framework.
- **Video:** each round exports a Markdown script (race story, Benchmark, driver one-liners in finishing order, team one-liners, stewarding verdicts) that the owner records from.

## Capabilities and Constraints

- Seasons 2010 to now. Data confidence per round is full (2018+ with FastF1), partial (2011–2017, or gaps) or thin (2010, or key items unknown), and it is shown alongside scores.
- Scores are 1–10 in half points, or NR (not rated) / N/A. Weekend score: race 70 / qualifying 30, or 60 / 25 / 15 on sprint weekends.
- Data that doesn't exist is shown as unknown, never guessed.
- The site contains published runs only: no drafts, prompts, raw AI output, unverified findings, owner feedback or calibration notes. The site never imports admin or pipeline code.
- Drivers are identified by Jolpica driver id and teams by constructor id. Renamed teams are separate entries linked as a lineage.
- No user accounts, comments or any write path on the public site. No single combined season score: the season view shows median weekend score, best 3 weekends, consistency and pattern flags.
- Undecided: the public name, the site's deployment host, and the first published rounds (the pilot of 2024 São Paulo, 2021 Abu Dhabi and 2016 Spain has not run yet).

## Brand Commitments

- **Voice:** the owner's own, captured in `voice.md` with the Las Vegas 2026 sample. Casual, spoken English that tells how the weekend went; strong tone allowed ("kudos to", "shame on"), but every claim is cited; no filler words; jargon explained. One-line reasons are one sentence, paragraphs 3–6 sentences, the race story about the sample's length.
- **Terminology:** follow `GLOSSARY.md` (Expected, Ceiling, Benchmark, neutralisation, eye test, data confidence, and the rest).
- **Openness:** the method, the overrides and the eye tests are public, each with its reason.

## Evidence on Hand

- The framework: `F1 Retrospective Rating Framework (2010–).md`, with its numbers mirrored in `framework.yaml`.
- The voice reference and sample: `voice.md`.
- Test fixtures only. No real published rounds exist yet, and there are no audience numbers, testimonials or press. Future work must not invent any of these.

## Product Principles

1. **The framework is the authority.** Every number and rule comes from the framework doc; the interface explains it and never quietly bends it.
2. **Every score explains itself.** A score is never shown without a way into its reason, breakdown and sources.
3. **Honest about uncertainty.** Data confidence, unknowns, low-confidence judgments and open audit issues are shown, not hidden.
4. **Human calls are visible.** Overrides and eye tests always show who changed what, and why.
5. **Sounds like the owner.** Writing reads as the owner talking through the race, backed by cited facts.
