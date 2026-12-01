# 1. Code computes scores; the AI only makes judgment calls and writes reasons

Date: 2026-11-29 · Status: superseded by 0004

## Context

The framework says "data decides the score" (§10.1). An LLM asked for a final 1–10 score tends to drift, can't be audited, and changes between models (Haiku now, maybe DeepSeek through opencode later).

## Decision

Python computes everything the data allows: pace model, fuel-corrected long runs, teammate deltas, position changes, pit times vs era median, SC windows. The AI returns structured JSON for judgment calls only (pass classification, fault split, impact band, Benchmark decisions, stewarding verdict) plus the reasons. Code then applies the §1 scoring flow and the §5 deduction formula, clamps to 1–10 and rounds to half points.

## Consequences

- Scores can be repeated and audited, and models can be compared on the same race.
- Every framework rule with a number in it must also exist in code, and must be kept in sync with the doc.
- The AI can't "feel" a score up or down. Only the owner's eye test can.

## Amendment (2026-11-29): judgment inside ranges, and team/race categories

Not every rating can be a hard number. The AI's read of how the weekend went (a fighting drive or a lucky one, a sharp team or a messy one, a thrilling race or a dull one) decides **where inside each code-defined range** an addition, impact band or fault share lands, and the reason must explain that read. Code still sets the ranges, sums, caps, clamps and rounds.

Team and race categories that data can't compute (strategy, operations, driver management, car fit; all race categories except the computed pre-race expectation) are scored 1–10 directly by a judge agent from the evidence. This is the one place the AI gives a score. Pit stops and reliability stay computed. Code takes the weighted mean.
