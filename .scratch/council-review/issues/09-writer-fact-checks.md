# 09: Writer and fact checks

**What to build:** The Writer turns the Chair's verdicts into the race story, the video script and a long-form Substack article, plus an evidence file. Then code checks every number in everything written. A failed check corrects or strips, never fails the round. Spec: "Writer", "Checks", stories 64–72; framework §12 (data hygiene).

**Blocked by:** 08

**Status:** resolved

- [ ] Writer (Haiku, file tools only) reads the Chair's verdicts, `voice.md` and the evidence; adds no facts. Outputs:
  - race story (300–500 words)
  - video script (headline, race story, "what should have happened", driver lines in finishing order, team lines, stewarding verdicts, three things a casual viewer missed)
  - article (about 2,000–3,000 words)

  The article runs as a parallel call.
- [ ] Evidence file: every claim in the written output with its fact ID or source URL; built by code from the Chair's and council's references, not by the AI.
- [ ] Number check over all Chair and Writer text: extract numbers, positions, laps, gaps, times and points; match against the data sheet (allowing stated rounding, "about"). Mismatches go back to the stage that wrote them in one correction call; still-wrong figures are removed or marked unverified. A numbers-check summary is saved with the run.
- [ ] Wording check: loaded words in verdicts and "why" lines (a list in the numbers file: robbed, gifted, choked, and so on) are flagged for the owner, not removed.
- [ ] The export script (video script) uses the new outputs; export still works for older runs.
- [ ] Tests through the run seam with the fake AI CLI, using facts from `calibration/verdicts.md`:
  - "won by 8 seconds" where the sheet says 5.5 (2010 Bahrain), corrected on the retry
  - a wrong lap that stays wrong after the retry, stripped and logged, run still reaches needs_review
  - "about 6 seconds" within rounding, accepted
  - a "robbed" in a verdict, flagged
  - the script contains the headline and drivers in finishing order

## Comments

- 2026-12-02 (implementer, ticket-09-writer): decisions made with the owner away.
  - Stage order: chair, writer, checks, save. `save` now builds ratings from the *checked* Chair texts (a corrected or stripped why reaches the review), and the race rating's paragraph is the Writer's race story (so `/runs/{id}/race` `story` and the site export get it with no other change). `/runs/{id}/verdicts` reads the checked texts too. The checks stage re-stores the checked headline on the run.
  - The Writer writes the parts (story, "what should have happened", a line per driver/team/stewarding decision, three missed lines; article in a parallel call); code assembles the video script, so the headline and the finishing order (race classification in the data sheet) are always right. A subject without a Writer line keeps the Chair's why. Word counts outside 300-500 / 2,000-3,000 are logged in `log`, not sent back (cost; the prompt states them).
  - Number check: kinds checked are gaps/times ("5.5 s", "1:54.2"), "lap N", positions ("P3", or an ordinal read as a place: "finished 3rd", "3rd place" — not "his 3rd win") and "N points". Candidates are the sheet values (with research facts) of the drivers/teams the sentence names or the text's place names, plus race-level values; finishing gaps of adjacent cars and of any two named drivers. Precision: half a unit of the last digit written; "about/around/nearly..." widens to 10% (at least one unit; laps ±2). A lap is wrong if beyond the laps the named drivers ran, or, in a pit/stop sentence where the sheet has their stops, not one of their stop laps. When the sheet has nothing of a kind to compare against, the figure is accepted (unverifiable is not wrong). Points ≤ the scale's top are accepted (could be a rating). These are `shortcut:` limits noted in checks.py.
  - Correction: one call per stage that wrote wrong figures (Chair and/or Writer, in parallel, role chair/writer, in the round folder), with the paths, texts and figures. Afterwards a still-wrong figure's sentence is removed; if that would empty the text it stays with "[unverified]" after the figure. A failed correction call is logged and the figures are stripped; the round never fails on a check.
  - Wording: `loaded_words` in framework.yaml (in SCHEMA), whole words, any case, over all Chair and Writer texts (flag only).
  - Evidence file: every Chair text that cites IDs (in its text, or its `fact_ids` / `missed.ids` / stewarding decision) and every council member evidence point, each ID resolved to its data-sheet fact, dossier claim or ledger entry (with URLs); unknown IDs marked `missing`.
  - The old writer's cite-path validation was already gone (writing.py keeps only the voice sample helpers); nothing more to remove.
  - Export script: a run with a checks stage exports its script (plus a line naming run/version/state); older runs export as before.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
