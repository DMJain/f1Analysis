"""The stage engine: a run is a fixed sequence of stages (spec: Stages and time budget; ADR 0004).

A stage declares its name, what it reads (earlier stages' outputs, plus `params`), its budget (seconds, from the numbers
file's `stage_budgets`), the function that makes its output and, optionally, where else its output goes (`store`). The
engine hashes only what the stage reads, so a retry or resume skips every stage whose saved output matches its inputs and
reruns only the failed stage and those after it. Each output is saved as a step record (step = stage name, subject
"round") and as `<name>.json` in the run's round folder. A stage over budget is stopped (its AI calls killed, or at its
next step) and retried once; a second overrun fails the run at that stage, resumable.
"""

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from f1pipeline import llm

SUBJECT = "round"  # a stage's step record: (run, stage name, "round", input hash)


@dataclass(frozen=True)
class Stage:
    name: str
    run: Callable  # (ctx, inputs) -> JSON output; inputs = {read stage: its output, **params(ctx)}
    reads: tuple[str, ...] = ()  # earlier stages whose outputs this stage reads
    params: Callable | None = None  # (ctx) -> dict of other inputs it reads (hashed too)
    store: Callable | None = None  # (ctx, output): also write the output elsewhere (ratings); runs on fresh and saved outputs
    budget: str = ""  # key in the numbers file's stage_budgets; default: the name
    folder: bool = True  # save the output in the round folder (False: the AI roles reading the folder must not see it)


class Overrun(Exception):
    """The running stage went over its budget: its calls were killed, or it was stopped before its next step."""


class StageFailed(Exception):
    """A stage overran its budget twice: the run fails at that stage (resume retries it)."""


def folder(config, run_id: int) -> Path:
    """The run's round folder: every stage output, read by the AI roles with file tools (spec: The round folder)."""
    return config.data_dir / "runs" / str(run_id)


def budget_of(numbers: dict, stage: Stage) -> float:
    return numbers["stage_budgets"][stage.budget or stage.name]


def run(ctx, stages: list[Stage]) -> dict:
    """Run every stage in order; returns {stage name: output}."""
    outputs: dict = {}
    for s in stages:
        inputs = {r: outputs[r] for r in s.reads} | (s.params(ctx) if s.params else {})
        out = _attempt(ctx, s, inputs)
        if s.folder:
            path = folder(ctx.config, ctx.run_id) / f"{s.name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
        if s.store:
            s.store(ctx, out)
        outputs[s.name] = out
    return outputs


def _attempt(ctx, s: Stage, inputs: dict):
    budget = budget_of(ctx.framework.numbers, s)
    for attempt in (1, 2):
        ctx.overran = False
        timer = threading.Timer(budget, _overrun, (ctx,))
        timer.daemon = True
        ctx.deadline = time.monotonic() + budget
        timer.start()
        try:
            return ctx.step(s.name, SUBJECT, inputs, lambda: s.run(ctx, inputs), budget=budget)
        except Overrun:
            pass
        finally:
            timer.cancel()
            ctx.deadline = None
            if ctx.overran:
                llm.clear_interrupt(ctx.run_id)  # the kill was ours, not a cancel: later calls may run
    raise StageFailed(f"the {s.name} stage ran over its {budget:g} s budget twice; resume the run to retry it")


def _overrun(ctx) -> None:
    ctx.overran = True
    llm.interrupt(ctx.run_id)
