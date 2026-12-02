"""Scale helpers and the §6 pit-stop guide: the only maths code still does on scores (ADR 0004: the council judges scores;
the old §1 start table, additions and §11 weekend weighting are gone).

Pure: no AI, no I/O. Every number comes from the loaded numbers file (`Framework.numbers`).
"""

import math

RATED, NR, NA = "rated", "NR", "N/A"


def clamp(n, x):
    return min(max(x, n["scale"]["min"]), n["scale"]["max"])


def half(x):
    """Nearest half point; ties go up (x.25 -> x.5, x.75 -> x+1)."""
    return math.floor(round(x * 2, 9) + 0.5) / 2


def unrated(status, reason, **extra):
    return {"status": status, "score": None, "breakdown": {"reason": reason, **extra}}


def pit_stop_score(n, stop_times_s, era_median_s):
    """§6 guide: mean stationary time vs that era's median."""
    if not stop_times_s:
        return unrated(NA, "no pit stops")
    p = n["pit_stop_scoring"]
    mean = sum(stop_times_s) / len(stop_times_s)
    raw = p["at_median"] + (era_median_s - mean) * p["per_second"]
    return {"status": RATED, "score": half(clamp(n, raw)),
            "breakdown": {"stops": list(stop_times_s), "mean_s": mean, "era_median_s": era_median_s, "raw": raw}}
