"""Researched claims and the blocklist filter (spec: Research outputs; framework §10.2, §15.5).

A claim is {"statement", "kind": "fact"|"claim", "tier": 1-4, "urls": [...], "subject"}: the shape of the weekend dossier
(and the season dossier, which may add fields). Code, not the AI, applies the blocklist: a blocklisted URL is removed from a
claim, and a claim left with no URL is dropped. Every removal is logged as {"what", "item", "reason"}.
"""

from f1pipeline import source_gate

SCHEMA = {"type": "object", "required": ["statement", "kind", "tier", "urls", "subject"], "additionalProperties": False, "properties": {
    "statement": {"type": "string", "minLength": 1}, "kind": {"enum": ["fact", "claim"]}, "tier": {"type": "integer", "minimum": 1, "maximum": 4},
    "urls": {"type": "array", "minItems": 1, "items": {"type": "string"}}, "subject": {"type": "string"}}}


def screen(numbers: dict, claims: list[dict], log: list[dict], what: str = "claim") -> list[dict]:
    """The claims with blocklisted URLs removed; a claim whose only sources are blocklisted is dropped. Both are logged."""
    kept = []
    for c in claims:
        blocked = {u: why for u in c["urls"] if (why := source_gate.blocked_source(numbers, u))}
        for u, why in blocked.items():
            log.append({"what": f"{what} source", "item": c, "reason": f"{u} removed: {why}"})
        if len(blocked) == len(c["urls"]):
            log.append({"what": what, "item": c, "reason": "dropped: every source is on the blocklist (§15.5)"})
            continue
        kept.append({**c, "urls": [u for u in c["urls"] if u not in blocked]})
    return kept


def numbered(items: list[dict], prefix: str) -> list[dict]:
    """IDs in order: W001, W002, ... (the ID comes first, so a file reads ID-first)."""
    return [{"id": f"{prefix}{i:03d}", **x} for i, x in enumerate(items, 1)]
