# 06: LLM runner (claude and opencode drivers)

**What to build:** One interface for running an agent: a prompt, an output schema and a set of tools go in, validated JSON comes out. The claude driver (default, Haiku) and the opencode driver sit behind it, and Settings chooses between them. Hitting a usage limit pauses the queue cleanly. Settings has a "test prompt" button to check the chosen provider works.

See the spec: LLM runner.

**Blocked by:** 01, 03

**Status:** resolved

- [ ] The claude driver:
  - runs in print mode with the model from Settings (default haiku)
  - uses JSON output, the JSON-schema option and strict MCP config
  - sends the prompt on stdin
  - gives an agent no tools unless it is granted them
  - always disallows the built-in web fetch
- [ ] The opencode driver: the same interface, the prompt on stdin, the same MCP config, and the schema enforced by our own validator. Settings marks it "unverified until installed".
- [ ] Output is validated against the agent's schema. On failure: retry once with the validation error appended, then fail the step with the error visible.
- [ ] Usage or rate limit → run status `paused_limit`, the queue pauses, and resume carries on. The exact signal the CLI gives is confirmed in this ticket and recorded in the fake CLI.
- [ ] A network failure from the CLI → `paused_offline`.
- [ ] The concurrency limit (default 3) holds across all parallel calls.
- [ ] Settings: provider, default model, optional per-agent model override, concurrency.
- [ ] Every call is logged: agent, subject, provider, model, prompt hash, duration, cost if reported, raw output.
- [ ] Edge: a prompt over 32k characters works on Windows, because it goes through stdin.
- [ ] Edge: if the CLI prints non-JSON, or JSON wrapped in other text, the JSON is extracted or the call fails cleanly.
- [ ] Edge: if the CLI hangs, a per-call timeout kills it and the step fails in a way that can be retried.
- [ ] Edge: if `claude` isn't logged in, the run fails fast with a clear "log in" message instead of retrying in a loop.
- [ ] Tests run both drivers against the fake CLI.

## Comments

- 2026-11-30: Implemented on integration branch `f1-analysis-system`; all tests pass (`pnpm test`). Remaining owner decisions are listed in the final report.
