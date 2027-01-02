from datetime import date, datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field, model_validator

from app.common import ID
from app.services.firewall import Input

Kind = Literal[
    "source",
    "document",
    "version",
    "processing",
    "content",
    "section",
    "chunk",
    "memory",
    "generation",
    "embedding_job",
    "model",
    "retrieval",
    "response",
    "scan",
    "finding",
    "review",
    "decision",
]
KINDS = get_args(Kind)


class Ref(Input):
    type: Kind
    id: ID

    @property
    def key(self):
        return self.type + ":" + self.id


class Query(Input):
    root: Ref
    destination: Ref | None = None
    direction: Literal["forward", "reverse", "both"] = "forward"
    depth: int = Field(2, ge=1, le=8)
    nodes: int = Field(150, ge=1, le=350)
    edges: int = Field(350, ge=1, le=900)
    paths: int = Field(4, ge=1, le=10)
    kinds: list[Kind] = Field(default_factory=list, max_length=len(KINDS))
    relations: list[str] = Field(default_factory=list, max_length=40)
    current: bool = False
    related: bool = False
    dismissed: bool = False
    start: date | None = None
    end: date | None = None
    scenario: (
        Literal[
            "unavailable",
            "retire",
            "deactivate",
            "restrict",
            "classification",
            "policy",
        ]
        | None
    ) = None
    proposal: ID | None = None

    @model_validator(mode="after")
    def check(self):
        if self.start and self.end and self.end < self.start:
            raise ValueError("Invalid dates")
        if self.scenario and (
            self.direction != "forward"
            or self.related
            or self.root.type
            not in {
                "unavailable": ["document", "version"],
                "retire": ["version"],
                "deactivate": ["memory"],
                "restrict": ["source"],
                "classification": ["version", "document"],
                "policy": ["version", "document"],
            }[self.scenario]
        ):
            raise ValueError("Choose an applicable root and forward lineage")
        return self


class Node(BaseModel):
    key: str
    type: Kind
    label: str
    status: str
    created: datetime
    historical: bool
    depth: int = 0
    metadata: dict = {}
    url: str | None = None


class Edge(BaseModel):
    id: str
    source: str
    target: str
    relation: str
    evidence: str
    reference: str
    created: datetime
    directed: bool = True
    historical: bool = False
    metadata: dict = {}


class Coverage(BaseModel):
    truncated: bool
    limits: list[str]
    depth: int
    elapsed_ms: int


class Issue(BaseModel):
    key: str
    reason: str
    detected: datetime
    action: str = "Review original records. No automatic changes."


class Path(BaseModel):
    nodes: list[str]
    edges: list[str]
    association: bool


class Simulation(BaseModel):
    scenario: str
    eligible: int
    projected: int
    unknown: int
    historical_answers: int


class Ranking(BaseModel):
    key: str
    retrievals: int
    citations: int


class Impact(BaseModel):
    rankings: list[Ranking]
    direct: int
    indirect: int
    counts: dict[str, int]
    usage: dict[str, int]
    associations: int
    simulation: Simulation | None = None


class Graph(BaseModel):
    nodes: list[Node]
    edges: list[Edge]
    coverage: Coverage
    paths: list[Path]
    impact: Impact
    issues: list[Issue]
    timeline: list[dict]
