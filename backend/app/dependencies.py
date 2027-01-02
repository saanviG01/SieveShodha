import csv
import io
from time import monotonic
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from fastapi import Query as Param
from pydantic import BaseModel, Field
from sqlalchemy import String, text

from app.auth import DB, Me
from app.common import ID
from app.db import Document, Source, log
from app.dependency_db import Analysis
from app.services import firewall as fw
from app.services.dependencies.edges import RELATIONS
from app.services.dependencies.engine import analyze
from app.services.dependencies.permissions import TABLE, Access
from app.services.dependencies.types import KINDS, Graph, Input, Kind, Node, Query

router = APIRouter(prefix="/dependencies", tags=["Memory dependencies"])


class Search(Input):
    type: Kind = "document"
    text: str = Field("", max_length=100)
    page: int = Field(1, ge=1, le=1000)


class Listing(BaseModel):
    items: list[Node]
    more: bool


@router.post("/search")
def search(body: Search, s: DB, u: Me) -> Listing:
    a = Access(s, u)
    cls = TABLE[body.type]
    s.execute(text("SET LOCAL statement_timeout='5s'"))
    deadline = monotonic() + 8
    stmt = a.scope(s.query(cls.id), cls)
    if body.text:
        col = {Document: Document.title, Source: Source.name}.get(
            cls, cls.id.cast(String)
        )
        stmt = stmt.filter(
            col.icontains(body.text, autoescape=True)
            | cls.id.cast(String).icontains(body.text, autoescape=True)
        )
    ids = [k for (k,) in stmt.order_by(cls.created.desc(), cls.id).limit(100)]
    items = []
    # Page only over authorized results. Bound expensive authorization scans.
    for k in ids:
        if monotonic() > deadline:
            raise HTTPException(503, "Search timed out. Narrow the filter.")
        if n := a.node(body.type, k):
            items.append(n)
        if len(items) > body.page * 10:
            break
    return Listing(
        items=items[(body.page - 1) * 10 : body.page * 10],
        more=len(items) > body.page * 10,
    )


@router.get("/overview")
@router.get("/health")
def overview(s: DB, u: Me) -> dict:
    cfg = fw.settings(s)
    return {
        "mode": cfg.mode,
        "revision": cfg.revision,
        "kinds": KINDS,
        "relations": RELATIONS,
        "admin": u.admin,
        "queued": s.query(Analysis)
        .filter_by(owner=u.id)
        .filter(Analysis.status.in_(["Queued", "Running"]))
        .count(),
    }


@router.get("/nodes/{kind}/{key}")
def node(kind: Kind, key: ID, s: DB, u: Me) -> Node:
    n = Access(s, u).node(kind, key)
    if not n:
        raise HTTPException(404, "Record unavailable")
    return n


@router.post("/graph")
@router.post("/paths")
@router.post("/impact")
@router.post("/simulate")
@router.post("/consistency/check")
def graph(body: Query, s: DB, u: Me) -> Graph:
    g = analyze(s, u, body)
    log(
        s,
        u,
        "Impact simulated" if body.scenario else "Dependencies analyzed",
        "Dependencies",
        body.root.id,
        "Partial" if g.coverage.truncated else "Success",
    )
    s.commit()
    return g


@router.post("/export")
def export(
    body: Query, s: DB, u: Me, format: Literal["json", "csv"] = "json"
) -> Response:
    g = analyze(s, u, body)
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, quoting=csv.QUOTE_ALL)
        w.writerow(
            ["source", "target", "relationship", "evidence", "record", "truncated"]
        )
        for n in g.nodes:
            w.writerow([n.key, "", n.type, "", "", g.coverage.truncated])
        for e in g.edges:
            w.writerow(
                [
                    e.source,
                    e.target,
                    e.relation,
                    e.evidence,
                    e.reference,
                    g.coverage.truncated,
                ]
            )
        data = buf.getvalue()
    else:
        data = g.model_dump_json()
    log(s, u, "Dependency export generated", "Dependencies", body.root.id)
    s.commit()
    return Response(
        data,
        media_type="application/json" if format == "json" else "text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="dependencies.{format}"'
        },
    )


@router.post("/jobs")
def enqueue(body: Query, s: DB, u: Me) -> dict:
    if s.info.get("justification") or body.proposal:
        raise HTTPException(
            422, "Use interactive review for proposals and justifications"
        )
    if not Access(s, u).node(body.root.type, body.root.id):
        raise HTTPException(404, "Record unavailable")
    if (
        s.query(Analysis)
        .filter_by(owner=u.id)
        .filter(Analysis.status.in_(["Queued", "Running"]))
        .count()
        >= 3
    ):
        raise HTTPException(429, "Finish queued checks first")
    j = Analysis(
        owner=u.id,
        session=s.info["sid"],
        purpose=s.info.get("purpose"),
        config=body.model_dump(mode="json"),
        revision=fw.settings(s).revision,
    )
    s.add(j)
    s.flush()
    log(s, u, "Dependency check requested", "Dependencies", j.id)
    s.commit()
    return {"id": j.id}


@router.get("/jobs")
def jobs(s: DB, u: Me, page: int = Param(1, ge=1, le=1000)) -> list[dict]:
    return [
        {
            "id": j.id,
            "status": j.status,
            "created": j.created,
            "updated": j.updated,
            "attempts": j.attempts,
        }
        for j in s.query(Analysis)
        .filter_by(owner=u.id)
        .order_by(Analysis.created.desc())
        .offset((page - 1) * 10)
        .limit(10)
    ]


def owned(s, u, key):
    j = s.query(Analysis).filter_by(id=key, owner=u.id).with_for_update().first()
    if not j:
        raise HTTPException(404, "Record unavailable")
    return j


@router.get("/jobs/{key}")
def reopen(key: ID, s: DB, u: Me) -> Graph:
    j = owned(s, u, key)
    if j.status not in ("Completed", "Partial") or j.purpose != s.info.get("purpose"):
        raise HTTPException(404, "Record unavailable")
    return analyze(s, u, Query(**j.config))


@router.post("/jobs/{key}/{action}")
def change(key: ID, action: Literal["cancel", "retry"], s: DB, u: Me) -> dict:
    fw.settings(s)
    j = owned(s, u, key)
    if action == "cancel" and j.status in ("Queued", "Running"):
        j.status = "Cancelled"
    elif (
        action == "retry"
        and j.status in ("Failed", "Cancelled", "Superseded")
        and j.attempts < 3
        and j.purpose == s.info.get("purpose")
        and not s.info.get("justification")
    ):
        body = Query(**j.config)
        if not Access(s, u).node(body.root.type, body.root.id):
            raise HTTPException(404, "Record unavailable")
        j.session = s.info["sid"]
        j.status = "Queued"
        j.revision = fw.settings(s).revision
    else:
        raise HTTPException(409, "Action unavailable")
    log(s, u, "Dependency check " + action, "Dependencies", j.id)
    s.commit()
    return {"status": j.status}
