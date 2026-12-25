"""Public response contracts. Internal user/session columns are never serialized."""

from datetime import datetime

from pydantic import BaseModel

from .auth import Public
from .common import ID, Category, Kind, Page, State


class Record(BaseModel):
    id: ID
    created: datetime
    updated: datetime


class SourceRecord(Record):
    owner: ID
    name: str
    description: str
    notes: str
    verifier: ID | None
    verified_at: datetime | None


class SourceSummary(SourceRecord):
    creator: str
    verified_by: str
    count: int


class DocumentSummary(Record):
    owner: ID
    filename: str
    title: str
    description: str
    category: Category
    kind: Kind
    tags: str
    size: int
    source: ID | None
    source_name: str
    uploader: str
    status: State
    scan: str


class DocumentPage(Page):
    items: list[DocumentSummary]


class Event(Record):
    actor: ID | None
    by: str
    action: str
    resource: str
    target: ID | None
    outcome: str
    description: str


class Events(Page):
    items: list[Event]
    actions: list[str]


class DecisionRecord(Record):
    document: ID
    reviewer: ID
    by: str
    status: State
    comments: str


class Details(DocumentSummary):
    reviews: list[DecisionRecord]
    history: list[Event]


class Metric(BaseModel):
    label: str
    value: int


class Dashboard(BaseModel):
    total: int
    size: int
    pending: int
    fourth: int
    types: list[Metric]
    statuses: list[Metric]
    timeline: list[Metric]
    documents: list[DocumentSummary]
    activity: list[Event]
    storage: list[Metric]


class UserRow(Public):
    count: int


class Accounts(Page):
    active: int
    items: list[UserRow]


class Notification(Record):
    owner: ID
    message: str
    read: bool
