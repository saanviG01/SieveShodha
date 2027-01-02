from datetime import timedelta
from statistics import median, quantiles
from uuid import uuid4

import pytest
from test_api import account, upload
from test_api import migrate as migrate
from test_processing import process

from app import firewall_db as db
from app.db import Session, now
from app.memory_worker import claim, work
from app.services import firewall as fw
from app.services.embeddings import MiniLM


@pytest.mark.parametrize(
    "hard,denied,review,missing,expected",
    [
        (True, False, False, False, "DENY"),
        (False, True, True, True, "DENY"),
        (False, False, True, True, "INDETERMINATE"),
        (False, False, True, False, "REVIEW_REQUIRED"),
        (False, False, False, False, "ALLOW"),
    ],
)
def test_outcomes(hard, denied, review, missing, expected):
    assert fw.outcome(hard, denied, review, missing, "Monitor") == (
        expected,
        "DENY" if hard else "ALLOW",
    )
    assert fw.outcome(hard, denied, review, missing, "Enforce") == (expected, expected)


def test_typed():
    base = {"name": "Data", "operations": ["MEMORY_VIEW"], "effect": "ALLOW"}
    for values in [
        {"sql": "x"},
        {"grantable": True},
        {"operations": ["DROP"]},
        {"expires": now(), "starts": now() + timedelta(days=1)},
    ]:
        with pytest.raises(ValueError):
            fw.Rule(**{**base, **values})


