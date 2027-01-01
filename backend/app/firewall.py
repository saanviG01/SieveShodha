from datetime import timedelta
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, Field
from sqlalchemy import func

from . import firewall_db as db
from .auth import DB, Admin, Me
from .chat_db import Chat
from .common import ID, fields, get, notify, own, page
from .db import Document, Notice, Preference, Source, User, Version, log, now
from .services import firewall as fw
from .services.versions import latest

router = APIRouter(prefix="/firewall", tags=["Memory Firewall"])
Reason = Annotated[str, Field(min_length=5, max_length=500)]
Code = Annotated[str, Field(pattern="^[a-z][a-z0-9_-]{1,47}$")]


class Change(fw.Input):
    reason: Reason


class Confirm(Change):
    revision: int
    confirm: Literal[True]


def lock(s, b):
    cfg = fw.settings(s, True)
    if cfg.revision != b.revision:
        raise HTTPException(409, "Configuration changed. Refresh and review again.")
    return cfg


def save(s, u, event, row, cfg=None, recipient=None):
    if cfg:
        cfg.revision += 1
    s.flush()
    log(s, u, event, "Firewall", row.id)
    if (cfg or fw.settings(s)).notifications:
        targets = (
            [recipient]
            if recipient
            else [key for (key,) in s.query(User.id).filter_by(active=True, admin=True)]
        )
        disabled = {
            x.owner
            for x in s.query(Preference).filter(Preference.owner.in_(targets))
            if not x.data.get("notifications", True)
        }
        s.add_all(
            [
                Notice(owner=k, message="Memory Firewall - " + event)
                for k in targets
                if k not in disabled
            ]
        )
    s.commit()
    return fields(row)


def require(condition, message="Operation unavailable for this scope."):
    if not condition:
        raise HTTPException(409, message)


def records(s, model):
    return [fields(x) for x in s.query(model).order_by(model.created.desc())]


def authorized_docs(s, u):
    return own(
        s.query(Document, Version).join(Version, Version.document == Document.id),
        Document,
        u,
    ).filter(latest())


def resources(s, u):
    rows = authorized_docs(s, u).order_by(Document.title).all()
    labels = fw.labels(s, [d.id for d, v in rows])
    return [
        {
            "id": d.id,
            "title": d.title,
            "source": d.source,
            "version": v.id,
            "number": v.number,
            "level": fw.effective(labels, v),
            "review": v.review,
            "scan": v.scan,
            "history": [fields(l) for n, l in labels[d.id]] if u.admin else [],
        }
        for d, v in rows
    ]


def conflicts(r, others):
    out = []
    for x in others:
        a = fw.Rule(**x.definition)
        common = set(r.operations) & set(a.operations)
        if (
            not common
            or (a.expires and r.starts and a.expires <= r.starts)
            or (r.expires and a.starts and r.expires <= a.starts)
        ):
            continue
        if any(
            getattr(a, k) and getattr(r, k) and getattr(a, k) != getattr(r, k)
            for k in (
                "role",
                "subject",
                "version",
                "document",
                "source",
                "category",
                "kind",
            )
        ):
            continue
        if r.levels and a.levels and not set(a.levels) & set(r.levels):
            continue
        if (
            r.purposes
            and a.purposes
            and not r.except_purposes
            and not a.except_purposes
            and not set(r.purposes) & set(a.purposes)
        ):
            continue
        if a.effect != r.effect:
            excluded = {"name", "description", "priority", "effect", "grantable"}
            same = r.model_dump(exclude=excluded) == a.model_dump(exclude=excluded)
            out.append(
                {
                    "name": a.name,
                    "overlap": "Identical conditions" if same else "Possible",
                    "operations": sorted(common),
                    "prevails": "DENY"
                    if "DENY" in (a.effect, r.effect)
                    else "REVIEW_REQUIRED",
                }
            )
    return out


