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
    details: dict | None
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
    current: dict | None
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
    version: ID | None
    job: ID | None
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
    version: ID | None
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
    document: ID | None
    job: ID | None
    owner: ID
    message: str
    read: bool


class VersionRecord(Record):
    document: ID
    number: int
    filename: str
    kind: Kind
    mime: str
    size: int
    sha256: str | None
    fingerprinted: datetime | None
    uploader: ID
    by: str
    description: str
    notes: str
    processing: str
    review: State
    scan: str
    integrity: str
    blocked: bool
    restored: ID | None
    source_name: str
    algorithm: str
    words: int | None = None
    characters: int | None = None
    chunks: int | None = None
    pages: int | None = None
    extraction: ID | None = None
    processed: datetime | None = None


class FullVersion(VersionRecord):
    provenance: dict
    check: dict | None
    info: dict | None = None
    raw_sha256: str | None = None
    normalized_sha256: str | None = None
    job: ID | None = None
    settings: dict | None = None


class ProcessingJob(Record):
    document: ID
    version: ID
    number: int
    filename: str
    requester: ID | None
    by: str
    kind: str
    status: str
    stage: str
    error: str
    attempts: int
    cancel: bool
    due: datetime
    heartbeat: datetime | None
    started: datetime | None
    finished: datetime | None
    settings: dict


class JobPage(Page):
    items: list[ProcessingJob]


class Reading(BaseModel):
    page_end: int
    text: str
    start: int
    length: int
    matches: int
    hit: int | None
