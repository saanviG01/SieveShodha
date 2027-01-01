"""Deterministic version-scoped authorization. One snapshot per batch."""

from collections import defaultdict
from time import perf_counter_ns
from typing import Literal, TypedDict, get_args
from uuid import uuid4

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, or_

from app import firewall_db as db
from app.common import ID
from app.db import Document, Login, Source, User, Version, now
from app.memory_db import Memory

from .security.eligibility import decision
from .security.registry import LEVELS

Op = Literal[
    "MEMORY_CREATE",
    "MEMORY_REGENERATE",
    "EMBEDDING_CREATE",
    "EMBEDDING_PUBLISH",
    "MEMORY_VIEW",
    "MEMORY_SEARCH",
    "MEMORY_RETRIEVE",
    "MEMORY_GRAPH_VIEW",
    "CONTEXT_INCLUDE",
    "AI_GENERATE",
    "RESPONSE_PUBLISH",
    "CITATION_VIEW",
    "EVIDENCE_VIEW",
    "CHAT_HISTORY_VIEW",
    "CONVERSATION_EXPORT",
    "RETRIEVAL_EXPORT",
]
OPS = get_args(Op)
BUILD = OPS[:4]
SEARCH = ("MEMORY_SEARCH", "MEMORY_RETRIEVE")
AI = ("CONTEXT_INCLUDE", "AI_GENERATE")
READ = ("CHAT_HISTORY_VIEW", "EVIDENCE_VIEW", "CITATION_VIEW")
Level = Literal["Unclassified", "Public", "Internal", "Confidential", "Restricted"]
Role = Literal["Admin", "User"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Rule(Input):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field("", max_length=500)
    priority: int = Field(50, ge=0, le=1000)
    operations: list[Op] = Field(min_length=1, max_length=len(OPS))
    effect: Literal["ALLOW", "DENY", "REVIEW_REQUIRED"]
    starts: AwareDatetime | None = None
    expires: AwareDatetime | None = None
    role: Role | None = None
    subject: ID | None = None
    owner_only: bool = False
    document: ID | None = None
    version: ID | None = None
    source: ID | None = None
    category: str = Field("", max_length=80)
    kind: str = Field("", max_length=80)
    levels: list[Level] = Field(default_factory=list, max_length=5)
    purposes: list[ID] = Field(default_factory=list, max_length=50)
    except_purposes: bool = False
    verified: bool = False
    scan: bool = False
    classified: bool = False
    justification: bool = False
    severity: Literal["", "Informational", "Low", "Medium", "High", "Critical"] = ""
    grantable: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.starts and self.expires and self.starts >= self.expires:
            raise ValueError("Invalid time range")
        if self.grantable and self.effect != "REVIEW_REQUIRED":
            raise ValueError("Only review can be grantable")
        if self.except_purposes and not self.purposes:
            raise ValueError("Choose purposes to exclude")
        if self.kind and set(BUILD).intersection(self.operations):
            raise ValueError("Admission operates on whole versions")
        return self

    def applies(self, t, u, d, v, level, kind, pid, op):
        return (
            op in self.operations
            and (not self.starts or self.starts <= t)
            and (not self.expires or t < self.expires)
            and (not self.subject or self.subject == u.id)
            and (not self.role or self.role == role(u))
            and (not self.owner_only or d.owner == u.id)
            and (not self.document or self.document == d.id)
            and (not self.version or self.version == v.id)
            and (not self.category or self.category == d.category)
            and (not self.source or self.source == d.source)
            and (not self.kind or self.kind == kind)
            and (not self.levels or level in self.levels)
            and (not self.purposes or ((pid in self.purposes) != self.except_purposes))
        )


def role(u):
    return "Admin" if u.admin else "User"


def settings(s, write=False):
    return (
        s.query(db.Settings).populate_existing().with_for_update(read=not write).one()
    )


def live(s, t):
    A = db.Assignment
    return s.query(A).filter(
        A.revoked.is_(None),
        or_(A.starts.is_(None), A.starts <= t),
        or_(A.expires.is_(None), A.expires > t),
    )


def available(s, u, t):
    A = db.Assignment
    assigned = (
        live(s, t)
        .filter(or_(A.subject == u.id, A.role == role(u)))
        .with_entities(A.purpose)
    )
    return (
        s.query(db.Purpose)
        .populate_existing()
        .filter(db.Purpose.enabled, db.Purpose.id.in_(assigned))
    )


def labels(s, docs):
    # The newest labelled version supplies a provisional floor for its successors.
    rows = (
        s.query(Version.document, Version.number, db.Label)
        .join(db.Label, db.Label.version == Version.id)
        .filter(Version.document.in_(docs))
        .order_by(Version.number.desc(), db.Label.created.desc())
    )
    out = defaultdict(list)
    for key, num, label in rows:
        out[key].append((num, label))
    return out


def effective(index, v):
    return next(
        (x.level for n, x in index[v.document] if n <= v.number), "Unclassified"
    )


def active(s):
    P, R = db.Policy, db.Revision
    return (
        s.query(R)
        .join(P, and_(P.id == R.policy, P.active == R.number))
        .filter(P.status == "Active")
        .all()
    )


def bind(s, u, pid, reason="", until=None, required=False):
    s.info.update(purpose=pid, justification=reason, until=until)
    p = available(s, u, now()).filter_by(id=pid).first() if pid else None
    if (
        pid
        and (
            not p
            or (until and until <= now())
            or (p.justification and len(reason.strip()) < 5)
        )
    ) or (required and not pid and settings(s).mode == "Enforce"):
        raise HTTPException(
            403,
            "Choose an authorized purpose and provide any required justification in a new chat.",
        )
    return p


def outcome(hard, denied, review, missing, mode):
    preview = (
        "DENY"
        if hard or denied
        else "INDETERMINATE"
        if missing
        else "REVIEW_REQUIRED"
        if review
        else "ALLOW"
    )
    return preview, preview if mode == "Enforce" or hard else "ALLOW"


Verdict = Literal["DENY", "REVIEW_REQUIRED", "INDETERMINATE", "ALLOW"]


class Evaluation(TypedDict):
    evaluated: Verdict
    enforced: Verdict
    reasons: list[str]
    level: Level
    operation: Op
    revision: int
    mode: str
    matched: list[tuple[str, str]]
    requestable: list[str]


class Batch:
    def __init__(self, s, u, docs, maintenance=False, proposal=None, time=None):
        self.s = s
        self.cfg = settings(s)
        self.t = t = time or now()
        self.hypothetical = time is not None
        self.u = u
        if not maintenance and (sid := s.info.get("sid")):
            session = (
                s.query(Login).filter(Login.id == sid, Login.expires > now()).first()
            )
            if (
                not session
                or not s.query(User).filter_by(id=session.owner, active=True).first()
            ):
                raise HTTPException(401, "Sign in to continue.")
            if not time and session.owner == u.id:
                s.refresh(u)
        self.labels = labels(s, docs)
        self.rules = []
        rows = active(s)
        self.invalid = (
            len(rows) != s.query(db.Policy).filter_by(status="Active").count()
        )
        if proposal:
            rows = [r for r in rows if r.policy != proposal.policy] + [proposal]
        for r in rows:
            try:
                self.rules.append((r.id, Rule(**r.definition)))
            except (ValueError, TypeError):
                self.invalid = True
        self.rules.sort(key=lambda x: (-x[1].priority, x[0]))
        self.emergencies = (
            s.query(db.Emergency)
            .filter(db.Emergency.released.is_(None), db.Emergency.expires > t)
            .all()
        )
        self.pid = pid = s.info.get("purpose")
        self.reason = s.info.get("justification", "")
        if maintenance:
            self.p = (
                s.query(db.Purpose).filter_by(code="maintenance", enabled=True).first()
            )
            self.pid = pid = self.p.id if self.p else None
            self.reason = "Worker maintenance"
        else:
            self.p = available(s, u, t).filter_by(id=pid).first() if pid else None
        self.deadline = None if maintenance else s.info.get("until")
        if self.p and not maintenance:
            assignments = (
                live(s, t)
                .filter_by(purpose=pid)
                .filter(
                    or_(db.Assignment.subject == u.id, db.Assignment.role == role(u))
                )
                .all()
            )
            expiries = [a.expires for a in assignments]
            if expiries and all(expiries):
                end = max(expiries)
                self.deadline = min(self.deadline, end) if self.deadline else end
        A, G = db.Access, db.Grant
        self.grants = {}
        if pid:
            for version, operation, rule, expires in (
                s.query(A.version, A.operation, A.rule, G.expires)
                .join(G, G.request == A.id)
                .filter(
                    A.subject == u.id,
                    A.purpose == pid,
                    A.status == "Approved",
                    G.revoked.is_(None),
                    G.created <= t,
                    G.expires > t,
                )
            ):
                key = (version, operation, rule)
                self.grants[key] = max(expires, self.grants.get(key, expires))
        self.correlation = s.info.setdefault("correlation", str(uuid4()))
        self.cache = {}

    def evaluate(
        self, d, v, op: Op, kind="", record=True, level=None, check=None
    ) -> Evaluation:
        start = perf_counter_ns()
        s, u, t = self.s, self.u, self.t
        level = level or effective(self.labels, v)
        hard = []
        denied = []
        review = []
        missing = []
        if not u.active or not (u.admin or d.owner == u.id) or v.document != d.id:
            hard.append("ACCESS")
        for e in self.emergencies:
            if (
                e.scope == "Generation"
                and op in BUILD
                or e.scope == "Retrieval"
                and op in SEARCH + AI
                or e.scope == "Responses"
                and op in AI + ("RESPONSE_PUBLISH",)
                or e.scope == "Source"
                and e.target == d.source
                or e.scope == "Classification"
                and e.target == level
            ):
                hard.append("EMERGENCY")
        if v.id not in self.cache:
            from .memory import eligibility

            scan = decision(s, d, v)
            self.cache[v.id] = (
                check or eligibility(s, d, v, scan=scan),
                scan,
                s.get(Source, d.source) if d.source else None,
            )
        base, scan, src = self.cache[v.id]
        # Legacy browsing permits inspection of superseded/blocked records in Monitor.
        restrictions = [x["code"] for x in base["reasons"]]
        if (
            self.cfg.mode == "Monitor"
            and op in ("MEMORY_VIEW", "MEMORY_GRAPH_VIEW")
            and "SECURITY" not in restrictions
        ):
            denied.extend(restrictions)
        else:
            hard.extend(restrictions)
        if not scan["allowed"] and scan["mode"] == "Enforce" and "SECURITY" not in hard:
            hard.append("SECURITY")
        if self.invalid:
            missing.append("INVALID_CONFIGURATION")
        current_time = t if self.hypothetical else now()
        if not self.p:
            (hard if self.pid else denied).append("PURPOSE")
        elif (
            self.deadline
            and self.deadline <= current_time
            or self.p.justification
            and len(self.reason.strip()) < 5
        ):
            hard.append("PURPOSE_EXPIRED_OR_INCOMPLETE")
        if level == "Unclassified":
            missing.append("CLASSIFICATION")
        matches = []
        permit = False
        approved = False
        pending = []
        for key, r in self.rules:
            if not r.applies(current_time, u, d, v, level, kind, self.pid, op):
                continue
            matches.append((key, r.effect))
            if r.effect == "DENY":
                denied.append("POLICY_DENY")
            if r.verified and not (src and src.verifier and src.owner == d.owner):
                denied.append("VERIFIED_SOURCE")
            if (r.scan or r.severity) and (not scan["fresh"] or scan["reasons"]):
                denied.append("SCAN")
            if r.severity and any(
                scan.get("unresolved", {}).get(k)
                for k in LEVELS[LEVELS.index(r.severity) :]
            ):
                denied.append("SEVERITY")
            if r.justification and len(self.reason.strip()) < 5:
                denied.append("JUSTIFICATION")
            if r.classified and level == "Unclassified":
                denied.append("LABEL_REQUIRED")
            if r.effect == "REVIEW_REQUIRED":
                if (
                    r.grantable
                    and self.grants.get((v.id, op, key), current_time) > current_time
                ):
                    approved = True
                else:
                    review.append("REVIEW")
                    if r.grantable:
                        pending.append(key)
            elif (
                r.effect == "ALLOW"
                and (
                    level != "Confidential"
                    or self.pid in r.purposes
                    and not r.except_purposes
                )
                and (
                    level != "Restricted"
                    or (r.document or r.version)
                    and self.pid in r.purposes
                    and not r.except_purposes
                )
            ):
                permit = True
        if not permit:
            denied.append("NO_PERMISSION")
        if (
            self.p and self.p.approval or level == "Restricted" and op not in BUILD
        ) and not approved:
            review.append("GRANT_REQUIRED")
        evaluated, enforced = outcome(hard, denied, review, missing, self.cfg.mode)
        reasons = list(dict.fromkeys(hard + denied + missing + review)) or ["PERMITTED"]
        result = Evaluation(
            evaluated=evaluated,
            enforced=enforced,
            reasons=reasons,
            level=level,
            operation=op,
            revision=self.cfg.revision,
            mode=self.cfg.mode,
            matched=matches,
            requestable=pending
            if evaluated == "REVIEW_REQUIRED" and review.count("REVIEW") == len(pending)
            else [],
        )
        if record:
            key = str(uuid4())
            trace = {
                "engine": "6.1",
                "kind": kind,
                "authentication": "Active" if u.active else "Disabled",
                "relationship": "Owner"
                if u.id == d.owner
                else "Administrator"
                if u.admin
                else "None",
                "purpose_valid": bool(
                    self.p and (not self.deadline or self.deadline > current_time)
                ),
                "justification_supplied": len(self.reason.strip()) >= 5,
                "integrity": v.integrity,
                "review": v.review,
                "processing": v.processing,
                "verified_source": bool(src and src.owner == d.owner and src.verifier),
                "scanner": scan["status"],
                "fresh": scan["fresh"],
                "pending": scan["pending"],
                "grant_satisfied": approved,
                "permission_matched": permit,
            }
            row = db.Decision(
                trace=trace,
                id=key,
                subject=u.id,
                purpose=self.p.id if self.p else None,
                version=v.id,
                scan=scan["scan"],
                correlation=self.correlation,
                duration_us=(perf_counter_ns() - start) // 1000,
                **{
                    k: result[k]
                    for k in (
                        "evaluated",
                        "enforced",
                        "reasons",
                        "level",
                        "operation",
                        "revision",
                        "mode",
                    )
                },
            )
            s.add(row)
            s.info.setdefault("firewall_records", []).append((row, matches))
            if matches:
                s.flush()
                s.add_all(
                    [db.Match(decision=key, rule=i, effect=e) for i, e in matches]
                )
            # Display metadata only. Every operation still goes through evaluation.
            if kind and enforced == "ALLOW":
                s.info.setdefault("firewall_display", {})[(v.id, kind)] = {
                    "classification": level,
                    "mode": self.cfg.mode,
                    "purpose": self.p.name if self.p else None,
                    "operation": op,
                    "scanner": scan["status"],
                    "evaluated": evaluated,
                    "enforced": enforced,
                    "checked": current_time,
                    "reference": key,
                    "revision": self.cfg.revision,
                }
            s.info["last_decision"] = key
            s.info["audit_pending"] = True
        return result


def restrict(s, u, q, ops, active_only=False):
    groups = (
        q.with_entities(Memory.version, Memory.kind, Memory.document).distinct().all()
    )
    if not groups:
        return q.filter(False)
    docs = {k for _, _, k in groups}
    batch = Batch(s, u, docs)
    pairs = {
        v.id: (d, v)
        for d, v in s.query(Document, Version)
        .join(Version, Version.document == Document.id)
        .filter(Version.id.in_([i for i, _, _ in groups]))
    }
    permitted = []
    for vid, kind, doc in groups:
        if vid not in pairs:
            continue
        d, v = pairs[vid]
        if d.id != doc:
            continue
        if all(
            batch.evaluate(d, v, op, kind)["enforced"] == "ALLOW"
            for op in dict.fromkeys(ops)
        ):
            if active_only:
                permitted.append((vid, kind, batch.cache[vid][0]["content"]))
            else:
                permitted.append((vid, kind))
    from sqlalchemy import tuple_

    columns = [Memory.version, Memory.kind] + ([Memory.content] if active_only else [])
    return q.filter(tuple_(*columns).in_(permitted))


def maintain(s):
    """Run under the existing periodic cleanup transaction. Never authorize from these markers."""
    from datetime import timedelta

    from app.common import notify
    from app.db import log

    cfg = settings(s)
    t = now()
    s.query(db.Decision).filter(
        db.Decision.created < t - timedelta(days=cfg.retention)
    ).delete()
    for a in (
        s.query(db.Access)
        .filter(db.Access.status == "Pending", db.Access.expires <= t)
        .with_for_update(skip_locked=True)
    ):
        a.status = "Expired"
        log(s, None, "Request expired", "Firewall", a.id)
    G = db.Grant
    for g in (
        s.query(G)
        .filter(
            G.revoked.is_(None),
            G.ended.is_(None),
            G.expires <= t + timedelta(minutes=30),
        )
        .with_for_update(skip_locked=True)
    ):
        a = s.get(db.Access, g.request)
        if g.expires <= t:
            g.ended = t
            log(s, None, "Grant expired", "Firewall", g.id)
        elif not g.warned:
            g.warned = t
            if cfg.notifications and s.get(User, a.subject).active:
                notify(
                    s,
                    a.subject,
                    "Memory Firewall - temporary access ends in under 30 minutes.",
                )
