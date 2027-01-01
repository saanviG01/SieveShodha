"""Bounded same-owner comparisons. No candidate text leaves this module."""

import re

from .content import hit


def terms(text):
    return set(re.findall(r"\w+", text.casefold()))


def duplicates(ctx):
    seen = set()
    for m in re.finditer(r"[^\n]{40,}", ctx["text"]):
        line = m[0].strip()
        if line in seen:
            yield hit(
                "Repeated paragraph", "Identical line", *m.span(), confidence="Exact"
            )
        seen.add(line)
    words = terms(ctx["text"])
    for row in ctx["peers"]:
        ref = {"related": row["id"], "number": row["number"]}
        if not ctx["memory"] and row["file"] == ctx["file"] and row["file"]:
            yield hit("Identical file", "SHA-256 match", confidence="Exact", **ref)
        elif row["digest"] == ctx["digest"]:
            yield hit(
                "Identical extracted text", "SHA-256 match", confidence="Exact", **ref
            )
        elif ctx["profile"] != "Quick":
            other = terms(row["text"])
            similarity = len(words & other) / max(1, len(words | other))
            if similarity >= ctx["settings"]["similarity"]:
                yield hit(
                    "Similar vocabulary", f"Token Jaccard {similarity:.3f}", **ref
                )
    for row in ctx.get("semantic", []):
        if (
            not row["exact"]
            and row["score"] >= ctx["settings"]["similarity"]
            and ctx["profile"] != "Quick"
        ):
            yield hit(
                "Related memory",
                f"MiniLM cosine {row['score']:.3f}",
                related=row["version"],
                chunk=row["chunk"],
                other_chunk=row["other"],
            )
        elif row["exact"]:
            yield hit(
                "Identical segment",
                "Memory digest match",
                related=row["version"],
                chunk=row["chunk"],
                other_chunk=row["other"],
            )


def claims(text):
    for m in re.finditer(r"[^.!?\n]{5,300}(?=[.!?\n]|$)", text):
        sentence = " ".join(m[0].casefold().split())
        if not re.search(
            r"\b(leave|days?|hours?|books?|limit|allowed|permitted|eligible|opens?|closes?|deadline|effective|must|may|maximum|minimum|entitled)\b",
            sentence,
        ):
            continue
        values = list(
            re.finditer(
                r"\b(?:\d{4}-\d\d-\d\d|\d{1,2}:\d\d|\d{1,4}|not allowed|allowed|prohibited|permitted|eligible|ineligible)\b",
                sentence,
            )
        )
        for v in values:
            if v[0].isdigit() and 1900 <= int(v[0]) <= 2100:
                continue
            if "-" in v[0] and not re.search("deadline|effective", sentence):
                continue
            kind = "condition" if v[0].isalpha() or " " in v[0] else "value"
            yield (sentence[: v.start()], kind, sentence[v.end() :]), (v[0], m.span())


def conflict(ctx):
    local = dict(claims(ctx["text"]))
    for row in ctx["peers"]:
        if row["scope"] != ctx["scope"]:
            continue
        for key, (val, span) in claims(row["text"]):
            if key in local and local[key][0] != val:
                yield hit(
                    "Potential policy conflict",
                    "Same wording with differing " + key[1] + " · both values withheld",
                    *local[key][1],
                    related=row["id"],
                    number=row["number"],
                    other_start=span[0],
                    other_end=span[1],
                )
