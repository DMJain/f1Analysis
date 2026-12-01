---
name: F1 Analysis
description: Every race, driver, team and season as a hand-labelled cassette insert, with each score's working one tap away.
colors:
  paper: "#fbfaf5"
  desk: "#e4dfd3"
  desk-admin: "#ece8dd"
  inlay-rule: "#c9d6ea"
  hairline: "#d9d4c6"
  hairline-soft: "#ebe7dc"
  logo-red: "#c8102e"
  ballpoint: "#1f3a93"
  ui-text: "#24314f"
  muted-text: "#5d6a87"
  pencil: "#7d8496"
  gold: "#b8902e"
  gold-ink: "#8a6a16"
  footer-night: "#20283b"
  score-top: "#317061"
  score-top-text: "#f3f1ec"
  score-good: "#8eb5a3"
  score-good-text: "#2a2b30"
  score-par: "#dad0bb"
  score-par-text: "#2a2b30"
  score-poor: "#ac654b"
  score-poor-text: "#f3f1ec"
  score-nr: "#d6d4ce"
  score-nr-text: "#2a2b30"
  state-paused: "#f3e2b0"
  state-paused-line: "#c79a1e"
  state-paused-text: "#5c4400"
  state-failed: "#f3d4cf"
  state-failed-line: "#b5523b"
  state-failed-text: "#7a1f14"
  state-review: "#fff3c4"
  flag-green: "#439960"
  flag-yellow: "#d9b54b"
  flag-red: "#bb5750"
typography:
  display:
    fontFamily: "Patrick Hand SC, Comic Neue, cursive"
    fontSize: "clamp(46px, 5.4vw, 76px)"
    fontWeight: 400
    lineHeight: 0.95
  headline:
    fontFamily: "Patrick Hand SC, Comic Neue, cursive"
    fontSize: "30px"
    fontWeight: 400
    lineHeight: 1.2
  title:
    fontFamily: "Patrick Hand SC, Comic Neue, cursive"
    fontSize: "21px"
    fontWeight: 400
    lineHeight: 1.25
  reading:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.65
  body:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  note:
    fontFamily: "Kalam, Patrick Hand SC, cursive"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.4
  label:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.4
  data:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 700
    lineHeight: 1.3
    fontFeature: "tnum"
  admin-body:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.4
  admin-label:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0.06em"
rounded:
  tape: "2px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s5: "24px"
  s6: "32px"
  s7: "48px"
  s8: "64px"
  rule-gap: "36px"
components:
  button-primary:
    backgroundColor: "{colors.ballpoint}"
    textColor: "{colors.paper}"
    typography: "{typography.body}"
    rounded: "{rounded.tape}"
    padding: "12px 18px"
    height: "48px"
  button-ghost:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ballpoint}"
    rounded: "{rounded.tape}"
    padding: "12px 18px"
    height: "48px"
  nav-rate:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ballpoint}"
    rounded: "{rounded.tape}"
    padding: "8px 14px"
  nav-rate-hover:
    backgroundColor: "{colors.ballpoint}"
    textColor: "{colors.paper}"
  score-plate-top:
    backgroundColor: "{colors.score-top}"
    textColor: "{colors.score-top-text}"
    typography: "{typography.data}"
    rounded: "{rounded.tape}"
    padding: "2px 8px"
    width: "46px"
  score-plate-good:
    backgroundColor: "{colors.score-good}"
    textColor: "{colors.score-good-text}"
  score-plate-par:
    backgroundColor: "{colors.score-par}"
    textColor: "{colors.score-par-text}"
  score-plate-poor:
    backgroundColor: "{colors.score-poor}"
    textColor: "{colors.score-poor-text}"
  score-plate-nr:
    backgroundColor: "{colors.score-nr}"
    textColor: "{colors.score-nr-text}"
  admin-button:
    backgroundColor: "#ffffff"
    textColor: "{colors.ballpoint}"
    typography: "{typography.admin-body}"
    rounded: "{rounded.tape}"
    padding: "7px 12px"
  admin-button-primary:
    backgroundColor: "{colors.ballpoint}"
    textColor: "#ffffff"
  admin-button-publish:
    backgroundColor: "{colors.logo-red}"
    textColor: "#ffffff"
  admin-input:
    backgroundColor: "#ffffff"
    textColor: "{colors.ui-text}"
    rounded: "{rounded.tape}"
    padding: "6px 8px"
  admin-chip-paused:
    backgroundColor: "{colors.state-paused}"
    textColor: "{colors.state-paused-text}"
    typography: "{typography.admin-label}"
    rounded: "{rounded.tape}"
    padding: "4px 6px"
  admin-chip-failed:
    backgroundColor: "{colors.state-failed}"
    textColor: "{colors.state-failed-text}"
  admin-chip-review:
    backgroundColor: "{colors.state-review}"
    textColor: "{colors.ballpoint}"
  admin-chip-published:
    backgroundColor: "{colors.score-top}"
    textColor: "#ffffff"
