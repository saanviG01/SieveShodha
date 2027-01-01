import asyncio
import json
from datetime import timedelta
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.auth import DB, Admin, Me, current
from app.chat_db import Chat, Configuration, Evidence, Feedback, Preferences, Response
from app.common import ID, fields
from app.db import Session, User, log, now
from app.services import rag
from app.services.embeddings import CACHE, REV
from app.services.llm import Mode, Ollama, Settings
from app.services.memory import policy
from app.services.retrieval import Filters, Search, retrieve

from .services import firewall as fw

router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Pref(Input):
    mode: Mode | None = None
    style: Literal["Concise", "Detailed"] = "Concise"
    timestamps: bool = True
    metrics: bool = False
    enter_to_send: bool = True
    expand_sources: bool = False
    history_panel: bool = True
    use_previous_questions: bool = True
    allow_export: bool = True


class Scope(Input):
    type: Literal["all", "documents", "sources"] = "all"
    document_ids: list[ID] = Field(default_factory=list, max_length=20)
    source_ids: list[ID] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def check(self):
        for k, ids in [("documents", self.document_ids), ("sources", self.source_ids)]:
            if (self.type == k) != bool(ids) or len(set(ids)) != len(ids):
                raise ValueError("Choose a valid scope.")
        return self


def context(s, u, chat, ops=fw.AI, required=True):
    s.info["ops"] = ops
    p = fw.bind(s, u, chat.purpose, chat.justification, chat.purpose_until, required)
    if p:
        deadline = chat.created + timedelta(hours=p.hours)
        if not chat.purpose_until or min(deadline, chat.purpose_until) <= now():
            raise HTTPException(403, "Start a new chat for this purpose.")
        s.info["until"] = min(deadline, chat.purpose_until)
    return p


class Create(Input):
    purpose: ID | None = None
    justification: str = Field("", max_length=500)
    scope: Scope = Field(default_factory=Scope)
    mode: Mode | None = None


class Edit(Input):
    pinned: bool | None = None
    archived: bool | None = None
    title: str | None = Field(None, min_length=1, max_length=120)
    mode: Mode | None = None


class Ask(Input):
    message: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")
    request_id: ID
    previous: ID | None = None


class Report(Input):
    category: Literal[
        "Helpful",
        "Not helpful",
        "Incorrect information",
        "Incorrect citation",
        "Irrelevant information",
        "Missing information",
        "Outdated information",
        "Conflicting information",
        "Other",
    ]
    comment: str = Field("", max_length=1500)
    expected: str = Field("", max_length=1500)
    citation: str = Field("", max_length=8)


def config(s):
    row = s.query(Configuration).order_by(Configuration.created.desc()).first()
    return Settings(**row.data) if row else Settings(), row.id if row else "environment"


def prefs(s, u):
    row = s.query(Preferences).filter_by(owner=u.id).first()
    return Pref(**row.data) if row else Pref()


def chats(s, u):
    return s.query(Chat).filter(Chat.owner == u.id, Chat.expires > now())


def require(row):
    if row is None:
        raise HTTPException(404, "Conversation or response unavailable.")
    return row


def owned(s, u, key):
    return require(chats(s, u).filter_by(id=key).first())


def responses(s, u):
    return s.query(Response).join(Chat).filter(Chat.owner == u.id, Chat.expires > now())


def filters(chat):
    return {k: v for k, v in chat.scope.items() if k != "type"}


def check_scope(s, u, scope):
    if scope["type"] == "all":
        return
    kind = scope["type"]
    if set(scope["document_ids"] + scope["source_ids"]) - {
        r["id"] for r in rag.options(s, u)[kind]
    }:
        raise HTTPException(
            409, "Scope unavailable. Choose eligible knowledge in a new chat."
        )


def scope_visible(s, u, chat):
    try:
        context(s, u, chat)
        if chat.scope["type"] == "all":
            return []
        kind = chat.scope["type"]
        ids = set(chat.scope["document_ids"] + chat.scope["source_ids"])
        visible = [x for x in rag.options(s, u)[kind] if x["id"] in ids]
        return visible if len(visible) == len(ids) else None
    except HTTPException:
        return None


