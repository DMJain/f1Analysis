# 06: Retriever and evidence packs (the RAG layer)

**What to build:** The Retriever agent turns the round folder into one **evidence pack** per driver, per team and for the race, so every council member starts from the same complete, well-ordered evidence. Code then proves each pack is real: no invented IDs, no invented quotes, gaps visible. Spec: "The round folder (the RAG store)", stories 38, 38a, 38b; glossary: Evidence pack.

**Blocked by:** 05

**Status:** resolved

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

## Comments

- 2026-12-02: Implemented on branch `ticket-06-retriever` (module `pipeline/src/f1pipeline/evidence.py`, stage `evidence`, tests `pipeline/tests/test_evidence.py`). Decisions made while the owner was away:
  - **Subjects and files.** Subjects are a driver id, `team:<team id>` and `race`; each pack is saved as `packs/<subject with ":" -> "-">.json` (`evidence.pack_file`), plus the whole stage output in `evidence.json`. Layout: subject header (kind, name, team, did_not_start, note, source retriever|code), then `items` in checklist order (item, question, facts, ledger, claims with statement/tier/urls, quotes with file/url/text, gap), then `facts` and `ledger` (the subject's data-sheet facts and ledger entries, always added by code).
  - **Race checklist.** §2.4 has driver and team checklists only; the race's checklist is the six §7 categories plus the §8 stewarding review.
  - **Batches.** Subjects (drivers, then teams, then the race) are split into 3 contiguous batches (`BATCHES`), run in parallel; spec says 2-4 calls.
  - **Verification retry is ours, not llm's schema retry.** The Retriever is called without an `Agent.check`; code verifies the answer and, on failures, calls once more with `rejected: [...]` in the input. That way what still fails after the retry can be dropped and logged instead of failing the call. Claim tier/URL and quote URLs come from the folder, not from the AI. Quotes are stored whitespace-normalised. Packs for subjects outside the asked batch are ignored.
  - **Batch failure.** A batch whose call raises `CallFailed`/`InvalidOutput` is retried once; a second failure gives its subjects code-only packs (every item a gap naming the Retriever failure), logged; usage limit, offline, cancel and overrun still stop the run as before. If only the correction call fails, the first answer's verified parts are kept.
  - **Index.** `framework.md` (the doc as it stood for this run) is written into the folder; the manifest lists each file with a one-line description and sha256, every saved source page (file, URL, title, published), the framework's section headings, the anchors (§9.1 in framework.md) and the earlier rounds in `season_dossier.json`. The manifest's hash keys the Retriever calls. Pages whose URL is on the §15.5 blocklist are left out of the index (and so can't be quoted): that is the stage's "apply the blocklist". Ledgers are already validated by the weekend research stage's check (known drivers, splits adding to 100), so this stage doesn't re-validate them. Voice guide and calibration notes are not copied into the folder yet (Writer/Chair tickets).
  - **Did not start.** A driver whose race classification says did_not_start gets `did_not_start: true` and a `note` saying so.
  - **Council tracer.** The council stage now reads `evidence` and gets `evidence: {manifest, packs: {subject: file}, sha256}` in its input; its prompt says to read the packs first, then the data sheet and folder.

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