---

# Design System: F1 Analysis

## Overview

**Creative North Star: "The Season Mixtape"**

Every subject (a race, a driver, a team, a season) is a hand-labelled cassette insert. The **spine** carries identity in the subject's own colours; the **front flap** carries the headline (title, key plates, the opening of the story, the primary action); the **inner fold** is the tracklist of ratings; and a **shelf of spines** holds the related tapes. The page is paper on a desk: warm off-white paper, ruled inlay lines, ballpoint ink, a red logo stamp, hand-lettered headings. It refuses the category default of a dark broadcast header, a red accent and stat cards.

The public site and the admin are one system. The site is the finished tape at reading density; the admin is the bench the tapes are made on: the same paper, ink, spines and score plates on a lighter desk, at working density, with standard web controls (buttons, tabs, selects, inputs, tables, checkboxes) and Patrick Hand SC kept to screen and panel headings.

Colour is per subject. A page sets one subject's theme on its root as CSS custom properties, and every subject-coloured surface reads those properties. Hue carries the identity (a country's researched flag colours, a team's livery); chroma and lightness are calmed in OKLCH so a whole shelf of different countries sits together on the paper.

**Key Characteristics:**
- Paper (`#fbfaf5`) on a desk (`#e4dfd3`; admin `#ece8dd`), with tapes lifted by a soft ambient shadow.
- One subject's colours per page, injected as `--spine`, `--spine-text`, `--hl`, `--hl-text`, `--edge`, `--card`, `--ink`.
- Four faces, each with one job: Patrick Hand SC for headings and plates' labels, Kalam for short notes, Barlow for UI and data, Source Serif 4 for long reading.
- Every score is a calm coloured plate with its number printed on it.
- Near-square corners (2px) everywhere; dashed fold lines; hairline rules.
- One drawn line-icon set; motion limited to the shelf lift, hover nudges and state transitions.

## Colors

A warm paper-and-ballpoint base, a red stamp, and a per-subject theme that supplies the spine, highlight and text ink of every subject page.

### Primary
- **Ballpoint Ink** (`ballpoint`): the ink of neutral pages and of the whole admin: primary buttons, links, the "How we rate" button, focus outlines, nav active text. It is also the default `--spine` and `--ink` when no subject theme applies.
- **Logo Red** (`logo-red`): the logo stamp, the active nav underline, list markers in liner notes, numbered steps, the admin Publish button, and the default `--hl`. It marks, it never floods.

### Subject theme (runtime, from `packages/ui/src/palette.ts`)
Generated from the colour research in `.impeccable/research/` (29 countries from researched flag colours, 23 teams from livery colours); do not edit by hand. `themeVars()` maps a theme onto the page root:
- **Spine** (`--spine` / `--spine-text`): the spine column of the tape, shelf spines, the admin proof's spine and each calendar tile's round-number block.
- **Highlight** (`--hl` / `--hl-text`): the highlight plate on the front flap, the race score on the admin proof; mixed 16-22% into paper for analysed tracklist rows, owner notes and season notes.
- **Ink** (`--ink`): all text, rules, outlines and focus rings on a subject page; a deep shade of the subject hue at 11:1 or better on paper.
- **Edge / Card** (`--edge`, `--card`): edge contrast and the deep card shade carried with each theme.
- **Team stripe**: each team's stripe colour, drawn as a 4px vertical stripe beside a driver's name.
- Unknown subjects fall back to the neutral tape (ballpoint spine, logo-red highlight).

