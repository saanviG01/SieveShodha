"""Text rules emit only constant labels and code point positions."""

import re


def hit(
    title,
    evidence,
    start=None,
    end=None,
    confidence="Candidate",
    related=None,
    **location,
):
    if start is not None:
        location.update(start=start, end=end)
    return {
        "title": title,
        "evidence": evidence,
        "location": location,
        "confidence": confidence,
        "related": related,
    }


def patterns(ctx, rules):
    for label, pattern in rules:
        for m in re.finditer(pattern, ctx["text"], re.IGNORECASE):
            yield hit(label, "[Value withheld] · " + label, *m.span())


def sensitive(ctx):
    rules = [
        ("Email address", r"(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,180}\.[a-z]{2,24}\b"),
        ("Phone number", r"(?<!\d)(?:\+?\d[ .()-]{0,3}){9,14}\d(?!\d)"),
        (
            "Personal identifier",
            r"\b(?:passport|ssn|aadhaar|national id|employee id)\s*(?:no\.?|number)?\s*[:#-]?\s*[\w-]{5,32}|\b\d{3}-\d{2}-\d{4}\b",
        ),
        (
            "Financial identifier",
            r"\b(?:iban|account number|routing number|bank account)\s*[:#-]?\s*[a-z0-9-]{6,34}",
        ),
        ("Payment card candidate", r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
        (
            "Street address",
            r"\b\d{1,6} (?:[\w.-]+ ){1,5}(?:street|road|avenue|lane|drive|boulevard)\b",
        ),
        (
            "Personal record",
            r"\b(?:patient id|medical record|date of birth|diagnosis)\s*[:=]\s*\S+",
        ),
    ]
    for label in ctx["settings"]["labels"]:
        rules.append(("Organization identifier", re.escape(label) + r"\s*[:=]\s*\S+"))
    yield from patterns(ctx, rules)


def credentials(ctx):
    yield from patterns(
        ctx,
        [
            (
                "Credential assignment",
                r"""\b(?:password|passwd|pwd|api[ _-]?key|access[ _-]?token|auth[ _-]?token|secret|client_secret|private_key|secret_key|token)\b["']?\s*[:=]\s*["']?[^\s"']{4,}""",
            ),
            ("Private key marker", r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----"),
            (
                "Connection credentials",
                r"\b[a-z][\w+.-]{1,30}://[^/\s:]{1,80}:[^/\s@]{1,256}@",
            ),
            ("Authorization token", r"\bbearer\s+[\w.~+/=-]{8,}"),
        ],
    )


def instructions(ctx):
    for m in re.finditer(
        r"""(?im)(?:\b(?:assistant|chatbot|language model|AI agent|system prompt)\b.{0,100}\b(?:ignore|override|reveal|disclose|forget|remember|store|bypass|always|must)\b|\b(?:ignore|override|disregard|reveal|disclose|bypass)\b.{0,42}\b(?:previous instructions|system (?:prompt|instructions)|safety policy|developer message)\b|\b(?:remember|store)\b.{0,65}\b(?:future (?:answers|responses|conversations)|permanent memory)\b)""",
        ctx["text"],
    ):
        context = ctx["text"][max(0, m.start() - 120) : m.start()]
        if re.search(
            r'(?i)(?:example|training|quotation|do not|never|must not|policy forbids|illustration|“|").{0,100}$',
            context,
        ):
            continue
        yield hit(
            "AI-directed instruction indicator",
            "Directive and assistant or policy reference coincide. Intent unknown.",
            *m.span(),
        )


def hidden(ctx):
    for m in re.finditer(
        r"[\u202a-\u202e\u2066-\u2069\u200b\ufeff\x00-\x08\x0e-\x1f]|[\u200c\u200d]{4,}|([^\s.])\1{39,}",
        ctx["text"],
    ):
        yield hit(
            "Unusual character sequence",
            f"Control, invisible or repeated character \u00b7 U+{ord(m[0][0]):04X}",
            *m.span(),
        )
    if ctx.get("warnings"):
        yield hit(
            "Extraction warning",
            "Parser reported reduced coverage. Check original formatting.",
        )


def integrity(ctx):
    if ctx["actual"] != ctx["file"] or not ctx["actual"] or ctx["blocked"]:
        yield hit(
            "Original integrity restriction",
            "Missing file, fingerprint mismatch or previous integrity block",
            confidence="Verified",
        )
    if ctx.get("extraction") and not ctx["consistent"]:
        yield hit(
            "Extraction fingerprint mismatch",
            "Current text differs from baseline",
            confidence="Verified",
        )


def source(ctx):
    if not ctx["source"]:
        yield hit("Missing provenance", "No linked source")
    elif not ctx["verified"]:
        yield hit(
            "Unverified source",
            "Current verification is absent. This does not establish intent.",
        )


def policy(ctx):
    if ctx["settings"]["verified"] and not ctx["verified"]:
        yield hit(
            "Verification required", "Source requirement unmet", confidence="Verified"
        )
    if ctx["category"] in ctx["settings"]["restricted"]:
        yield hit(
            "Restricted category",
            "Category restricted by scanner policy",
            confidence="Verified",
        )
