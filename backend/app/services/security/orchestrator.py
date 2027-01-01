import time

from .registry import REGISTRY, digest
from .risk import assess


def inspect(ctx, config, pulse=lambda *a: None):
    rs = config["rules"]
    codes = config["codes"]
    findings = {}
    runs = []
    complete = True
    for code, (fn, *_) in REGISTRY.items():
        pulse(code, len(runs) * 90 // len(rs))
        start = time.monotonic()
        limit = ""
        status = "Completed"
        before = len(findings)
        text_check = code not in ("integrity", "source", "policy")
        total = ctx["total"] if text_check else 1
        units = 0
        if code not in codes or not rs[code]["enabled"]:
            status = "Skipped"
            limit = "Outside profile" if code not in codes else "Disabled"
        elif not fn:
            status = "Unavailable"
            limit = "No configured local NLP provider"
        elif text_check and not ctx["text"]:
            status = "Unavailable"
            limit = "Missing extraction"
        else:
            try:
                units = len(ctx["text"]) if text_check else 1
                for item in fn(ctx):
                    item.update(code=code, severity=rs[code]["severity"])
                    fp = digest(
                        [code, item["title"], item["location"], item["related"]]
                    )
                    findings[fp] = dict(**item, fingerprint=fp)
                    if len(findings) - before >= 100:
                        status, limit = "Partial", "Finding cap reached"
                        break
                if units < total or (text_check and ctx.get("warnings")):
                    status, limit = "Partial", "Extraction or inspection limit"
                if code == "hidden":
                    limit += (
                        " Extracted text only. Embedded objects and layout unavailable."
                    )
                if code in ("duplicates", "conflict"):
                    limit += " Up to 40 recent same-owner versions, first 12000 characters. Existing vectors only."
            except Exception:  # noqa: BLE001 - isolate detector faults without disclosing text
                status, limit = "Failed", "Detector failed"
        if status not in ("Completed", "Skipped") or (
            status == "Skipped"
            and code in config["settings"]["required"]
            and code in codes
        ):
            complete = False
        runs.append(
            {
                "code": code,
                "status": status,
                "inspected": units,
                "total": total,
                "count": len(findings) - before,
                "duration_ms": round((time.monotonic() - start) * 1000),
                "limitation": limit.strip(),
            }
        )
    complete = (
        complete
        and any(r["status"] == "Completed" for r in runs)
        and bool(ctx["text"])
        and ctx["consistent"]
    )
    items = list(findings.values())
    return items, runs, assess(items, config["settings"], rs, complete)