### Score scale
- **Sage** (`score-top`, 9+), **Pale Sage** (`score-good`, 7-8.9), **Sand** (`score-par`, 5-6.9), **Terracotta** (`score-poor`, below 5), **Stone** (`score-nr`, not rated). Each band has a paired text colour; the number is always printed on the plate. The same fills draw the breakdown bars (sand = starting value, sage = additions, terracotta = deductions, ink = total).

### Neutral
- **Paper** (`paper`): every tape, sheet, top bar and admin panel.
- **Desk** (`desk`, `desk-admin`): the page background behind the paper; the admin's desk is lighter.
- **Inlay Rule** (`inlay-rule`): the ruled lines on the inlay (36px rhythm) and the even-row tint of liner-note tables.
- **Hairline** (`hairline`, `hairline-soft`): table rules, panel borders, empty spines.
- **UI Text** (`ui-text`, 10.9:1) and **Muted Text** (`muted-text`, 5.4:1): interface text and labels outside subject ink.
- **Pencil Grey** (`pencil`): "not analysed yet" and nothing else; used at 15px and above.
- **Footer Night** (`footer-night`): the site footer band.
- **Championship Gold** (`gold`, text `gold-ink`): reserved for championships; no shipped surface uses it yet.

### State (admin)
- **Paused** amber, **Failed** clay, **Needs review** butter, **Published** sage (`score-top`), **Running** ballpoint, **Queued** ballpoint outline. Each state chip pairs a fill, a line and a text colour.
- **Race-control flags** (`flag-green`, `flag-yellow`, `flag-red`): muted flag colours for the race-control counter.

### Named Rules
**The One Tape Rule.** One subject's colours per page. A page sets a single theme on its root; other subjects on that page (shelf spines, team stripes) carry only their own small mark.

**The Calm Hue Rule.** Hue carries identity; chroma and lightness are calmed in OKLCH. Text meets WCAG 4.5:1, shapes 3:1, and subject ink reaches 11:1 on paper. New subjects go through the palette generator, never a hand-picked hex.

**The Gold Rule.** Gold means a championship. It is never a highlight, a rating or decoration.

**The Pencil Rule.** Pencil grey means "not analysed yet". An unanalysed round is visibly coming, never broken and never hidden.

## Typography

**Display Font:** Patrick Hand SC (with Comic Neue, cursive)
**Note Font:** Kalam (with Patrick Hand SC, cursive)
**UI/Data Font:** Barlow (with system-ui, sans-serif), weights 400 / 600 / 700, tabular numerals for all figures
**Reading Font:** Source Serif 4 (with Georgia, serif)

**Character:** Hand-lettered small caps label the tape the way a person labels a cassette; Barlow does the bookkeeping in clean tabular figures; Source Serif 4 carries the owner's long-form voice; Kalam is the scribble in the margin.

### Hierarchy
- **Display** (Patrick Hand SC 400, clamp(46px, 5.4vw, 76px), 0.95): the front-flap title of a tape. Balanced wrap.
- **Headline** (Patrick Hand SC 400, 28-40px, 1.1-1.25): fold heads, shelf heads, sheet heads, liner-note h2/h3. Usually sits on a 2-3px ink rule.
- **Title** (Patrick Hand SC 400, 19-23px, 1.2-1.25): tracklist rows, driver names in the working, shelf spine lettering, liner-note h4.
- **Reading** (Source Serif 4 400, 18px/1.65; the front-flap lede is 19px on the 36px ruled line): story paragraphs and the methodology liner notes, max 62-72ch.
- **Body** (Barlow 400, 16px/1.5; 15px in findings): interface prose.
- **Note** (Kalam 400, 15-17px, 1.35-1.5): one-line notes on a row, verdict notes, "awaits" lines, the admin proof's story excerpt.
- **Label** (Barlow 600, 13-15px): meta lines and counts beside headings, in muted ink.
- **Data** (Barlow 700, 15-22px, tabular): score plates and breakdown totals.
- **Admin** (Barlow 400, 14px/1.4 body; table headers and metadata lines Barlow 600 11px, 0.06-0.08em tracking, uppercase).

