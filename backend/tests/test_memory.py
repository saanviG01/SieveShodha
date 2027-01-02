from datetime import timedelta

import numpy as np
import pytest
from test_api import account, browser, upload, migrate as migrate
from test_processing import process

from app.db import Session, Version, now
from app.memory_db import Task
from app.memory_worker import claim, pulse, work
from app.services.embeddings import MiniLM, validate
from app.storage import storage

DATA = [
    (
        "Employees receive twenty days of paid annual leave each year.",
        "How much vacation time do staff get?",
    ),
    (
        "The library opens at nine and closes at six on weekdays.",
        "When can I borrow books?",
    ),
    (
        "Food and drinks are forbidden in the computer laboratory.",
        "May I eat near the lab PCs?",
    ),
    (
        "Students must bring identification to the final exam.",
        "What do I need for my university examination?",
    ),
    (
        "Researchers monitor carbon emissions and forest biodiversity.",
        "Ecological studies of trees and pollution",
    ),
    (
        "Use git branches and run unit tests before merging code.",
        "Software development workflow",
    ),
]


def test_validation():
    for bad in [np.zeros((1, 384)), np.full((1, 384), np.nan), np.ones((1, 10))]:
        with pytest.raises(ValueError):
            validate(bad, 1)


def test_memory():
    model = MiniLM()
    pulse(model, True)
    for text in [
        "Heading\n\n" + "行\tΔ emoji 🌍 column 1 | 2\n" * 300,
        "long paragraph " * 2000,
    ]:
        parts = list(model.segments(text))
        assert "".join(i[2] for i in parts) == text and all(
            len(model.tok.encode(t)) <= model.limit for _, _, t in parts
        )
    assert browser().get("memories").status_code == 401
    user, _ = account()
    admin, _ = account(True)
    other, _ = account()
    assert user.get("embeddings/models").status_code == 403
    docs = []
    for i, (body, query) in enumerate(DATA):
        d = upload(user, f"guide{i}.txt", body.encode()).json()
        docs.append(d["id"])
        path = "documents/" + d["id"]
        process(d["current"]["id"])
        assert user.post(path + "/generate-memory").status_code == 409
        assert admin.post(path + "/review", json={"status": "Approved"}).is_success
        j = user.post(path + "/generate-memory").json()
        assert j["id"] == user.post(path + "/generate-memory").json()["id"]
        work(model, *claim())
        assert user.get("embedding-jobs/" + j["id"]).json()["status"] == "Completed"
    assert user.get("memories").json()["total"] == len(DATA)
    rr = []
    times = []
    for i, (_, query) in enumerate(DATA):
        result = user.post("search/semantic", json=dict(query=query, top_k=3)).json()
        ids = [x["document"] for x in result["items"]]
        rr.append(1 / (1 + ids.index(docs[i])) if docs[i] in ids else 0)
        times.append(result["duration_ms"])
    print(
        "RR@3",
        rr,
        "ms",
        times,
        "MRR",
        sum(rr) / len(rr),
        "Recall",
        sum(bool(x) for x in rr) / len(rr),
    )
    assert sum(rr) > 2
    user_id = user.get("auth/me").json()["id"]
    logs = "retrieval-logs?actor=" + user_id + "&mode=semantic&document_id=" + docs[0]
    assert admin.get(logs).json()["total"] >= 1
    assert other.get(logs).status_code == 404
    assert user.get("retrieval-logs?start=2026-02-02&end=2026-01-01").status_code == 422
    assert user.get("memory-timeline?q=activated").json()["total"] >= 6
    for mode in ["keyword", "hybrid", "semantic"]:
        payload = dict(query="carbon emissions", filters=dict(document_ids=[docs[4]]))
        r = user.post("search/" + mode, json=payload).json()
        assert r["total"] == 1
        assert other.post("search/" + mode, json=payload).json()["total"] == 0
        assert other.get("retrieval-logs/" + r["id"] + "/results").status_code == 404
    m = r["items"][0]
    path = "memories/" + m["id"]
    for suffix in ["", "/relationships", "/versions", "/timeline"]:
        assert other.get(path + suffix).status_code == 404
        assert user.get(path + suffix).is_success
    assert user.post(path + "/deactivate").is_success
    assert user.post("search/keyword", json=payload).json()["total"] == 0
    assert user.post(path + "/activate").is_success
    j = user.post(path + "/re-embed").json()
    work(model, *claim())
    assert len(user.get(path + "/versions").json()) == 2
    assert user.get("dashboard/memory").json()["total"] == 6
    assert user.post("search/hybrid", json=dict(query=" ", top_k=55)).status_code == 422
    assert admin.post(
        "documents/" + docs[4] + "/review", json={"status": "Rejected"}
    ).is_success
    assert user.post("search/keyword", json=payload).json()["total"] == 0
    assert user.post(path + "/activate").status_code == 409
    assert user.post(path + "/archive").is_success
    assert user.post(path + "/activate").status_code == 409
    assert user.get("retrieval-logs/export").status_code == 200
    assert user.get("settings/memory").status_code == 403
    assert user.get("search/history").json()["total"] > 0
    assert user.delete("search/history/" + r["id"]).is_success
    assert user.get("retrieval-logs/" + r["id"] + "/results").status_code == 404
    # A failed vector refresh must not withdraw the last good publication.
    path = "documents/" + docs[0]
    first = user.get(path + "/memories").json()["items"][0]
    job = user.post(path + "/regenerate-embeddings").json()
    with Session.begin() as s:
        t = s.get(Task, job["id"])
        t.settings = dict(t.settings, retries=0)
    work(None, *claim())
    assert user.get("embedding-jobs/" + job["id"]).json()["status"] == "Failed"
    assert (
        user.get(path + "/memories").json()["items"][0]["generation"]
        == first["generation"]
    )
    retry = user.post("embedding-jobs/" + job["id"] + "/retry").json()
    old = claim()
    assert not claim()
    with Session.begin() as s:
        s.get(Task, retry["id"]).heartbeat = now() - timedelta(minutes=5)
    fresh = claim()
    assert old[1] != fresh[1]
    work(model, *old)
    assert user.post("embedding-jobs/" + retry["id"] + "/cancel").is_success
    work(model, *fresh)
    assert (
        user.get(path + "/memories").json()["items"][0]["generation"]
        == first["generation"]
    )
    new = user.post(
        path + "/versions",
        files={"file": ("guide.txt", b"New leave policy. " * 180, "text/plain")},
    ).json()
    process(new["id"])
    assert user.get("memories/" + first["id"]).json()["effective"] == "Superseded"
    assert user.post(path + "/generate-memory").status_code == 409
    assert admin.post(path + "/review", json={"status": "Approved"}).is_success
    assert user.post(path + "/generate-memory").is_success
    work(model, *claim())
    assert user.get(path + "/memories").json()["total"] > 2
    with Session() as s:
        file = storage.path(s.get(Version, new["id"]).storage_key)
    original = file.read_bytes()
    try:
        file.write_bytes(b"Modified")
        assert not user.get(path + "/memory-eligibility").json()["eligible"]
        assert (
            user.post(
                "search/keyword",
                json=dict(query="leave", filters=dict(document_ids=[docs[0]])),
            ).json()["total"]
            == 0
        )
    finally:
        file.write_bytes(original)
    assert user.get(path + "/memory-eligibility").json()["eligible"]
    assert user.get("memories/" + first["id"] + "/relationships").json()["edges"]
    entries = user.get(path + "/memories").json()["items"]
    active = [row for row in entries if row["effective"] == "Active"]
    # The last fragment is shorter and below the configured cosine threshold.
    left = min(active,key=lambda row:(row["position"],row["segment"]))["id"]

    def graph(key, rel=""):
        return user.get("memory-graph", params={"key": key, "relation": rel}).json()[
            "scores"
        ]

    suggestion = graph(left)[0]
    right = suggestion["id"]
    action = f"memories/{left}/relationships/{right}?decision="
    assert other.post(action + "Confirmed").status_code == 404
    assert user.post(action + "Confirmed").is_success
    assert left in [x["id"] for x in graph(right, "Confirmed relationship")]

    def reviewed(include=False):
        result = user.post(
            "dependencies/graph",
            json=dict(
                root=dict(type="memory", id=right),
                related=True,
                dismissed=include,
                depth=1,
            ),
        )
        assert result.is_success, result.text
        assert result.json()["impact"]["counts"]["memory"] == 1
        return [
            e["relation"]
            for e in result.json()["edges"]
            if not e["directed"] and "memory:" + left in (e["source"], e["target"])
        ]

    assert reviewed() == ["CONFIRMED"]
    assert user.post(action + "Dismissed").is_success
    assert left not in [x["id"] for x in graph(right)]
    assert reviewed() == [] and reviewed(True) == ["DISMISSED"]
    assert left in [x["id"] for x in graph(right, "Dismissed relationship")]
    assert user.delete(path).is_success
    assert user.get("memories/" + first["id"]).status_code == 404