def test_workflow():
    admin, _ = account(True)
    user, _ = account()
    other, _ = account()
    uid = user.get("auth/me").json()["id"]
    root = "firewall/"

    def ok(r):
        assert r.is_success, r.text
        return r.json()

    def change(path, **kw):
        rev = ok(admin.get(root + "settings"))["revision"]
        return ok(
            admin.post(
                root + path,
                json=dict(revision=rev, confirm=True, reason="Synthetic test", **kw),
            )
        )

    assert user.get(root + "settings").status_code == 403
    assert user.post(root + "simulate", json={}).status_code == 403
    assert ok(user.get(root + "purposes/available")) == []
    doc = ok(upload(user, data=b"Lantern research project uses purple magnets."))
    vid = doc["current"]["id"]
    process(vid)
    path = "documents/" + doc["id"]
    ok(admin.post(path + "/review", json={"status": "Approved"}))
    ok(user.post(path + "/generate-memory"))
    work(MiniLM(), *claim())
    p = next(
        p for p in ok(admin.get(root + "purposes"))["items"] if p["code"] == "research"
    )
    pid = p["id"]
    assert user.post("chat/sessions", json={"purpose": pid}).status_code == 403
    a = change("purposes/" + pid + "/assign", subject=uid)
    ok(user.post("chat/sessions", json={"purpose": pid}))
    change("classifications", versions=[vid], level="Confidential")
    user.headers.update({"X-Purpose": pid})
    probe = {"purpose": pid, "version": vid, "operation": "MEMORY_SEARCH"}

    def simulate(**kw):
        return ok(admin.post(root + "simulate", json=dict(subject=uid, **probe, **kw)))

    def rule(effect, **kw):
        code = "test" + uuid4().hex
        return change(
            "policies",
            code=code,
            definition=dict(
                effect=effect,
                name="Synthetic",
                document=doc["id"],
                purposes=[pid],
                operations=kw.pop("operations", list(fw.OPS[4:])),
                **kw,
            ),
        )

    def publish(r):
        change("policies/" + r["id"] + "/publish")

    def search(mode="keyword"):
        return ok(user.post("search/" + mode, json={"query": "magnets"}))["total"]

    allow = rule("ALLOW")
    assert simulate(proposal=allow["id"])["proposed"]["evaluated"] == "ALLOW"
    assert simulate()["current"]["evaluated"] == "DENY"
    publish(allow)
    review = rule("REVIEW_REQUIRED", operations=["MEMORY_SEARCH"], grantable=True)
    publish(review)
    assert search() == 1
    assert simulate()["current"]["evaluated"] == "REVIEW_REQUIRED"

    def request():
        return ok(
            user.post(
                root + "access-requests",
                json=dict(**probe, hours=2, justification="Synthetic research"),
            )
        )["id"]

    req = request()
    reason = {"reason": "Synthetic review"}
    assert (
        user.post(root + "access-requests/" + req + "/approve", json=reason).status_code
        == 403
    )
    assert other.get(root + "access-requests").json() == []
    ok(user.post(root + "access-requests/" + req + "/cancel", json=reason))
    ok(admin.post(root + "access-requests/" + request() + "/reject", json=reason))
    ok(
        admin.post(
            root + "access-requests/" + request() + "/approve",
            json=dict(**reason, hours=1),
        )
    )
    grant = ok(user.get(root + "access-requests"))[0]["grant"]
    assert simulate()["current"]["evaluated"] == "ALLOW"
    assert (
        simulate(time=(now() + timedelta(hours=2)).isoformat())["proposed"]["evaluated"]
        == "REVIEW_REQUIRED"
    )
    pause = change("emergency", scope="Retrieval", hours=1)
    try:
        assert search() == 0
    finally:
        change("emergency/" + pause["id"] + "/release")
    cfg = ok(admin.get(root + "settings"))

    def mode(value):
        data = {k: cfg[k] for k in ["requests", "hours", "retention", "notifications"]}
        ok(
            admin.patch(
                root + "settings",
                json=dict(
                    **data,
                    mode=value,
                    revision=ok(admin.get(root + "settings"))["revision"],
                    confirm=True,
                    **reason,
                ),
            )
        )

    assert cfg["mode"] == "Monitor"
    mode("Enforce")
    try:
        for kind in ["keyword", "semantic", "hybrid"]:
            assert search(kind) == 1
        assert ok(other.get("memories"))["total"] == 0
        assert ok(user.get("memory-graph"))["nodes"]
        graph_body = dict(root=dict(type="version", id=vid), depth=5)
        assert (
            ok(user.post("dependencies/graph", json=graph_body))["impact"]["counts"][
                "memory"
            ]
            == 1
        )
        deny = rule("DENY")
        publish(deny)
        assert search() == 0
        assert not ok(user.get("memory-graph"))["nodes"]
        assert user.post("dependencies/export", json=graph_body).status_code == 404
        change("policies/" + deny["id"] + "/disable")
        assert search() == 1
        ok(admin.post(root + "grants/" + grant["id"] + "/revoke", json=reason))
        assert search() == 0
        change("assignments/" + a["id"] + "/revoke")
        assert user.post("dependencies/graph", json=graph_body).status_code == 403
        assert not ok(user.get(root + "purposes/available"))
        assert ok(user.get("memories"))["total"] == 0
        assert ok(user.get(root + "decisions"))["total"] > 0
        assert "version" not in ok(user.get(root + "decisions"))["items"][0]
        assert ok(admin.get(root + "overview"))["health"]["active_policies"] >= 2
    finally:
        mode("Monitor")
        for item in [allow, review]:
            change("policies/" + item["id"] + "/disable")
    assert user.delete(path).is_success
    assert not ok(user.get(root + "access-requests"))
    with Session() as s:
        assert s.query(db.Label).filter_by(version=vid).count() == 1
        times = [
            n / 1000 for (n,) in s.query(db.Decision.duration_us).filter_by(subject=uid)
        ]
        print(
            "batch decision ms",
            len(times),
            median(times),
            quantiles(times, n=100, method="inclusive")[94],
        )