def view(s, u, row):
    chat = owned(s, u, row.chat)
    links = s.query(Evidence).filter_by(response=row.id).order_by(Evidence.rank).all()
    try:
        context(
            s,
            u,
            chat,
            fw.AI
            + ("RESPONSE_PUBLISH",)
            + fw.READ
            + (("CONVERSATION_EXPORT",) if s.info.get("export") else ()),
        )
        evidence = rag.resolve(s, u, [x.manifest for x in links], filters(chat))
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        evidence = None
    safe = evidence is not None and (
        not row.answer or any(x["cited"] for x in evidence)
    )
    fb = s.query(Feedback).filter_by(response=row.id).first()
    return dict(
        id=row.id,
        created=row.created,
        chat=row.chat,
        question=row.question,
        answer=row.answer if safe else "",
        mode=row.mode,
        previous=row.previous,
        retrieval=row.retrieval if safe else None,
        firewall=row.config.get("firewall") if safe else None,
        status=row.status if safe else "Evidence access changed",
        metrics=row.metrics if safe else {},
        model=row.config.get("model"),
        digest=row.config.get("digest"),
        configuration=row.config["version"],
        template=row.template,
        events=row.events if safe else [],
        validation=row.validation if safe else {},
        evidence=evidence if safe else [],
        feedback=fields(fb) if safe and fb else None,
    )


@router.get("/chat/options")
def choices(s: DB, u: Me):
    s.info["ops"] = fw.AI
    c, _ = config(s)
    return dict(
        **rag.options(s, u),
        preferences=prefs(s, u),
        mode=c.mode,
        limit=c.question_limit,
        retention=c.retention_days,
        feedback=c.feedback,
    )


@router.put("/settings/conversations")
def save_preferences(body: Pref, s: DB, u: Me):
    row = s.query(Preferences).filter_by(owner=u.id).first() or Preferences(owner=u.id)
    row.data = body.model_dump()
    s.add(row)
    log(s, u, "Preferences updated", "AI")
    s.commit()
    return body


@router.get("/health/rag")
async def health(s: DB, u: Me):
    c, _ = config(s)
    info = await Ollama(c).info()
    cached = (CACHE / "model.safetensors").exists()
    return dict(model=c.model, ready=info["ready"], embedding=cached)


@router.get("/llm/models")
async def models(s: DB, u: Admin):
    c, v = config(s)
    last = (
        s.query(Response)
        .filter(
            Response.metrics["inference_at"].astext.isnot(None),
            Response.config["model"].astext == c.model,
        )
        .order_by(Response.created.desc())
        .first()
    )
    return dict(
        settings=c,
        version=v,
        info=await Ollama(c).info(),
        last_success=last.metrics["inference_at"] if last else None,
    )


@router.put("/settings/ai")
@router.post("/llm/test")
async def settings(body: Settings, s: DB, u: Admin, request: Request):
    llm = Ollama(body)
    info = await llm.info()
    if not info["ready"] or body.passages > body.candidates:
        raise HTTPException(422, "Check local model, context and candidate limits.")
    if request.method == "POST":
        metrics = {}
        try:
            await llm.generate(
                [dict(role="user", content="Say hello in English.")], metrics, None
            )
        except Exception:
            raise HTTPException(503, "Local inference failed.")
        log(s, u, "Model tested", "AI")
        s.commit()
        return metrics
    s.add(Configuration(actor=u.id, data=body.model_dump(), model_info=info))
    log(s, u, "Model configuration changed", "AI")
    s.commit()
    return body


@router.post("/chat/sessions")
def create(body: Create, s: DB, u: Me):
    c, _ = config(s)
    p = fw.bind(s, u, body.purpose, body.justification, required=True)
    s.info["ops"] = fw.AI
    scope = body.scope.model_dump()
    check_scope(s, u, scope)
    row = Chat(
        purpose=body.purpose,
        justification=body.justification,
        purpose_until=now() + timedelta(hours=p.hours) if p else None,
        owner=u.id,
        mode=body.mode or prefs(s, u).mode or c.mode,
        scope=scope,
        expires=now() + timedelta(days=c.retention_days),
    )
    s.add(row)
    s.flush()
    log(s, u, "Created", "Conversation", row.id)
    s.commit()
    return fields(row)


@router.get("/chat/sessions")
def sessions(
    s: DB, u: Me, page: int = Query(1, ge=1), q: str = Query("", max_length=120)
):
    rows = (
        chats(s, u)
        .filter(Chat.title.icontains(q, autoescape=True))
        .order_by(Chat.pinned.desc(), Chat.updated.desc())
    )
    return dict(
        total=rows.count(),
        items=[
            {k: v for k, v in fields(r).items() if k not in ("scope", "justification")}
            for r in rows.offset((page - 1) * 40).limit(40)
        ],
    )


