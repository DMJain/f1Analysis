"""The Writer's output shape (spec: Voice): every sentence carries its citations, and the citations must resolve.

A sentence is `{text, cites}`. Its cites must be dotted paths of the writer's own input or ids it carries (F12, E3, I1,
S2): `check` rejects a citation that doesn't resolve, and the call is retried like a schema error.
Lengths are in the schema too: a one-liner is one sentence, a paragraph 3–6, the race story about the sample's length.
"""

import re
from pathlib import Path

PARAGRAPH = (3, 6)
# No sample yet: a story of 10–20 sentences (about two spoken minutes). Replaced by the sample's length once it is pasted.
DEFAULT_STORY = (10, 20)


def citable(inputs) -> list[str]:
    """Every dotted path in the input (list items by index), plus every string `id` it carries."""
    out: set[str] = set()

    def walk(x, path):
        if path:
            out.add(path)
        if isinstance(x, dict):
            if isinstance(x.get("id"), str):
                out.add(x["id"])
            for k, v in x.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}.{i}")

    walk(inputs, "")
    return sorted(out)


SENTENCE = {"type": "object", "required": ["text", "cites"], "properties": {
    "text": {"type": "string", "minLength": 1}, "cites": {"type": "array", "minItems": 1, "items": {"type": "string"}}}}


def sentences(bounds=PARAGRAPH) -> dict:
    return {"type": "array", "minItems": bounds[0], "maxItems": bounds[1], "items": SENTENCE}


def uncited(x):
    """The writer's input without the judges' `cites`/`ref`: they point into the judges' input, so the writer can't cite them."""
    if isinstance(x, dict):
        return {k: uncited(v) for k, v in x.items() if k not in ("cites", "ref")}
    return [uncited(v) for v in x] if isinstance(x, list) else x


def check(inputs):
    """The writer's extra validation: every sentence's cites resolve in `inputs`."""
    known = set(citable(inputs))

    def unresolved(x):
        if isinstance(x, dict):
            return [c for c in x.get("cites") or [] if c not in known] if "text" in x else [c for v in x.values() for c in unresolved(v)]
        return [c for v in x for c in unresolved(v)] if isinstance(x, list) else []

    return lambda output: (bad := unresolved(output)) and f"these cites don't resolve to an input path or id: {sorted(set(bad))}"


def text(written) -> str:
    """The plain text of a sentence or a list of sentences."""
    return " ".join(s["text"].strip() for s in written) if isinstance(written, list) else written["text"].strip()


def sample(voice_path: Path) -> str | None:
    """The owner's sample from voice.md (the text under "## Sample", comments dropped); None while the slot is empty."""
    doc = voice_path.read_text(encoding="utf-8")
    part = doc.split("## Sample", 1)[1].split("\n", 1)[-1] if "## Sample" in doc else ""
    part = re.sub(r"<!--.*?-->", "", part, flags=re.S).strip()
    return part or None


def story_bounds(voice_path: Path) -> tuple[int, int]:
    """The race story's sentence range: the sample's sentence count ±25%, or the default while there is no sample."""
    s = sample(voice_path)
    if s is None:
        return DEFAULT_STORY
    n = len([x for x in re.split(r"(?<=[.!?])\s+", s) if x.strip()])
    return max(3, round(n * 0.75)), max(4, round(n * 1.25))
