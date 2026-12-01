# 22: Pilot run and definition of done

**What to build:** Real runs, with the real network and real Haiku, of the three pilot rounds from the Calendar with no manual steps:
- **2024 São Paulo:** wet, chaos, full data
- **2021 Abu Dhabi:** stewarding controversy, title stakes
- **2016 Spain:** thin data, teammate crash

The owner then reviews them against their own judgment. The findings tune the numbers file (the allowances, addition sizes and gap mapping are starting values) and the prompts. This ticket also confirms everything the spec left to check during the build.

See the spec: Further Notes (pilot and definition of done).

**Blocked by:** 21

**Status:** wontfix

- [ ] All three rounds run end to end on Haiku from the Calendar, with no manual steps.
- [ ] Each produces every driver, team and race rating, the stewarding review, the Benchmark, reasons in the owner's voice, sources and an audit.
- [ ] Pulling the network mid-run pauses the run, and Resume finishes it without re-fetching anything.
- [ ] Feedback on one rating re-runs only that part, and a remembered note shows in the next run's record.
- [ ] Publishing gives a site build showing the three rounds, and backups appear in the chosen folder.
- [ ] All automated tests pass.
- [ ] Confirmed during the build and recorded in the spec's Further Notes: the `claude` usage-limit signal, the F1.com Power Rankings blocklist path, and whether Jolpica pit data covers 2011.
- [ ] The owner's calibration review is written down, and the numbers file and prompts are updated with targeted edits only. The framework doc is updated too, if the owner changes a rule.

## Comments

Superseded by `.scratch/council-review/issues/14-live-acceptance.md` (council redesign, ADR 0004).
