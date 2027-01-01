import csv
import io
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import delete, func, or_, text

from . import responses as out
from .auth import DB, Admin, Input, Me, profile, save
from .common import ID, Kind, config, fields, get, name, own, page, prefs
from .db import Audit, Config, Document, Login, Notice, Preference, User, log, now
from .library import summary
from .storage import storage

router = APIRouter(tags=["Operations"])


class Personal(Input):
    theme: Literal["light", "dark"]
    view: Literal["list", "grid"]
    date: Literal["local", "iso", "long"]
    notifications: bool


class Settings(Input):
    mb: int = Field(ge=1, le=100)
    types: list[Kind] = Field(min_length=1, max_length=3)
    registration: bool


@router.get("/settings")
def settings(s: DB, u: Me) -> dict:
    return dict(personal=prefs(s, u.id), app=config(s))


def store(s, u, row, data, target):
    row.data = data.model_dump()
    s.add(row)
    log(s, u, "Settings changed", target)
    save(s)
    return row.data


@router.put("/settings")
def personal(body: Personal, s: DB, u: Me) -> Personal:
    return store(
        s,
        u,
        s.query(Preference).filter_by(owner=u.id).first() or Preference(owner=u.id),
        body,
        "Preferences",
    )


@router.put("/settings/application")
def application(body: Settings, s: DB, u: Admin) -> Settings:
    return store(s, u, s.query(Config).first() or Config(), body, "Application")


@router.get("/notifications")
def notices(u: Me, s: DB) -> list[out.Notification]:
    return [
        fields(r)
        for r in s.query(Notice)
        .filter_by(owner=u.id)
        .order_by(Notice.created.desc())
        .limit(30)
    ]


@router.post("/notifications/read")
def read(u: Me, s: DB):
    s.query(Notice).filter_by(owner=u.id).update({"read": True})
    save(s)
    return {"ok": True}


@router.post("/notifications/{key}/read")
def read_one(key: ID, u: Me, s: DB):
    row = s.query(Notice).filter_by(owner=u.id, id=key).first()
    if not row:
        raise HTTPException(404, "Notification unavailable.")
    row.read = True
    save(s)
    return {"ok": True}


@router.get("/users")
def users(
    s: DB, u: Admin, q: str = "", role: Literal["admin", "user"] | None = None
) -> out.Accounts:
    all_users = s.query(User)
    query = all_users.filter(
        or_(
            User.name.icontains(q, autoescape=True),
            User.email.icontains(q, autoescape=True),
        )
    )
    if role:
        query = query.filter_by(admin=role == "admin")
    counts = dict(
        s.query(Document.owner, func.count(Document.id)).group_by(Document.owner).all()
    )
    return dict(
        total=all_users.count(),
        active=all_users.filter_by(active=True).count(),
        items=[
            dict(**profile(r), count=counts.get(r.id, 0))
            for r in query.order_by(User.created.desc())
        ],
    )


class Account(Input):
    active: bool
    admin: bool


@router.patch("/users/{key}")
def manage(key: ID, body: Account, s: DB, u: Admin) -> out.Public:
    s.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
    s.refresh(u)
    if not u.active or not u.admin:
        raise HTTPException(403, "Administrator access required.")
    r = get(s, User, key)
    if r.id == u.id:
        raise HTTPException(409, "Another administrator must change your own access.")
    if (
        r.admin
        and r.active
        and not (body.active and body.admin)
        and s.query(User).filter_by(admin=True, active=True).count() <= 1
    ):
        raise HTTPException(409, "Keep an active administrator.")
    if r.admin != body.admin:
        log(
            s,
            u,
            "Role changed to " + ("administrator" if body.admin else "user"),
            "User",
            key,
        )
    if r.active != body.active:
        log(s, u, "Activated" if body.active else "Deactivated", "User", key)
    r.admin, r.active = body.admin, body.active
    s.execute(delete(Login).where(Login.owner == key))
    save(s)
    return profile(r)


def events(s, u):
    q = s.query(Audit)
    return q if u.admin else q.filter(Audit.actor == u.id)


def event(s, r):
    return dict(**fields(r), by=name(s, r.actor) if r.actor else "Worker")


@router.get("/audit-logs", response_model=out.Events)
def audit(
    s: DB,
    u: Me,
    q: str = "",
    start: date | None = None,
    end: date | None = None,
    action: str = "",
    actor: ID | None = None,
    p: int = Query(1, ge=1),
    export: bool = False,
):
    query = events(s, u)
    actions = [
        a
        for (a,) in query.with_entities(Audit.action).distinct().order_by(Audit.action)
    ]
    if actor and u.admin:
        query = query.filter_by(actor=actor)
    if action:
        query = query.filter_by(action=action)
    if q:
        query = query.filter(
            or_(
                Audit.description.icontains(q, autoescape=True),
                Audit.actor.in_(
                    s.query(User.id).filter(User.name.icontains(q, autoescape=True))
                ),
            )
        )
    day = func.date(func.timezone("UTC", Audit.created))
    if start:
        query = query.filter(day >= start)
    if end:
        query = query.filter(day <= end)
    query = query.order_by(Audit.created.desc())
    if export:
        buf = io.StringIO()
        w = csv.writer(buf)
        keys = "id actor action resource target version job created outcome description".split()
        w.writerow(keys)
        for r in query.yield_per(200):
            w.writerow([getattr(r, k) for k in keys])
        return Response(
            buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=activity.csv"},
        )
    return dict(**page(query, p, lambda r: event(s, r)), actions=actions)


@router.get("/dashboard")
def dashboard(s: DB, u: Me, days: int = Query(30, ge=1, le=90)) -> out.Dashboard:
    docs = own(s.query(Document), Document, u)
    start = now().date() - timedelta(days=days - 1)
    day = func.date(func.timezone("UTC", Document.created))
    recent = docs.filter(day >= start)

    def breakdown(col):
        return [
            dict(label=k, value=v)
            for k, v in recent.with_entities(col, func.count(Document.id))
            .group_by(col)
            .order_by(col)
        ]

    timeline = dict(
        recent.with_entities(day, func.count(Document.id)).group_by(day).all()
    )
    return dict(
        total=docs.count(),
        size=docs.with_entities(func.sum(Document.size)).scalar() or 0,
        pending=docs.filter_by(status="Pending").count(),
        fourth=s.query(User).count() if u.admin else recent.count(),
        types=breakdown(Document.kind),
        statuses=breakdown(Document.status),
        timeline=[
            dict(
                label=str(start + timedelta(days=i))[5:],
                value=timeline.get(start + timedelta(days=i), 0),
            )
            for i in range(days)
        ],
        documents=[
            summary(s, d) for d in docs.order_by(Document.created.desc()).limit(5)
        ],
        activity=[
            event(s, r) for r in events(s, u).order_by(Audit.created.desc()).limit(5)
        ],
        storage=[
            dict(label=k, value=v)
            for k, v in docs.with_entities(Document.kind, func.sum(Document.size))
            .group_by(Document.kind)
            .all()
        ],
    )


@router.get("/health")
def health(s: DB) -> dict[str, bool]:
    return dict(
        api=True,
        database=s.execute(text("select 1")).scalar() == 1,
        storage=storage.ready(),
    )
