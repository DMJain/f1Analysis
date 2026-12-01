---
version: 1
slug: "app-page-tsx"
primary_target: "app/page.tsx"
related_targets: ["app/rounds","app/drivers","app/teams","app/seasons","app/methodology"]
---

# Public site · Season Mixtape

Scope: the public static site (home, season, race, driver, team, methodology). Mode: home is Persuade; race, driver, team, season and methodology pages are Read.
Audience: F1 fans in general, phone and desktop equally; most arrive on one race from a link.
Job: understand a race, open any score to see its working, wander to driver/team/season.
Proof/content: only published export data (site/data); at launch 3 analysed races. Every page works at 3 races and at 351.
Constraints: static export, read-only, never imports admin/pipeline; separate CSS (global tokens + CSS modules), no inline styles except CSS custom properties for the subject theme.
Memorable moment: a race page that is a tape in its country's colours, whose tracklist rows open to show how each score adds up.
Unresolved: circuit photos and outlines per circuit (licensing/download pending), track facts source, public name.

## Direction contract

THESIS: Every subject is a hand-labelled cassette insert: spine = identity in the subject's colours, front flap = the headline (story, key plates, actions), inner fold = the tracklist of ratings, shelf of spines = related tapes. It refuses the category default of a dark broadcast header, red accent and stat cards.

OWN-WORLD: Paper #fbfaf5 on desk #e4dfd3, ruled inlay lines, logo red #c8102e, ballpoint ink #1f3a93 on neutral pages; on subject pages the spine field, highlight plate and text ink come from the subject (country schemes in research/country-schemes.json, team colours via the same calm OKLCH tone rules), ink = deep shade of the subject hue at 11:1+. Patrick Hand SC for headings and plates' labels, Kalam only for short notes, Barlow for UI and data, Source Serif 4 for long story paragraphs. Calm score scale (sage, pale sage, sand, terracotta) always with the number; 4px team stripes; muted flag colours on the race-control counter; gold #b8902e only for championships; pencil grey #7d8496 for "not analysed yet".

STORY: A fan lands on a race, reads the story in the owner's voice, sees every driver's score as a tracklist row, taps one to see exactly how it adds up and what it cites, then follows a driver or the season along the shelf. Unanalysed rounds are visibly coming, never broken.

FIRST VIEWPORT: Plain top bar (logo, Home, Seasons, Races, Drivers, Teams, How we rate button). Below, one unfolded tape full-width: spine column in the subject colour with the subject name, front flap (title in Patrick Hand SC, plates for score/winner/confidence, photo or circuit card when available, the opening of the story, primary button), inner fold with the tracklist (analysed rows highlighted and fully clickable with an arrow icon; unanalysed rows pencil grey "not analysed yet"). Home: the latest analysed race on the front flap, its season as the tracklist, the season shelf below. Primary action: open the race / the latest analysed race.

FORM: list position 1 of the bolder hand (dealt leader, cassette j-card), seed:36ef15d0ef174676. Signature interaction: a tracklist row's score opens its breakdown in place (details/summary, hover-enhanced on desktop) with bars to exact length. Motion grammar: the current spine lifts off the shelf; side flip is a quick y-turn; reduced motion holds still.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