def readiness(s, deep=False):
    t = now()
    cfg = fw.settings(s)
    docs = (
        s.query(Document, Version)
        .join(Version, Version.document == Document.id)
        .filter(latest())
        .all()
    )
    labels = fw.labels(s, [d.id for d, v in docs])
    rules = fw.active(s)
    valid = []
    for x in rules:
        try:
            fw.Rule(**x.definition)
            valid.append(x)
        except (ValueError, TypeError):
            pass
    enabled = {p.id for p in s.query(db.Purpose).filter_by(enabled=True)}
    assignments = [a for a in fw.live(s, t) if a.purpose in enabled]
    users = [
        u
        for u in s.query(User).filter_by(active=True)
        if not any(a.role == fw.role(u) or a.subject == u.id for a in assignments)
    ]
    impact = {}
    if deep:
        from .services.security.eligibility import decision

        scans = [decision(s, d, v) for d, v in docs]
        D = db.Decision
        attempts = s.query(D).filter(
            D.operation.in_(fw.SEARCH), D.revision == cfg.revision, D.mode == "Monitor"
        )
        impact = {
            "scanner_holds": sum(not item["allowed"] for item in scans),
            "scanner_needs_attention": sum(bool(item["reasons"]) for item in scans),
            "observed_retrieval_checks": attempts.count(),
            "would_withhold": attempts.filter(
                D.evaluated != "ALLOW", D.enforced == "ALLOW"
            ).count(),
            "active_chats": s.query(Chat).filter(Chat.expires > t).count(),
        }
    return dict(
        **impact,
        database="Connected",
        engine="6.1",
        mode=cfg.mode,
        revision=cfg.revision,
        active_policies=len(rules),
        enabled_purposes=len(enabled),
        active_grants=s.query(db.Grant)
        .filter(db.Grant.revoked.is_(None), db.Grant.expires > t)
        .count(),
        pending_requests=s.query(db.Access)
        .filter(db.Access.status == "Pending", db.Access.expires > t)
        .count(),
        emergencies=s.query(db.Emergency)
        .filter(db.Emergency.released.is_(None), db.Emergency.expires > t)
        .count(),
        unclassified=sum(fw.effective(labels, v) == "Unclassified" for d, v in docs),
        restricted=sum(fw.effective(labels, v) == "Restricted" for d, v in docs),
        users_without_purpose=len(users),
        unbound_chats=s.query(Chat)
        .filter(Chat.purpose.is_(None), Chat.expires > t)
        .count(),
        invalid_policies=s.query(db.Policy).filter_by(status="Active").count()
        - len(valid),
        possible_conflicts=sum(
            len(conflicts(fw.Rule(**x.definition), valid[i + 1 :]))
            for i, x in enumerate(valid)
        ),
        missing_allow=not any(x.definition["effect"] == "ALLOW" for x in valid),
    )


@router.get("/health")
@router.get("/readiness")
def health(s: DB, u: Admin) -> dict:
    return readiness(s, True)


@router.get("/overview")
def overview(s: DB, u: Me) -> dict:
    cfg = fw.settings(s)
    t = now()
    D = db.Decision
    q = s.query(D)
    if not u.admin:
        q = q.filter_by(subject=u.id)

    def counts(col):
        return {
            key or "Unset": n
            for key, n in q.with_entities(col, func.count()).group_by(col)
        }

    return {
        "mode": cfg.mode,
        "revision": cfg.revision,
        "operations": fw.OPS,
        "levels": get_args(fw.Level),
        "evaluated": counts(D.evaluated),
        "enforced": counts(D.enforced),
        "operations_count": counts(D.operation),
        "timeline": counts(func.to_char(D.created, "YYYY-MM-DD")),
        "classifications": counts(D.level) if u.admin else {},
        "purposes": counts(D.purpose),
        "reasons": counts(D.reasons[0].astext) if u.admin else counts(D.evaluated),
        "admin": u.admin,
        "health": readiness(s) if u.admin else {},
        "requests": cfg.requests,
        "hours": cfg.hours,
        "available": [fields(p) for p in fw.available(s, u, t)],
    }


@router.get("/settings")
def config(s: DB, u: Admin) -> dict:
    return dict(
        **fields(fw.settings(s)),
        users=[
            {"id": x.id, "name": x.name + " / " + x.id[:8], "role": fw.role(x)}
            for x in s.query(User).filter_by(active=True)
        ],
        sources=[{"id": x.id, "name": x.name} for x in s.query(Source)],
        emergencies=records(s, db.Emergency),
    )


class Settings(Confirm):
    mode: Literal["Monitor", "Enforce"]
    requests: bool
    hours: int = Field(ge=1, le=168)
    retention: int = Field(ge=1, le=365)
    notifications: bool


