"""One request, one identity. No graph records are shared across requests."""

from sqlalchemy.orm import defer

from app import chat
from app.chat_db import Chat, Evidence, Response
from app.db import Chunk, Content, Document, Job, Section, Source, Version, now
from app.firewall_db import Decision
from app.memory_db import Generation, Memory, Model, Result, Retrieval, Task
from app.scanner_db import Finding, Review, Scan
from app.scanner_db import Result as Assessment
from app.services import firewall as fw

from .types import KINDS, Node

TABLE = dict(
    zip(
        KINDS,
        (
            Source,
            Document,
            Version,
            Job,
            Content,
            Section,
            Chunk,
            Memory,
            Generation,
            Task,
            Model,
            Retrieval,
            Response,
            Scan,
            Finding,
            Review,
            Decision,
        ),
        strict=True,
    )
)
GRAPH = ("MEMORY_VIEW", "MEMORY_GRAPH_VIEW")


class Access:
    def __init__(self, s, u):
        self.s, self.u = s, u
        self.rows = {}
        self.visible = {}
        self.batches = {}
        self.verdicts = {}
        self.export = s.info.get("export", False)
        self.started = now()
        self.deadlines = []
        s.info["graph"] = True
        fw.bind(
            s, u, s.info.get("purpose"), s.info.get("justification", ""), required=True
        )

    def scope(self, stmt, cls):
        if cls == Response:
            return stmt.join(Chat, Chat.id == Response.chat).filter(
                Chat.owner == self.u.id, Chat.expires > now()
            )
        if cls == Retrieval:
            return stmt.filter(Retrieval.owner == self.u.id, ~Retrieval.hidden)
        if cls == Decision:
            return stmt.filter(
                Decision.subject == self.u.id, Decision.created < self.started
            )
        if self.u.admin or cls == Model:
            return stmt
        if hasattr(cls, "owner"):
            return stmt.filter(cls.owner == self.u.id)
        if cls == Generation:
            return stmt.join(Memory, Memory.id == Generation.memory).filter(
                Memory.owner == self.u.id
            )
        if cls == Review:
            stmt = stmt.join(Finding, Finding.id == Review.finding)
        if cls in (Finding, Review):
            stmt = stmt.join(Assessment, Assessment.id == Finding.result).join(
                Scan, Scan.id == Assessment.job
            )
            cls = Scan
        if cls in (Chunk, Section):
            stmt = stmt.join(Content, Content.id == cls.content)
            cls = Content
        if cls != Version:
            stmt = stmt.join(Version, Version.id == cls.version)
        return stmt.join(Document, Document.id == Version.document).filter(
            Document.owner == self.u.id
        )

    def load(self, cls, ids):
        missing = set(ids) - self.rows.setdefault(cls, {}).keys() - {None}
        if missing:
            q = self.s.query(cls).filter(cls.id.in_(missing))
            if cls in (Chunk, Memory):
                q = q.options(defer(cls.body))
            self.rows[cls].update({x.id: x for x in q})
            for k in missing:
                self.rows[cls].setdefault(k, None)
        return self.rows[cls]

    def get(self, cls, k):
        return self.load(cls, [k]).get(k)

    def permit(self, v, kind="", ops=GRAPH):
        if not v:
            return False
        d = self.get(Document, v.document)
        if not d or (not self.u.admin and d.owner != self.u.id):
            return False
        if d.id not in self.batches:
            self.batches[d.id] = fw.Batch(self.s, self.u, [d.id])
        batch = self.batches[d.id]
        for op in ops + (("RETRIEVAL_EXPORT",) if self.export else ()):
            key = (v.id, kind, op)
            if key not in self.verdicts:
                self.verdicts[key] = batch.evaluate(d, v, op, kind)
            if self.verdicts[key]["enforced"] != "ALLOW":
                return False
        base = batch.cache[v.id][0]
        return not any(
            x["code"]
            in {
                "DISABLED",
                "SOURCE_REQUIRED",
                "SECURITY",
                "INTEGRITY_BLOCKED",
                "INTEGRITY_MISMATCH",
                "MISSING_FILE",
            }
            for x in base["reasons"]
        )

    def response(self, r):
        c = self.get(Chat, r.chat)
        if not c or c.owner != self.u.id or c.expires <= now():
            return False
        if self.export and not chat.prefs(self.s, self.u).allow_export:
            return False
        info = self.s.info
        keys = ("purpose", "until", "justification", "ops")
        previous = {k: info.get(k) for k in keys}
        try:
            if chat.view(self.s, self.u, r)["status"] == "Evidence access changed":
                return False
            self.deadlines.extend(t for t in (c.expires, info.get("until")) if t)
        except (KeyError, TypeError, ValueError):
            return False
        finally:
            for k, value in previous.items():
                if value is None:
                    info.pop(k, None)
                else:
                    info[k] = value
        for link in self.s.query(Evidence).filter_by(response=r.id):
            a = link.manifest
            if (
                link.memory != a.get("id")
                or link.version != a.get("version")
                or not self.node("memory", link.memory)
                or not self.usage(a["generation"])
            ):
                return False
        return True

    def usage(self, gid):
        g = self.get(Generation, gid)
        if not g or not self.node("memory", g.memory):
            return False
        m = self.get(Memory, g.memory)
        return self.permit(self.get(Version, m.version), m.kind, fw.SEARCH)

    def node(self, t, k):
        key = t + ":" + k
        if key not in self.visible:
            row = self.get(TABLE[t], k)
            self.visible[key] = self.project(t, row) if row else None
        return self.visible[key]

    def project(self, t, x):
        key = t + ":" + x.id
        label = t.replace("_", " ").title() + " · " + x.id[:8]
        meta = {}
        url = None
        status = getattr(x, "status", "Recorded")
        old = False
        v = None
        m = None
        if t == "source":
            if x.owner != self.u.id and not self.u.admin:
                return
            # Sources have no independent version policy. Require a visible binding.
            pairs = (
                self.s.query(Version)
                .join(Document, Document.id == Version.document)
                .filter(Document.source == x.id, Document.owner == x.owner)
                .order_by(Version.number.desc())
                .limit(50)
            )
            if not any(self.permit(p) for p in pairs):
                return
            label = x.name
            status = "Verified" if x.verifier else "Unverified"
            url = "/knowledge-sources"
        elif t == "document":
            if x.owner != self.u.id and not self.u.admin:
                return
            v = (
                self.s.query(Version)
                .filter_by(document=x.id)
                .order_by(Version.number.desc())
                .first()
            )
            if not v or not self.permit(v):
                return
            label = x.title
            url = "/documents/" + x.id
        elif t == "retrieval":
            if x.owner != self.u.id or x.hidden:
                return
            results = (
                self.s.query(Result.generation).filter_by(request=x.id).limit(51).all()
            )
            if not results or not any(self.usage(i) for (i,) in results):
                return
            status = x.mode
            old = True
        elif t == "response":
            if not self.response(x):
                return
            old = True
            url = "/ai-workspace?chat=" + x.chat
        elif t == "model":
            label = "Embedding model · " + x.revision[:15]
        else:
            if t == "version":
                v = x
            elif t in ("chunk", "section"):
                c = self.get(Content, x.content)
                if not c:
                    return
                v = self.get(Version, c.version)
                old = not c.active
            elif t in ("finding", "review", "scan"):
                scan = x
                if t != "scan":
                    f = x if t == "finding" else self.get(Finding, x.finding)
                    scan = self.get(Scan, self.get(Assessment, f.result).job)
                    if t == "finding":
                        label = f.code + " · " + f.severity
                        meta["severity"] = f.severity
                        meta.update(
                            {
                                k: value
                                for k, value in f.location.items()
                                if k in ("start", "end", "page", "section", "chunk")
                                and type(value) is int
                            }
                        )
                        url = "/security-scanner/findings/" + x.id
                    else:
                        status = x.decision
                v = self.get(Version, scan.version)
                if not v or scan.document != v.document:
                    return
                if scan.memory:
                    if not self.node("memory", scan.memory):
                        return
                    m = self.get(Memory, scan.memory)
                    if m.version != v.id:
                        return
            elif t in ("memory", "generation"):
                m = x if t == "memory" else self.get(Memory, x.memory)
                if (
                    not m
                    or not (v := self.get(Version, m.version))
                    or v.document != m.document
                    or self.get(Document, v.document).owner != m.owner
                ):
                    return
                old = not self.get(Content, m.content).active
                if t == "memory":
                    label = f"Memory · {m.position}.{m.segment}"
                    url = "/memories/" + m.id
                else:
                    label = f"Generation {x.number}"
                    status = "Active" if x.active else "Retired"
                    old = old or not x.active
                old = old or m.status in ("Superseded", "Archived")
            else:
                v = self.get(Version, x.version)
                if t == "decision":
                    if x.subject != self.u.id or x.created >= self.started:
                        return
                    status = x.enforced
                    label = x.operation
                    old = True
                if t == "content":
                    old = not x.active
            if not self.permit(v, m.kind if m else ""):
                return
        if v:
            batch = self.batches[v.document]
            base, scan, _ = batch.cache[v.id]
            if t != "document":
                old = old or any(a["code"] == "SUPERSEDED" for a in base["reasons"])
                if t == "version":
                    label = f"Version {v.number} · {v.filename}"
                    status = v.review
                    url = f"/documents/{v.document}?vid={v.id}"
                meta["version"] = v.number
            meta.update(
                classification=fw.effective(batch.labels, v),
                scanner=scan["status"],
                mode=batch.cfg.mode,
                review=v.review,
            )
        for k in (
            "position",
            "segment",
            "start",
            "end",
            "page",
            "first_page",
            "last_page",
            "finished",
        ):
            if hasattr(x, k):
                meta[k] = getattr(x, k)
        if t in ("chunk", "section"):
            label = f"{t.title()} {x.position}"
        return Node(
            key=key,
            type=t,
            label=label[:120],
            created=x.created,
            status=status,
            metadata=meta,
            historical=old,
            url=url,
        )