@router.patch("/chat/sessions/{key}")
def edit(key: ID, body: Edit, s: DB, u: Me):
    row = owned(s, u, key)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(row, k, v)
    log(s, u, "Updated " + ",".join(body.model_fields_set), "Conversation", key)
    s.commit()
    return fields(row)


@router.delete("/chat/sessions/{key}")
def delete(key: ID, s: DB, u: Me):
    s.delete(owned(s, u, key))
    log(s, u, "Deleted", "Conversation", key)
    s.commit()
    return {"deleted": True}


@router.get("/chat/sessions/{key}")
@router.get("/chat/sessions/{key}/export")
def detail(key: ID, s: DB, u: Me, request: Request):
    chat = owned(s, u, key)
    if request.url.path.endswith("/export"):
        if not prefs(s, u).allow_export:
            raise HTTPException(403, "Exports disabled.")
        log(s, u, "Exported", "Conversation", key)
        s.commit()
    selected = scope_visible(s, u, chat)
    return dict(
        **{
            **fields(chat),
            "scope_available": selected is not None,
            "selected_scope": selected or [],
            "scope": chat.scope
            if selected is not None
            else {"type": "all", "document_ids": [], "source_ids": []},
        },
        messages=[
            view(s, u, r)
            for r in responses(s, u)
            .filter(Response.chat == key)
            .order_by(Response.created)
        ],
    )


@router.get("/ai/responses")
def history(
    s: DB,
    u: Me,
    page: int = Query(1, ge=1),
    memory: ID = None,
    retrieval: ID = None,
    status: str = "",
    mode: Mode = None,
):
    rows = responses(s, u)
    if memory:
        rows = rows.join(Evidence).filter(Evidence.memory == memory)
    if retrieval:
        rows = rows.filter(Response.retrieval == retrieval)
    if memory or retrieval:
        visible = [
            r.id for r in rows if view(s, u, r)["status"] != "Evidence access changed"
        ]
        rows = rows.filter(Response.id.in_(visible))
    if status:
        rows = rows.filter(Response.status == status)
    if mode:
        rows = rows.filter(Response.mode == mode)
    return dict(
        total=rows.count(),
        items=[
            view(s, u, r)
            for r in rows.order_by(Response.created.desc())
            .offset((page - 1) * 15)
            .limit(15)
        ],
    )


@router.get("/ai/responses/{key}")
def inspect_response(key: ID, s: DB, u: Me):
    return view(s, u, require(responses(s, u).filter(Response.id == key).first()))


@router.post("/ai/responses/{key}/feedback")
def feedback(key: ID, body: Report, s: DB, u: Me):
    data = inspect_response(key, s, u)
    if not config(s)[0].feedback or data["status"] in (
        "Running",
        "Evidence access changed",
    ):
        raise HTTPException(409, "Feedback unavailable.")
    if body.citation and not any(
        r["cited"] and r["ref"] == body.citation for r in data["evidence"]
    ):
        raise HTTPException(422, "Unknown citation.")
    row = s.query(Feedback).filter_by(response=key).first() or Feedback(response=key)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    s.add(row)
    log(s, u, "Feedback submitted", "Response", key)
    s.commit()
    return fields(row)


@router.get("/dashboard/ai")
def usage(s: DB, u: Me, days: int = Query(30, ge=1, le=365)):
    rows = responses(s, u).filter(Response.created >= now() - timedelta(days=days))

    def counts(col):
        return dict(rows.with_entities(col, func.count()).group_by(col).all())

    def avg(k):
        return rows.with_entities(func.avg(Response.metrics[k].as_integer())).scalar()

    return dict(
        responses=rows.count(),
        conversations=chats(s, u).count(),
        status=counts(Response.status),
        modes=counts(Response.mode),
        retrieval_ms=avg("retrieval_ms"),
        generation_ms=avg("generation_ms"),
        feedback=dict(
            rows.join(Feedback)
            .with_entities(Feedback.category, func.count())
            .group_by(Feedback.category)
            .all()
        ),
        cited=rows.join(Evidence)
        .filter(Evidence.manifest["cited"].as_boolean())
        .count(),
    )


def record(r, label):
    r.events = [*r.events, dict(stage=label, time=now().isoformat())]