def test_bound_chat_revocation(monkeypatch):
    """Revoke on the inference boundary, before any model result leaves the backend."""
    import json

    from test_chat import DOCS, Ollama, ask, publish

    from app.chat_db import Response
    from app.db import Version
    from app.memory_worker import pulse

    user, _ = account()
    admin, _ = account(True)
    uid = user.get("auth/me").json()["id"]
    aid = admin.get("auth/me").json()["id"]
    model = MiniLM()
    pulse(model, True)
    doc = publish(user, admin, model, 0, DOCS[0])
    with Session.begin() as s:
        vid = s.query(Version).filter_by(document=doc).one().id
        pid = s.query(db.Purpose).filter_by(code="general").one().id
        assignment = db.Assignment(
            subject=uid, purpose=pid, actor=aid, reason="Synthetic chat"
        )
        s.add(assignment)
        from app.firewall import remember

        remember(s, vid)
        s.add(
            db.Label(version=vid, level="Internal", actor=aid, reason="Synthetic chat")
        )
        policy = db.Policy(
            code="chat" + uuid4().hex, actor=aid, active=1, status="Active"
        )
        s.add(policy)
        s.flush()
        s.add(
            db.Revision(
                policy=policy.id,
                number=1,
                definition=fw.Rule(
                    name="Test chat",
                    document=doc,
                    purposes=[pid],
                    operations=list(fw.OPS[4:]),
                    effect="ALLOW",
                ).model_dump(),
                actor=aid,
                reason="Test chat",
            )
        )
        cfg = fw.settings(s, True)
        assert cfg.mode == "Monitor"
        cfg.mode = "Enforce"
        cfg.revision += 1
    revoke = False

    async def info(self):
        return {"ready": True, "digest": "test"}

    async def generate(self, messages, metrics, progress):
        if revoke:
            with Session.begin() as s:
                fw.settings(s, True).revision += 1
                s.get(db.Assignment, assignment.id).revoked = now()
        progress(1)
        return json.dumps(
            {
                "outcome": "Supported",
                "claims": [{"source": "S1", "quote": DOCS[0].split(".")[0] + "."}],
            }
        )

    monkeypatch.setattr(Ollama, "info", info)
    monkeypatch.setattr(Ollama, "generate", generate)
    try:
        assert user.post("chat/sessions", json={}).status_code == 403
        chat = user.post(
            "chat/sessions", json={"purpose": pid, "mode": "keyword"}
        ).json()
        path = "chat/sessions/" + chat["id"]
        assert user.patch(path, json={"purpose": pid}).status_code == 422
        first = ask(user, path, "annual leave")
        assert first["answer"] and first["firewall"]["decision"]
        assert admin.get(path).status_code == 404
        revoke = True
        response = user.post(
            path + "/stream",
            json={"message": "annual leave", "request_id": str(uuid4())},
        )
        last = json.loads(response.text.splitlines()[-1])
        assert last["stage"] == "Evidence access changed"
        with Session() as s:
            assert not s.get(Response, last["id"]).answer
        for x in user.get(path + "/export").json()["messages"]:
            assert not x["answer"] and not x["evidence"] and not x["validation"]
        assert (
            user.post(
                path + "/stream",
                json={"message": "annual leave", "request_id": str(uuid4())},
            ).status_code
            == 403
        )
    finally:
        with Session.begin() as s:
            cfg = fw.settings(s, True)
            cfg.mode = "Monitor"
            cfg.revision += 1
            s.get(db.Policy, policy.id).status = "Disabled"
            s.get(db.Assignment, assignment.id).revoked = now()


def test_immutable_and_disabled():
    from sqlalchemy.exc import DBAPIError

    admin, _ = account(True)
    user, _ = account()
    uid = user.get("auth/me").json()["id"]
    with Session() as s:
        p = db.Purpose(code="test" + uuid4().hex, name="Test")
        s.add(p)
        s.flush()
        u = s.get(fw.User, uid)
        a = db.Assignment(subject=uid, purpose=p.id, actor=uid, reason="Synthetic")
        s.add(a)
        assert fw.available(s, u, now()).filter_by(id=p.id).first()
        a.expires = now() - timedelta(hours=1)
        assert not fw.available(s, u, now()).filter_by(id=p.id).first()
        a.expires = None
        p.enabled = False
        assert not fw.available(s, u, now()).filter_by(id=p.id).first()
        policy = db.Policy(code="test" + uuid4().hex, actor=uid)
        s.add(policy)
        s.flush()
        r = db.Revision(
            policy=policy.id, actor=uid, number=1, definition={}, reason="Synthetic"
        )
        s.add(r)
        s.flush()
        r.reason = "Changed"
        with pytest.raises(DBAPIError):
            s.flush()
        s.rollback()
    cfg = admin.get("firewall/settings").json()
    bad = {
        "revision": cfg["revision"] - 1,
        "confirm": True,
        "reason": "Synthetic",
        "name": "Test",
        "code": "stale",
    }
    assert admin.post("firewall/purposes", json=bad).status_code == 409