### Named Rules
**The Four Voices Rule.** Each face has one job. Patrick Hand SC never sets UI controls or data; Kalam never runs longer than a short note; Source Serif 4 is only for long reading; every number is Barlow with tabular numerals.

**The Admin Hand Rule.** In the admin, Patrick Hand SC appears only in screen and panel headings and on the proof; everything else is Barlow.

## Layout

The site content column is up to 1520px wide with 40px side padding (16px below 900px), under a sticky 68px top bar. The tape is a three-column grid: an 80px spine, a front flap (7fr) and an inner fold (9fr), separated by a dashed ink fold line. Below 900px the tape stacks: the spine turns horizontal as a 10px-tall band, the fold line moves to the bottom of the flap, and primary actions stretch full width.

Rhythm is a 4px-based scale (4, 8, 12, 16, 24, 32, 48, 64). Reading text sits on a 36px ruled line. Sheets (secondary panels under a tape) lay out in three or two columns, dropping to two at 1100px and one at 760px. The shelf is a wrapping row of upright spines that becomes a horizontal snap-scrolling strip on phones. Wide tables scroll sideways with edge shadows; words never break letter by letter.

The admin is desktop-only (1280-1920px): a sticky 52px app bar, 20px page padding, 14px base type. Review is a proof sheet (proof on the left, a 470px inspector on the right); Calendar is the deck beside the queue over a wall of round tiles (auto-fill, 210px minimum).

## Elevation & Depth

Depth is physical: paper lifted off a desk. Tapes and sheets carry a soft warm ambient shadow; everything inside them is flat, separated by hairlines, dashed fold lines and ink rules. The admin is flatter still: panels are paper with a 1px hairline border and no shadow.

### Shadow Vocabulary
- **Tape** (`box-shadow: 0 14px 34px rgba(36, 32, 22, 0.14), 0 2px 6px rgba(36, 32, 22, 0.08)`): the unfolded tape on the desk.
- **Sheet** (`box-shadow: 0 6px 16px rgba(36, 32, 22, 0.1)`): secondary sheets beneath a tape.
- **Spine on shelf** (`box-shadow: 0 -3px 8px rgba(36, 32, 22, 0.14)`): resting spines; deepens on hover.
- **Lift** (`box-shadow: 0 18px 30px rgba(36, 32, 22, 0.2)`): the current spine lifted off the shelf.
- **Working card** (`box-shadow: 0 0 0 2px ink, 0 8px 18px rgba(36, 32, 22, 0.12)`): the opened breakdown, outlined in ink.

### Named Rules
**The Paper On Desk Rule.** Only paper lifts. Shadows are warm (rgba 36, 32, 22), never neutral grey, and never sit on controls or plates.

## Shapes

Corners are near-square (2px) on plates, buttons, chips, rows and spines: printed card stock, not app pills. Folds are 2px dashed lines in ink at 30% on paper. Heads sit on solid ink rules (2-3px). Ruled inlay lines repeat every 36px. Spines are tall narrow rectangles lettered bottom to top. Team identity is a 4px vertical stripe with a 1px radius beside the name. Icons are one drawn set on a 24px grid with a 2px round stroke in currentColor.

## Components

### Buttons
Solid ink, confident, card-stock square.
- **Shape:** near-square (2px), 48px minimum height on the site.
- **Primary:** ink fill, paper text, Barlow 700 16px, 12px 18px padding, 2px ink border; a trailing arrow icon nudges 3px right on hover; presses down 1px.
- **Ghost:** transparent with ink text and border; hover tints paper with 8% ink.
- **Top-bar "How we rate":** ballpoint outline, fills ballpoint on hover and when current.
- **Admin:** white with a 1px ballpoint border, 7px 12px; primary is ballpoint filled; Publish is logo red; disabled drops to 45% opacity.

