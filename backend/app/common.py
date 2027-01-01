import uuid
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import AfterValidator, BaseModel, Field

from .db import Config, Notice, Preference, User


def normalize(v):
    return str(uuid.UUID(v))


ID = Annotated[str, AfterValidator(normalize)]
Kind = Literal["txt", "pdf", "docx"]
State = Literal["Pending", "Approved", "Rejected"]
Category = Literal[
    "Academic", "Research", "Policies", "Reports", "Technical", "Personal", "Other"
]
Text = Annotated[str, Field(max_length=2000)]


class Page(BaseModel):
    items: list[dict]
    total: int


def page(q, n, render, limit=10):
    return dict(
        total=q.order_by(None).count(),
        items=[render(r) for r in q.offset((n - 1) * limit).limit(limit)],
    )


def fields(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def own(q, model, u):
    return q if u.admin else q.filter(model.owner == u.id)


def get(s, model, key, u=None):
    q = s.query(model).filter_by(id=key)
    if u:
        q = own(q, model, u)
    obj = q.first()
    if not obj:
        raise HTTPException(404, "Record not found.")
    return obj


def name(s, key):
    return s.get(User, key).name if key else "Unknown"


def config(s):
    row = s.query(Config).first()
    return (
        row.data
        if row
        else dict(types=["pdf", "docx", "txt"], mb=10, registration=True)
    )


def prefs(s, u):
    row = s.query(Preference).filter_by(owner=u).first()
    return (
        row.data
        if row
        else dict(theme="light", view="list", date="local", notifications=True)
    )


def notify(s, owner, message, document=None, job=None):
    if prefs(s, owner)["notifications"]:
        s.add(Notice(owner=owner, message=message, document=document, job=job))