def test_policies_and_cost():
    from time import perf_counter_ns

    from app.db import Document, User, Version
    from app.firewall import conflicts, remember
    from app.services.memory import eligibility

    user, _ = account()
    admin, _ = account(True)
    uid = user.get("auth/me").json()["id"]
    aid = admin.get("auth/me").json()["id"]
    doc = upload(user, data=b"Synthetic report on solar panel efficiency.").json()
    vid = doc["current"]["id"]
    process(vid)
    assert admin.post(
        "documents/" + doc["id"] + "/review", json={"status": "Approved"}
    ).is_success
    with Session() as s:
        d = s.get(Document, doc["id"])
        v = s.get(Version, vid)
        u = s.get(User, uid)
        p = s.query(db.Purpose).filter_by(code="general").one()
        remember(s, vid)
        s.add(db.Assignment(subject=uid, purpose=p.id, actor=aid, reason="Synthetic"))
        s.info.update(purpose=p.id)
        policy = db.Policy(
            code="cost" + uuid4().hex, actor=aid, status="Active", active=1
        )
        s.add(policy)
        s.flush()
        r = fw.Rule(
            name="Synthetic", operations=["MEMORY_VIEW"], document=d.id, effect="ALLOW"
        )
        rev = db.Revision(
            policy=policy.id,
            number=1,
            actor=aid,
            definition=r.model_dump(),
            reason="Synthetic",
        )
        s.add(rev)
        cfg = fw.settings(s, True)
        cfg.mode = "Enforce"

        def evaluate(**kw):
            return fw.Batch(s, u, [d.id]).evaluate(
                d, v, "MEMORY_VIEW", record=False, **kw
            )

        assert evaluate()["enforced"] == "INDETERMINATE"
        assert evaluate(level="Confidential")["enforced"] == "DENY"
        assert evaluate(level="Restricted")["enforced"] == "DENY"
        s.add(db.Label(actor=aid, version=vid, level="Internal", reason="Synthetic"))
        assert evaluate()["enforced"] == "ALLOW"
        assert not r.model_copy(update={"starts": now() + timedelta(hours=1)}).applies(
            now(), u, d, v, "Internal", "", p.id, "MEMORY_VIEW"
        )
        assert not r.model_copy(update={"expires": now()}).applies(
            now(), u, d, v, "Internal", "", p.id, "MEMORY_VIEW"
        )
        assert (
            conflicts(r.model_copy(update={"effect": "DENY"}), [rev])[0]["prevails"]
            == "DENY"
        )
        assert not conflicts(
            r.model_copy(update={"effect": "DENY", "operations": ["MEMORY_SEARCH"]}),
            [rev],
        )
        before, after = [], []
        for i in range(50):
            start = perf_counter_ns()
            assert eligibility(s, d, v)["eligible"]
            middle = perf_counter_ns()
            assert evaluate()["enforced"] == "ALLOW"
            end = perf_counter_ns()
            before.append((middle - start) / 1e6)
            after.append((end - middle) / 1e6)
        for name, values in (("baseline", before), ("firewall", after)):
            print(
                name,
                len(values),
                median(values),
                quantiles(values, n=100, method="inclusive")[94],
            )
        v.blocked = True
        assert evaluate()["enforced"] == "DENY"
        v.blocked = False
        d.status = "Rejected"
        assert evaluate()["enforced"] == "DENY"
        s.rollback()