def finish(
    key, status, metrics=None, answer="", validation=None, rows=None, request=None
):
    with Session() as s:
        r = s.query(Response).filter_by(id=key).with_for_update().first()
        if not r or r.status != "Running":
            return r.status if r else "Cancelled"
        if request:
            u = current(request, s)
            chat = owned(s, u, r.chat)
            context(s, u, chat, fw.AI + ("RESPONSE_PUBLISH",))
            if rag.resolve(s, u, rows, filters(chat)) is None:
                status, answer, validation = "Evidence access changed", "", {}
            r.config = dict(
                r.config,
                firewall=dict(
                    decision=s.info.get("last_decision"),
                    purpose=chat.purpose,
                    revision=fw.settings(s).revision,
                    at=now().isoformat(),
                ),
            )
            for link in s.query(Evidence).filter_by(response=key):
                data = rows[link.rank - 1]
                link.manifest = dict(data, cited=bool(answer and data["cited"]))
        r.status = status
        r.answer = answer
        r.validation = validation or {}
        r.metrics = metrics or {}
        record(r, status)
        log(s, s.get(User, s.get(Chat, r.chat).owner), status, "Response", key)
        s.commit()
        return status


@router.post("/ai/generations/{key}/cancel")
def cancel(key: ID, s: DB, u: Me):
    require(responses(s, u).filter(Response.id == key).first())
    s.commit()
    return dict(status=finish(key, "Cancelled"))


def active(s, key, request):
    u = current(request, s)
    r = require(
        responses(s, u).filter(Response.id == key, Response.status == "Running").first()
    )
    chat = owned(s, u, r.chat)
    context(s, u, chat)
    return u, r, chat


def prepare(key, request, c, info):
    with Session() as s:
        u, r, chat = active(s, key, request)
        check_scope(s, u, chat.scope)
        p = prefs(s, u)
        previous = []
        if c.turns and p.use_previous_questions and not r.previous:
            recent = (
                responses(s, u)
                .filter(Response.chat == chat.id, Response.created < r.created)
                .order_by(Response.created.desc())
                .limit(c.turns)
            )
            for old in recent:
                if not old.answer or not view(s, u, old)["answer"]:
                    break
                previous.insert(0, old.question[:300])
                if old.previous:
                    break
        if not rag.follow(r.question, previous):
            previous = []
        query = r.question[:500]
        if previous:
            query += " " + previous[-1][:180]
        search = Search(
            query=query,
            top_k=c.candidates,
            minimum=max(c.minimum, policy(s).minimum),
            filters=Filters(**filters(chat)),
        )
        context(s, u, chat)
        result = retrieve(s, u, r.mode, search, request.state.sid)
        t = perf_counter()
        s.expire_all()
        u, r, chat = active(s, key, request)
        rows, messages, passages, estimate = rag.prepare(
            s, result["items"], c, r.question, previous, p.style
        )
        if rag.resolve(s, u, rows, filters(chat)) is None:
            s.commit()
            raise HTTPException(409, "Access changed")
        r.retrieval = result["id"]
        r.config = dict(r.config, digest=info["digest"], embedding_revision=REV)
        record(r, "Retrieval completed")
        for row in rows:
            s.add(
                Evidence(
                    response=r.id,
                    memory=row["id"],
                    version=row["version"],
                    rank=row["rank"],
                    manifest=row,
                )
            )
        record(r, "Evidence selected")
        r.metrics = dict(
            retrieval_ms=result["duration_ms"],
            context_ms=round((perf_counter() - t) * 1000),
            estimated_input=estimate,
            window=c.window,
            previous_questions=len(previous),
        )
        s.commit()
        return rows, messages, passages, r.metrics


def recheck(key, request, rows, provided=False):
    with Session() as s:
        u, r, chat = active(s, key, request)
        if rag.resolve(s, u, rows, filters(chat)) is None:
            s.commit()
            raise HTTPException(409, "Access changed")
        if not provided:
            s.commit()
        if provided:
            record(r, "Model output received")
            for link in s.query(Evidence).filter_by(response=key):
                link.manifest = rows[link.rank - 1]
            s.commit()


def event(stage, key, **kw):
    return json.dumps(dict(stage=stage, id=key, **kw)) + "\n"


