from .registry import LEVELS


def assess(findings, opts, rules, complete):
    starts = [0, *opts["bands"]]
    points = {}
    for f in findings:
        code = f["code"]
        rank = LEVELS.index(f["severity"])
        points[code] = starts[rank] + rules[code]["weight"] if rank else 0
    base = max(points.values(), default=0)
    extra = min(12, 3 * max(0, sum(x > 0 for x in points.values()) - 1))
    score = min(100, base + extra)
    level = LEVELS[max(i for i, v in enumerate(starts) if score >= v)]
    return {
        "score": score if complete else None,
        "level": level if complete else "Incomplete",
        "breakdown": {
            "policy": "peak-1",
            "bands": opts["bands"],
            "points": points,
            "peak": base,
            "additional": extra,
        },
        "verdict": ("Findings detected" if findings else "No findings detected")
        if complete
        else "Incomplete",
    }
