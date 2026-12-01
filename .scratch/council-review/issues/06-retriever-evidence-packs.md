# 06: Retriever and evidence packs (the RAG layer)

**What to build:** The Retriever agent turns the round folder into one **evidence pack** per driver, per team and for the race, so every council member starts from the same complete, well-ordered evidence. Code then proves each pack is real: no invented IDs, no invented quotes, gaps visible. Spec: "The round folder (the RAG store)", stories 38, 38a, 38b; glossary: Evidence pack.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Code first indexes the round folder: a manifest of files (data sheet, ledgers, dossiers, source pages with their URLs and titles, anchors, framework sections, earlier rounds' verdicts) that the Retriever reads first.
- [ ] The Retriever role (Haiku, file tools only, working directory = the round folder, no web) runs in a few parallel batches of subjects. For each subject and each §2.4 checklist item it returns:
  - data-sheet fact IDs
  - ledger entries
  - dossier claim IDs with tier and URL
  - short quoted passages with the file they came from
  - or `gap` with what's missing
- [ ] Code verifies every pack: each ID exists in the folder; each quote is an exact passage of the named file (whitespace-normalised); each checklist item is filled or a gap. Failures go back to the Retriever once with the list; what still fails is dropped and logged. A pack is never empty: the subject's data-sheet facts and ledger entries are always included by code.
- [ ] Packs are saved in the round folder in a fixed, readable layout (subject, then checklist item, then evidence) that the council reads.
- [ ] Budget about 1.5 minutes for the stage.
- [ ] Tests through the run seam with the fake AI CLI:
  - a pack citing a nonexistent fact ID, corrected on retry
  - a quote that isn't in its file, dropped after the retry
  - a checklist item marked as a gap
  - a batch failing twice (its subjects get code-only packs, logged, run continues)
  - packs for a sprint weekend include sprint facts
  - a driver who did not start gets a pack saying so
