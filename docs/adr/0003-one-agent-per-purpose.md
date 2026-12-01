# 3. One agent per purpose, in a fixed workflow

Date: 2026-11-29 · Status: superseded by 0004

## Context

One big prompt that researches, judges, scores and writes would mix roles that the framework keeps apart: rate an incident before reading the verdict (§8), data before opinion (§10.1), and a name-swap test on every score. It would also be hard to re-run one part, and a small model like Haiku does worse on huge mixed prompts.

## Decision

Each purpose is its own agent with its own prompt, input slice, output schema and tool access. Only the Researcher can use the web. Agents run as a fixed workflow (a DAG). Any judge agent can return a research request when it lacks evidence; this triggers a targeted research round and a re-judge, up to 2 extra rounds, after which the judgment is made with lower confidence or marked N/A. An Auditor agent checks the finished draft against the bias controls before review.

## Consequences

- More AI calls per round (about 60–120), run in parallel up to the concurrency setting.
- Each agent can be re-run, tested and swapped to another model on its own.
- Information hiding is enforced by construction: e.g. the Incident judge never sees the stewards' verdict.
