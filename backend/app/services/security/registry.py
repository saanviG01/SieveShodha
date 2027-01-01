import json
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.common import Category
from app.scanner_db import Rule, Settings
from app.services.fingerprint import sha

from . import comparison, content

LEVELS = ["Informational", "Low", "Medium", "High", "Critical"]
REGISTRY = {
    "integrity": (
        content.integrity,
        "Critical",
        "Compare file and extraction hashes",
        "Investigate storage and verify integrity.",
    ),
    "source": (
        content.source,
        "Low",
        "Check source ownership and verification",
        "Confirm provenance with the owner.",
    ),
    "instructions": (
        content.instructions,
        "High",
        "Match contextual AI directives",
        "Check whether instructions belong to the document.",
    ),
    "sensitive": (
        content.sensitive,
        "Medium",
        "Match labeled records and identifier formats",
        "Check consent and minimize personal data.",
    ),
    "credentials": (
        content.credentials,
        "High",
        "Match assignment, key and connection formats",
        "Follow the organization credential handling process.",
    ),
    "hidden": (
        content.hidden,
        "Low",
        "Inspect extracted Unicode and parser warnings",
        "Inspect the original layout.",
    ),
    "duplicates": (
        comparison.duplicates,
        "Informational",
        "Compare hashes, vocabulary and available MiniLM vectors",
        "Check for intentional reuse.",
    ),
    "conflict": (
        comparison.conflict,
        "Medium",
        "Compare scoped policy sentence templates",
        "Check dates and applicability of both versions.",
    ),
    "policy": (
        content.policy,
        "High",
        "Check category and provenance requirements",
        "Consult the policy owner.",
    ),
    "nlp": (
        None,
        "Medium",
        "Optional entity recognition unavailable",
        "Review unsupported entities manually.",
    ),
}
BASE = list(REGISTRY)[:-1]
QUICK = [k for k in BASE if k not in ("hidden", "conflict")]


class Input(BaseModel, extra="forbid", str_strip_whitespace=True):
    pass


class Edit(Input):
    enabled: bool
    severity: Literal["Informational", "Low", "Medium", "High", "Critical"]
    weight: int = Field(0, ge=0, le=10)


class Options(Input):
    automatic: bool = True
    mode: Literal["Monitor", "Enforce"] = "Monitor"
    profile: Literal["Full", "Quick"] = "Full"
    required: list[str] = Field(
        default_factory=lambda: BASE.copy(), min_length=1, max_length=10
    )
    threshold: Literal["Low", "Medium", "High", "Critical"] = "High"
    verified: bool = False
    restricted: list[Category] = Field(default_factory=list, max_length=7)
    labels: list[str] = Field(default_factory=list, max_length=10)
    concurrency: int = Field(1, ge=1, le=4)
    timeout: int = Field(90, ge=5, le=600)
    retries: int = Field(2, ge=0, le=4)
    characters: int = Field(500000, ge=1000, le=2000000)
    similarity: float = Field(0.9, ge=0.5, le=1)
    notifications: bool = True
    bands: list[int] = Field(
        default_factory=lambda: [1, 25, 50, 75], min_length=4, max_length=4
    )

    @model_validator(mode="after")
    def valid(self):
        if (
            set(self.required) - REGISTRY.keys()
            or any(not 1 <= len(x) <= 40 for x in self.labels)
            or sorted(set(self.bands)) != self.bands
            or self.bands[0] != 1
            or self.bands[-1] > 100
        ):
            raise ValueError("Invalid coverage, labels or bands")
        return self


def settings(s):
    r = s.query(Settings).order_by(Settings.created.desc()).first()
    return r.data if r else Options().model_dump()


def rules(s):
    rows = {
        r.code: r
        for r in s.query(Rule)
        .distinct(Rule.code)
        .order_by(Rule.code, Rule.revision.desc())
    }
    return {
        k: dict(
            **(
                rows[k].data
                if k in rows
                else Edit(enabled=bool(fn), severity=severity).model_dump()
            ),
            version=rows[k].revision if k in rows else 1,
            detector_version=1,
            supports=["txt", "pdf", "docx", "memory"] if fn else [],
            available=bool(fn),
            description=desc,
            recommendation=action,
            default=severity,
            modified=rows[k].created.isoformat() if k in rows else None,
        )
        for k, (fn, severity, desc, action) in REGISTRY.items()
    }


def digest(data):
    return sha(json.dumps(data, sort_keys=True, default=str))


def revision(opts, rs):
    return digest(
        [
            "scanner-1",
            rs,
            {
                k: opts[k]
                for k in (
                    "required",
                    "verified",
                    "restricted",
                    "labels",
                    "similarity",
                    "bands",
                    "characters",
                )
            },
        ]
    )[:16]
