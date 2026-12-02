"""The owner's voice sample (spec: Voice): read from voice.md by the Writer and the Settings health check.

The old writer's cite-path validation is gone (ADR 0004: code checks every number in written output instead).
"""

import re
from pathlib import Path

# No sample yet: a story of 10–20 sentences (about two spoken minutes). Replaced by the sample's length once it is pasted.
DEFAULT_STORY = (10, 20)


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