async def stream(request, key, c):
    t = perf_counter()
    metrics = {}
    task = None
    try:
        yield event("Checking local model", key)
        llm = Ollama(c)
        info = await llm.info()
        if not info["ready"]:
            raise ValueError()
        yield event("Retrieving approved knowledge", key)
        rows, messages, passages, metrics = await run_in_threadpool(
            prepare, key, request, c, info
        )
        yield event("Evidence selected", key, count=len(passages))
        status, answer, marks = "Insufficient evidence", "", []
        if passages:
            await run_in_threadpool(recheck, key, request, rows)
            yield event("Generating", key)
            chunks = []
            task = asyncio.create_task(
                llm.generate(messages, metrics, lambda n: chunks.append(n))
            )
            last = perf_counter()
            sent = False
            while True:
                await asyncio.wait([task], timeout=0.5)
                if chunks and not sent:
                    for row in rows:
                        row["provided"] = bool(row["ref"])
                    await run_in_threadpool(recheck, key, request, rows, True)
                    sent = True
                if task.done():
                    break
                if perf_counter() - last > 2:
                    await run_in_threadpool(recheck, key, request, rows)
                    last = perf_counter()
                yield event("Generating", key, chunks=len(chunks))
            raw = task.result()
            yield event("Checking citations", key)
            status, answer, marks = rag.validate(raw, passages)
            for row in rows:
                row["cited"] = any(m["ref"] == row["ref"] for m in marks)
        metrics["total_ms"] = round((perf_counter() - t) * 1000)
        validation = dict(
            markers=marks, matched=bool(marks), limited=any(x["excluded"] for x in rows)
        )
        status = await run_in_threadpool(
            finish, key, status, metrics, answer, validation, rows, request
        )
    except HTTPException as e:
        status = await run_in_threadpool(
            finish,
            key,
            {503: "Retrieval unavailable", 422: "Shorten the question"}.get(
                e.status_code, "Evidence access changed"
            ),
            metrics,
        )
    except Exception:
        status = await run_in_threadpool(finish, key, "Service unavailable", metrics)
    finally:
        if task and not task.done():
            task.cancel()
        import anyio

        with anyio.CancelScope(shield=True):
            await run_in_threadpool(finish, key, "Cancelled", metrics)
    yield event(status, key, done=True)


@router.post("/chat/sessions/{key}/stream")
def ask(key: ID, body: Ask, s: DB, u: Me, request: Request):
    chat = owned(s, u, key)
    c, v = config(s)
    context(s, u, chat)
    if chat.archived:
        raise HTTPException(409, "Restore this conversation first.")
    if len(body.message) > c.question_limit:
        raise HTTPException(422, "Shorten the question.")
    if body.previous:
        require(s.query(Response).filter_by(chat=key, id=body.previous).first())
    old = s.query(Response).filter_by(chat=key, request=body.request_id).first()
    if old:
        if old.question != body.message or old.previous != body.previous:
            raise HTTPException(409, "Request ID reused.")
        return StreamingResponse(
            iter([event(old.status, old.id, done=True)]),
            media_type="application/x-ndjson",
        )
    check_scope(s, u, chat.scope)
    s.execute(func.pg_advisory_xact_lock(407123))
    if s.query(Response).filter_by(status="Running").first():
        raise HTTPException(429, "Local model busy. Retry shortly.")
    if (
        responses(s, u).filter(Response.created > now() - timedelta(minutes=1)).count()
        >= 15
    ):
        raise HTTPException(429, "Please wait a minute.")
    r = Response(
        chat=key,
        request=body.request_id,
        question=body.message,
        previous=body.previous,
        mode=chat.mode,
        template=rag.VERSION,
        config=dict(version=v, **c.model_dump()),
        events=[],
    )
    record(
        r, "Question revised or regenerated" if body.previous else "Question received"
    )
    if chat.title == "New conversation":
        chat.title = body.message[:65]
    chat.updated = now()
    chat.expires = now() + timedelta(days=c.retention_days)
    s.add(r)
    try:
        s.flush()
        log(s, u, "Generation started", "Response", r.id)
        s.commit()
    except IntegrityError:
        raise HTTPException(409, "Duplicate request.")
    return StreamingResponse(
        stream(request, r.id, c),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )


def cleanup():
    with Session() as s:
        fw.maintain(s)
        s.query(Chat).filter(Chat.expires <= now()).delete()
        s.query(Response).filter(
            Response.status == "Running",
            Response.created < now() - timedelta(minutes=8),
        ).update({"status": "Interrupted"})
        s.commit()


async def retention():
    while True:
        try:
            await run_in_threadpool(cleanup)
        except Exception:
            import logging

            logging.getLogger(__name__).warning("Conversation cleanup failed")
        await asyncio.sleep(60)
