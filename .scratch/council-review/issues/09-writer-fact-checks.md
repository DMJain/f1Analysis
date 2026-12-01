# 09: Writer and fact checks

**What to build:** The Writer turns the Chair's verdicts into the race story, the video script and a long-form Substack article, plus an evidence file. Then code checks every number in everything written. A failed check corrects or strips, never fails the round. Spec: "Writer", "Checks", stories 64–72; framework §12 (data hygiene).

**Blocked by:** 08

**Status:** ready-for-agent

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
