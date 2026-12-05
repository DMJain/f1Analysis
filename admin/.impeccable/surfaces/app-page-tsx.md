---
version: 1
slug: "app-page-tsx"
primary_target: "app/page.tsx"
related_targets: ["app/calendar","app/runs","app/settings"]
---

# Admin · Season Mixtape, denser

Scope: the local admin (Calendar, Runs, Review, Settings, Sources, Compare). Mode: Operate. Desktop/laptop 1280–1920, keyboard-friendly; phones unsupported.
Audience: the owner, long detailed sessions running, reviewing and publishing rounds.
Job: run rounds and seasons, watch and recover runs, review every score (breakdown, feedback with remember, override, eye test, edit, re-run, compare), publish; keep settings healthy.
States that matter: queue paused offline / paused usage limit, failed step with retry, needs review, open audit issues, low confidence, overridden, published/superseded, empty season.
Constraints: standard web controls only (buttons, tabs, selects, inputs, tables, checkboxes); separate CSS (global tokens + CSS modules); same pipeline API and behaviour as today.
Unresolved: none beyond the public site's.

## Direction contract

THESIS: The admin is the bench the tapes are made on: the same paper, ink and spines as the site, at working density. Review is a proof sheet (left: the round exactly as it will publish; right: the inspector for the selected score); Calendar and Runs are the deck and the wall (the round on the deck with its 14 steps and queue, the season as a wall of round tiles). It refuses the grey admin template with one accent.

OWN-WORLD: Paper #fbfaf5 panels on desk #ece8dd, logo red #c8102e, ink #1f3a93, Barlow for all UI and data (tabular numerals), Patrick Hand SC only for screen and panel headings, Kalam only for the proof's story excerpt. Subject colours (country/team) appear as the proof's spine and each round tile's number block. Calm score plates. State chips: queued outline ink, running ink, paused amber #f3e2b0/#c79a1e, failed clay #f3d4cf/#b5523b, needs review #fff3c4, published sage.

STORY: The owner opens the Calendar, sees the season wall and what needs doing, ticks rounds and runs them, watches the deck (and resumes when it pauses), then opens a round in Review, proofs it as the public will see it, fixes scores from the inspector, compares versions, and publishes.

FIRST VIEWPORT: App bar (logo badge, Calendar, Runs, Review, Settings; live queue status with Resume on the right). Calendar: the deck panel (now running with step bar and controls, paused banner when paused) beside the queue; below, the season select, counts, Select all, Run selected, and the wall of round tiles (number block in country colour, name, status chip, confidence, checkbox). Review: round header (status, version select, Compare, Export script, Publish) over the proof (spine + publish preview with tabs and the ratings table) and the inspector (breakdown table, feedback + remember + scope, Re-run, Override, Eye test, Edit text). Primary actions: Run selected; Publish.

FORM: list position 5 (proof sheet, dealt lead) combined with position 3 (deck and wall) per the owner's request to build all screens; seed:46153b49ebf8cbe7. Signature move: the subject-coloured spine on the proof and the tracklist-style rating rows. Motion: none beyond state transitions; the step bar fills.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Navigation amendment (2026-12-06, owner approved)

Supersedes the FIRST VIEWPORT above where they differ. Inbox is home: one row per round across seasons, filtered by state. App bar: Inbox, Calendar, Runs, Settings, plus live queue status. Calendar opens on the season wall; the deck lives on Runs only. Older attempts sit in the review header's History menu. Review tabs are grouped: Publishes / Behind the scores.
