# 01: AI roles from one config file

**What to build:** The owner defines every AI role (researcher, season researcher, Retriever, council member, Chair, Writer) in one config file at the repo root. Each role is a command line plus how its output is read, so switching a role to opencode, Gemini CLI, Codex or another model is a one-line edit. The existing runner (process tracking, cancel, usage-limit, offline and not-logged-in handling, concurrency slots, call log) is kept and driven by this file. Settings shows each role and health-checks it. Spec: "AI role config", "Models and configuration" stories 73–80; ADR 0004.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] Each role has: command template (placeholders for model, schema, prompt), model, effort, schema mode (`flag`: the CLI enforces it; `prompt`: the schema goes in the prompt and our code validates and retries once), output reader (claude JSON `structured_output`/`result`, codex output file, gemini `response`, opencode last text event), allowed tools, time budget, concurrency.
- [ ] Presets for the Claude Code CLI (print mode, JSON output, schema flag, tool allow-list, a permission mode that never prompts, no session saved, prompt on stdin), opencode, Gemini CLI and Codex. Default: every role on Haiku via Claude; the Chair on Opus at low effort.
- [ ] Startup: the Claude preset uses the fastest flags that keep the subscription login (not `--bare`, which needs an API key). Per-call startup time is measured and logged with each call.
- [ ] Each call logs the role, the resolved command, model, duration and startup time; each run records the command and model per role.
- [ ] Settings screen and API list the roles from the file (read-only) and run a health check per role (a tiny schema call); a missing CLI, a not-logged-in CLI or a bad config shows a clear message per role, never a crash.
- [ ] An invalid config file (unknown role, missing field, unknown preset) is refused at load with a message naming the field.
- [ ] Tests through the runner seam with the fake AI CLI: a `flag` role and a `prompt` role (bad JSON retried once, then `InvalidOutput`); a role switched to the opencode preset produces the right command and parses its output; a missing CLI; the real-CLI guard still fails any test that reaches a real CLI.

## Comments

- 2026-12-02 (Claude): resolved: implemented on the integration branch `council-review` (merged, code-reviewed, review fixes in); full pipeline suite green. Live results are recorded on ticket 14.
