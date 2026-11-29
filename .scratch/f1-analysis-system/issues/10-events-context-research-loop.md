# 10: Events, Context and the research loop

**What to build:**
- The **Context** agent fills the context-card fields data can't: upgrades, seat pressure, team status, team orders.
- The **Events** agent logs every uncontrollable event with its effect and how it's neutralised for the driver and the team. It also checks claimed problems and owner observations against lap data.
- Neutralisation now flows into scoring.
- Any judge can ask for more research. The Researcher answers and the judge re-runs, up to 2 extra rounds. After that the judge decides with low confidence, or marks the category N/A.

See the spec: Agents, Workflow (research requests); framework §2.1, §2.2.

**Blocked by:** 08, 09

**Status:** resolved

- [ ] The Context agent fills only the fields data can't, each with finding ids. Fields it can't fill stay unknown.
- [ ] The Events agent logs every §2.2 event type: hit by another car, mechanical failure, team error, safety car / VSC / red-flag timing, debris, blocked in qualifying, weather timing, team orders. Each has its effect in positions or time, and its treatment for the driver and the team.
- [ ] Neutralisation works both ways: positions lost *and* gained purely through timing are removed. It feeds the starting point.
- [ ] Safety-car credit is split: a gain from the driver's own call goes to the driver, a gain from the team's call goes to team strategy, and pure timing luck is neutralised.
- [ ] Claimed problems (team statements, owner observations) are checked against lap data. A claim the data doesn't support neutralises nothing.
- [ ] Research requests: any judge may return questions. The Researcher answers them and the judge re-runs, up to 2 extra rounds per judge (set in the numbers file). After the cap the judgment is low confidence or N/A, and review shows it.
- [ ] Research requests are stored along with the findings they produced.
- [ ] Edge: one safety car helps some drivers and hurts others, and each one is neutralised correctly.
- [ ] Edge: a driver who ignores team orders is rated on merit. The disobedience is flagged in their notes and under the team's driver management.
- [ ] Edge: a free tyre change under a red flag is neutralised as timing luck.
- [ ] Edge: a judge asks a question the Researcher can't answer, and the loop ends cleanly at the cap.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