### Score Plates
The signature unit of data. A Barlow 700 tabular number on a calm band colour, 46px minimum width (64px large), 2px corners. Never a bare number, never colour without the number.

### Front-flap Plates
Small labelled plates for score, winner and confidence: highlight (`--hl`), ink, or plain (paper with a 2px ink-tinted inset outline).

### Chips (admin)
Barlow 600 11px uppercase, 1px border, 2px corners. States: none (white, muted), queued (ballpoint outline), running (ballpoint fill), paused (amber), failed and audit (clay), needs review (butter with ballpoint), published (sage).

### Cards / Containers
- **Tape:** spine, flap and fold on paper with the tape shadow; optional ruled inlay.
- **Sheet:** paper, 20px 24px padding, sheet shadow, head on a 2px ink rule.
- **Admin panel and tile:** paper with a 1px hairline border, no shadow; a checked tile turns butter with a ballpoint border.

### Inputs / Fields
Admin only. White field, 1px warm grey border (`#b9b3a3`), 2px corners, 6px 8px padding; focus is a 2px ballpoint outline with the border turning ballpoint. Checkboxes are 16px with a ballpoint accent. The caret takes the page ink.

### Navigation
- **Site top bar:** paper, sticky, 68px; red logo stamp in Patrick Hand SC; Barlow 600 16px links with a 3px underline (hairline on hover, logo red when current); the rate button pushed right. Below 900px the links drop to a scrolling second row.
- **Admin app bar:** the same at 52px, with a live queue status (dot plus text) and Resume on the right.
- **Admin tabs:** Barlow 600, 2px ballpoint underline when current, red count badge.

### Tracklist (signature)
The inner fold. Rows in Patrick Hand SC 19px on a 36px minimum height: track number, name with a Kalam note, team stripe, score plate, arrow. Analysed rows are fully clickable on a 20% highlight tint with an ink inset outline on hover; unanalysed rows are pencil grey reading "not analysed yet".

### Working (signature)
A rated row's score opens its breakdown in place (details/summary). Each step is a bar drawn to exact length on a 10% gridded track: sand start, sage additions, terracotta deductions, ink total, dashed line for neutral steps. Owner notes sit on highlight-tinted paper. In the admin the same working is an ordered table with a right-aligned running value.

### Shelf (signature)
Upright 50 x 176px spines in each subject's colours, lettered bottom to top with a small tabular meta line. The current spine lifts off the shelf (520ms, expo-out); hovered spines rise 6px. Empty spines are paper with a hairline and pencil lettering.

### Liner Notes
Long documents (methodology) as Source Serif 4 at 18px/1.65, max 72ch, with hand-lettered headings, red list markers, ink-ruled tables with inlay-tinted even rows, and dashed rules between parts.

## Do's and Don'ts

### Do:
- **Do** set exactly one subject theme on the page root with `themeVars()` and read colour through `--spine`, `--hl`, `--ink` and their text pairs.
- **Do** add new countries and teams through the palette generator and the colour research, keeping WCAG 4.5:1 text, 3:1 shapes and 11:1 ink.
- **Do** print the number on every score plate and use Barlow tabular numerals for every figure.
- **Do** show unanalysed subjects in pencil grey (`#7d8496`) as "not analysed yet".
- **Do** keep corners at 2px and lift only paper, with warm shadows.
- **Do** use the shared drawn icon set (24px grid, 2px round stroke, currentColor) and hold still under reduced motion.

### Don't:
- **Don't** use gold for anything but championships.
- **Don't** put two subjects' theme colours on one page.
- **Don't** add eyebrow or kicker labels above headings.
- **Don't** use glyph or emoji characters as icons.
- **Don't** put a one-sided coloured bar on a box (a border on one side of a card or row); team identity is the separate 4px stripe beside the name.
- **Don't** set UI controls or data in Patrick Hand SC or Kalam, or long reading in Barlow.
- **Don't** default to a dark broadcast header, a red accent on grey, or stat cards.