@router.patch("/settings")
def configure(body: Settings, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    if body.mode == "Enforce":
        require(not readiness(s)["invalid_policies"], "Resolve invalid policies first")
    for k in ("mode", "requests", "hours", "retention", "notifications"):
        setattr(cfg, k, getattr(body, k))
    return save(s, u, "Settings changed", cfg, cfg)


class Pause(Confirm):
    scope: Literal["Generation", "Retrieval", "Responses", "Source", "Classification"]
    target: str = Field("", max_length=60)
    hours: int = Field(ge=1, le=168)


@router.post("/emergency")
def activate(body: Pause, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    if body.scope == "Source":
        require(any(body.target == i for (i,) in s.query(Source.id)))
    elif body.scope == "Classification":
        require(body.target in get_args(fw.Level))
    else:
        require(not body.target)
    row = db.Emergency(
        actor=u.id,
        expires=now() + timedelta(hours=body.hours),
        scope=body.scope,
        target=body.target,
        reason=body.reason,
    )
    s.add(row)
    return save(s, u, "Emergency activated", row, cfg)


@router.post("/emergency/{key}/release")
def release(key: ID, body: Confirm, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    row = get(s, db.Emergency, key)
    require(not row.released)
    row.released = now()
    row.releaser = u.id
    return save(s, u, "Emergency released", row, cfg)


@router.get("/purposes/available")
def choices(s: DB, u: Me) -> list[dict]:
    return [fields(x) for x in fw.available(s, u, now())]


@router.get("/purposes")
def purposes(s: DB, u: Admin) -> dict:
    return {"items": records(s, db.Purpose), "assignments": records(s, db.Assignment)}


class Purpose(Confirm):
    name: str = Field(min_length=2, max_length=100)
    code: Code
    description: str = Field("", max_length=500)
    enabled: bool = True
    approval: bool = False
    justification: bool = False
    hours: int = Field(12, ge=1, le=720)


@router.post("/purposes")
def purpose(body: Purpose, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    p = s.query(db.Purpose).filter_by(code=body.code).first() or db.Purpose(
        code=body.code
    )
    for k in ("name", "description", "enabled", "approval", "justification", "hours"):
        setattr(p, k, getattr(body, k))
    s.add(p)
    return save(s, u, "Purpose saved", p, cfg)


class Assign(Confirm):
    role: fw.Role | None = None
    subject: ID | None = None
    starts: AwareDatetime | None = None
    expires: AwareDatetime | None = None


@router.post("/purposes/{key}/assign")
def assign(key: ID, body: Assign, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    require(get(s, db.Purpose, key).enabled and bool(body.role) != bool(body.subject))
    if body.subject:
        require(get(s, User, body.subject).active)
    require(not body.expires or body.expires > max(now(), body.starts or now()))
    row = db.Assignment(
        actor=u.id,
        subject=body.subject,
        role=body.role or "",
        purpose=key,
        reason=body.reason,
        starts=body.starts,
        expires=body.expires,
    )
    s.add(row)
    return save(s, u, "Purpose assigned", row, cfg, row.subject)


@router.post("/assignments/{key}/revoke")
def revoke_assignment(key: ID, body: Confirm, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    row = get(s, db.Assignment, key)
    require(not row.revoked)
    row.revoked = now()
    return save(s, u, "Purpose revoked", row, cfg, row.subject)


@router.get("/classifications")
def classifications(s: DB, u: Me) -> list[dict]:
    return resources(s, u)


def remember(s, vid):
    from sqlalchemy.dialects.postgresql import insert

    s.execute(insert(db.resources).values(id=vid, live=vid).on_conflict_do_nothing())


class Classify(Confirm):
    versions: list[ID] = Field(min_length=1, max_length=100)
    level: fw.Level


@router.post("/classifications")
def classify(body: Classify, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    rows = authorized_docs(s, u).filter(Version.id.in_(body.versions)).all()
    require(len(rows) == len(body.versions))
    for d, v in rows:
        remember(s, v.id)
        row = db.Label(version=v.id, actor=u.id, level=body.level, reason=body.reason)
        s.add(row)
        if cfg.notifications:
            notify(s, d.owner, "Document classification changed")
    return save(s, u, "Classification changed", row, cfg)


class Draft(Confirm):
    code: Code
    definition: fw.Rule


def validate(s, r):
    if r.grantable and (r.kind or set(fw.BUILD).intersection(r.operations)):
        raise HTTPException(
            422, "Grantable reviews require version-wide, interactive operations"
        )
    if r.subject:
        user = get(s, User, r.subject)
        require(
            user.active and (not r.role or fw.role(user) == r.role),
            "Incompatible subject and role",
        )
    if r.document:
        d = get(s, Document, r.document)
        require(not r.source or d.source == r.source, "Document and source disagree")
    if r.source:
        get(s, Source, r.source)
    if r.version:
        v = get(s, Version, r.version)
        require(not r.document or v.document == r.document)
    for pid in r.purposes:
        require(get(s, db.Purpose, pid).enabled, "Purpose is disabled")
    require(not r.expires or r.expires > now(), "Policy has expired")


@router.get("/policies")
def policies(s: DB, u: Admin) -> list[dict]:
    revisions = records(s, db.Revision)
    return [
        dict(**p, versions=[r for r in revisions if r["policy"] == p["id"]])
        for p in records(s, db.Policy)
    ]


@router.post("/validate-policy")
def preview(body: fw.Rule, s: DB, u: Admin) -> dict:
    validate(s, body)
    rows = authorized_docs(s, u).all()
    index = fw.labels(s, [d.id for d, v in rows])
    return {
        "conflicts": conflicts(body, fw.active(s)),
        "potential_versions": sum(
            (not body.document or d.id == body.document)
            and (not body.version or v.id == body.version)
            and (not body.source or body.source == d.source)
            and (not body.levels or fw.effective(index, v) in body.levels)
            and (not body.category or body.category == d.category)
            for d, v in rows
        ),
    }


@router.post("/policies")
def draft(body: Draft, s: DB, u: Admin) -> dict:
    cfg = lock(s, body)
    validate(s, body.definition)
    policy = s.query(db.Policy).filter_by(code=body.code).first()
    if not policy:
        policy = db.Policy(code=body.code, actor=u.id)
        s.add(policy)
        s.flush()
    require(policy.status != "Archived")
    row = db.Revision(
        policy=policy.id,
        number=s.query(db.Revision).filter_by(policy=policy.id).count() + 1,
        definition=body.definition.model_dump(mode="json"),
        actor=u.id,
        reason=body.reason,
    )
    s.add(row)
    return save(s, u, "Draft saved", row, cfg)


@router.post("/policies/{key}/{action}")
def publish(
    key: ID,
    action: Literal["publish", "disable", "archive"],
    body: Confirm,
    s: DB,
    u: Admin,
) -> dict:
    cfg = lock(s, body)
    r = get(s, db.Revision, key)
    p = get(s, db.Policy, r.policy)
    require(p.status != "Archived")
    if action == "publish":
        validate(s, fw.Rule(**r.definition))
        require(
            r.number == s.query(db.Revision).filter_by(policy=p.id).count(),
            "Save older configurations as new drafts",
        )
        p.active = r.number
    p.status = {"publish": "Active", "disable": "Disabled", "archive": "Archived"}[
        action
    ]
    return save(s, u, "Policy " + p.status, p, cfg)


class Probe(fw.Input):
    version: ID
    purpose: ID | None = None
    operation: fw.Op
    justification: str = Field("", max_length=500)
    kind: Literal["", "Knowledge Segment", "Document Memory", "Reference Memory"] = ""


class Simulation(Probe):
    subject: ID
    proposal: ID | None = None
    time: AwareDatetime | None = None
    level: fw.Level | None = None


def assess(s, u, b, proposal=None, time=None, level=None):
    v = get(s, Version, b.version)
    d = get(s, Document, v.document, u)
    s.info.update(purpose=b.purpose, justification=b.justification)
    batch = fw.Batch(s, u, [d.id], b.operation in fw.BUILD, proposal, time)
    return batch.evaluate(d, v, b.operation, b.kind, False, level)


@router.post("/simulate")
def simulate(body: Simulation, s: DB, u: Admin) -> dict:
    subject = get(s, User, body.subject)
    r = get(s, db.Revision, body.proposal) if body.proposal else None
    result = {
        "current": assess(s, subject, body),
        "proposed": assess(s, subject, body, r, body.time, body.level),
    }
    for outcome in result.values():
        outcome["matches"] = [
            {
                "name": s.get(db.Revision, key).definition["name"],
                "version": s.get(db.Revision, key).number,
                "effect": effect,
            }
            for key, effect in outcome.pop("matched")
        ]
    if r:
        result["conflicts"] = conflicts(
            fw.Rule(**r.definition), [x for x in fw.active(s) if x.policy != r.policy]
        )
    log(s, u, "Simulation", "Firewall", body.version)
    s.commit()
    return result


@router.get("/decisions")
def decisions(
    s: DB,
    u: Me,
    p: int = Query(1, ge=1),
    q: str = Query("", max_length=80),
    operation: fw.Op | None = None,
    level: fw.Level | None = None,
    subject: ID = None,
    purpose: ID = None,
    rule: ID = None,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    mode: Literal["Monitor", "Enforce"] | None = None,
    evaluated: str = "",
    enforced: str = "",
    oldest: bool = False,
) -> dict:
    from sqlalchemy import String, cast, or_

    D = db.Decision
    rows = s.query(D)
    if not u.admin:
        rows = rows.filter_by(subject=u.id)
    if q:
        columns = [cast(D.id, String), D.operation, D.evaluated, D.enforced]
        if u.admin:
            columns.extend([cast(D.reasons, String), cast(D.version, String)])
        rows = rows.filter(or_(*(c.icontains(q, autoescape=True) for c in columns)))
    for key, val in {
        "operation": operation,
        "level": level if u.admin else None,
        "subject": subject if u.admin else None,
        "purpose": purpose,
        "mode": mode,
        "evaluated": evaluated,
        "enforced": enforced,
    }.items():
        if val:
            rows = rows.filter(getattr(D, key) == val)
    if start:
        rows = rows.filter(D.created >= start)
    if end:
        rows = rows.filter(D.created <= end)
    if rule and u.admin:
        rows = rows.filter(D.id.in_(s.query(db.Match.decision).filter_by(rule=rule)))

    def display(x):
        summary = {
            "id": x.id,
            "created": x.created,
            "operation": x.operation,
            "mode": x.mode,
            "evaluated": x.evaluated,
            "enforced": x.enforced,
            "purpose": x.purpose,
        }
        if not u.admin:
            return dict(
                **summary,
                explanation="Permitted"
                if x.evaluated == "ALLOW"
                else "Knowledge unavailable for this purpose under enforcement.",
            )
        return dict(
            **fields(x),
            matches=[
                {
                    "id": r.id,
                    "number": r.number,
                    "name": r.definition["name"],
                    "effect": m.effect,
                }
                for m, r in s.query(db.Match, db.Revision)
                .join(db.Revision, db.Revision.id == db.Match.rule)
                .filter(db.Match.decision == x.id)
            ],
        )

    return page(
        rows.order_by(D.created if oldest else D.created.desc(), D.id), p, display
    )


@router.get("/access-requests")
def requests(s: DB, u: Me) -> list[dict]:
    rows = (
        s.query(db.Access)
        .join(Version, db.Access.version == Version.id)
        .join(Document, Document.id == Version.document)
    )
    if not u.admin:
        rows = rows.filter(db.Access.subject == u.id, Document.owner == u.id)
    result = []
    for x, grant in (
        rows.outerjoin(db.Grant, db.Grant.request == db.Access.id)
        .add_columns(db.Grant)
        .order_by(db.Access.created.desc())
    ):
        status = "Expired" if x.status == "Pending" and x.expires <= now() else x.status
        result.append(
            {**fields(x), "status": status, "grant": fields(grant) if grant else None}
        )
    return result


class Application(Probe):
    hours: int = Field(ge=1, le=168)
    justification: Reason


@router.post("/access-requests")
def apply(body: Application, s: DB, u: Me) -> dict:
    cfg = fw.settings(s, True)
    require(
        cfg.requests
        and body.hours <= cfg.hours
        and body.operation not in fw.BUILD
        and body.purpose
    )
    require(not body.kind, "Requests must cover one document version")
    keys = assess(s, u, body)["requestable"]
    require(keys, "No eligible review for this scope.")
    remember(s, body.version)
    for key in keys:
        a = db.Access(
            subject=u.id,
            version=body.version,
            purpose=body.purpose,
            rule=key,
            operation=body.operation,
            hours=body.hours,
            reason=body.justification,
            expires=now() + timedelta(days=7),
        )
        require(
            not s.query(db.Access)
            .filter_by(
                subject=u.id,
                version=a.version,
                purpose=a.purpose,
                rule=key,
                operation=a.operation,
                status="Pending",
            )
            .filter(db.Access.expires > now())
            .first(),
            "Already pending",
        )
        s.add(a)
    return save(s, u, "Access requested", a)


class Review(Change):
    hours: int | None = Field(None, ge=1, le=168)


@router.post("/access-requests/{key}/{action}")
def review(
    key: ID, action: Literal["approve", "reject", "cancel"], body: Review, s: DB, u: Me
) -> dict:
    cfg = fw.settings(s, True)
    a = get(s, db.Access, key)
    if not (a.subject == u.id if action == "cancel" else u.admin and a.subject != u.id):
        raise HTTPException(403, "Independent administrator required")
    require(a.status == "Pending" and a.expires > now())
    if action == "approve":
        hours = body.hours or a.hours
        require(cfg.requests and hours <= min(cfg.hours, a.hours))
        b = Probe(
            version=a.version,
            purpose=a.purpose,
            operation=a.operation,
            justification=a.reason,
        )
        require(a.rule in assess(s, get(s, User, a.subject), b)["requestable"])
        s.add(
            db.Grant(
                request=a.id,
                actor=u.id,
                expires=now() + timedelta(hours=hours),
                reason=body.reason,
            )
        )
    a.status = {"cancel": "Cancelled", "approve": "Approved", "reject": "Rejected"}[
        action
    ]
    if action != "cancel":
        a.reviewer = u.id
    a.comment = body.reason
    return save(s, u, "Access " + a.status, a, cfg, a.subject)


@router.post("/grants/{key}/revoke")
def revoke(key: ID, body: Change, s: DB, u: Admin) -> dict:
    cfg = fw.settings(s, True)
    g = get(s, db.Grant, key)
    require(not g.revoked)
    g.revoker = u.id
    g.revoked = now()
    g.revocation_reason = body.reason
    return save(s, u, "Grant revoked", g, cfg, get(s, db.Access, g.request).subject)


@router.get("/resources/{version}")
def resource(version: ID, s: DB, u: Me) -> dict:
    v = get(s, Version, version)
    d = get(s, Document, v.document, u)
    batch = fw.Batch(s, u, [d.id])
    outcome = batch.evaluate(d, v, "MEMORY_RETRIEVE", record=False)
    scan = batch.cache[v.id][1]
    data = {
        "level": outcome["level"],
        "mode": batch.cfg.mode,
        "review": v.review,
        "scan": scan["status"],
        "scanner_eligible": scan["allowed"],
        "purpose": batch.p.name if batch.p else None,
        "requestable": bool(outcome["requestable"] and batch.cfg.requests),
        "history": [
            {"level": l.level, "at": l.created, "number": n}
            for n, l in batch.labels[d.id]
            if n <= v.number
        ],
    }
    if u.admin:
        data.update(
            reasons=outcome["reasons"],
            policies=[
                s.get(db.Revision, k).definition["name"] for k, _ in outcome["matched"]
            ],
        )
    data.update(evaluated=outcome["evaluated"], enforced=outcome["enforced"])
    return data


@router.get("/grants")
def grants(s: DB, u: Me) -> list[dict]:
    return [x for x in requests(s, u) if x["grant"]]


@router.get("/policies/{key}/versions")
def versions(key: ID, s: DB, u: Admin) -> list[dict]:
    p = get(s, db.Policy, key)
    return [
        fields(x)
        for x in s.query(db.Revision)
        .filter_by(policy=p.id)
        .order_by(db.Revision.number.desc())
    ]


@router.get("/emergency")
def emergencies(s: DB, u: Admin) -> list[dict]:
    return records(s, db.Emergency)


@router.get("/context")
def access_context(s: DB, u: Me) -> dict:
    """Change detector only. Never use a browser snapshot as authorization."""
    t = now()
    cfg = fw.settings(s)
    grants = (
        s.query(db.Grant)
        .join(db.Access, db.Access.id == db.Grant.request)
        .filter(
            db.Access.subject == u.id, db.Grant.revoked.is_(None), db.Grant.expires > t
        )
    )
    return {
        "revision": cfg.revision,
        "mode": cfg.mode,
        "admin": u.admin,
        "purposes": sorted(x.id for x in fw.available(s, u, t)),
        "grants": grants.count(),
        "active_restrictions": s.query(db.Emergency)
        .filter(db.Emergency.released.is_(None), db.Emergency.expires > t)
        .count(),
    }
