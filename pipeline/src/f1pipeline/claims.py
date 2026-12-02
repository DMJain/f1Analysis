"""Researched claims: the shape research returns and the code-side source rules (spec: Research outputs, stories 28-30;
framework §10, §15). Shared by the season dossier and the weekend research.

A claim is {statement, kind: fact|claim, tier (§10.2), urls, subject, date}. `keep` drops every claim whose only sources
are refused by the §15 rules (blocklisted domain or path, or an opinion-type page such as ratings or power rankings), so
the source rules never depend on the AI alone. `numbered` gives a list its IDs (W001, ...).
"""

from f1pipeline import source_gate

CLAIM = {
    "type": "object", "required": ["statement", "kind", "tier", "urls", "subject", "date"],
    "properties": {
        "statement": {"type": "string", "minLength": 1}, "kind": {"enum": ["fact", "claim"]},
        "tier": {"type": "integer", "minimum": 1, "maximum": 4},
        "urls": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "subject": {"type": ["string", "null"]},  # a driver or team id, or null for the race or season
        "date": {"type": ["string", "null"]},  # the source's date, YYYY-MM-DD
    },
}


def keep(numbers: dict, claims: list[dict]) -> tuple[list[dict], list[dict]]:
    """(kept, dropped). A kept claim loses its refused URLs; a dropped one lists why each of its URLs was refused."""
    kept, dropped = [], []
    for c in claims:
        why = {u: source_gate.refusal(numbers, u) for u in c["urls"]}
        if usable := [u for u in c["urls"] if not why[u]]:
            kept.append({**c, "urls": usable})
        else:
            dropped.append({**c, "reasons": why})
    return kept, dropped


def numbered(items: list[dict], prefix: str) -> list[dict]:
    """IDs in order: W001, W002, ... (the ID comes first, so a file reads ID-first)."""
    return [{"id": f"{prefix}{i:03d}", **x} for i, x in enumerate(items, 1)]
