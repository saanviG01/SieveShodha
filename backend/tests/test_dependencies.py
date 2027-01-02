import json
import time

from test_api import account, browser, upload
from test_api import migrate as migrate  # noqa: PLC0414 - pytest fixture registration
from test_chat import DOCS, Ollama, ask
from test_processing import process

from app.db import Session, Version
from app.memory_db import Memory
from app.memory_worker import claim, pulse, work
from app.services.dependencies.jobs import work as check
from app.services.embeddings import MiniLM


def run(c, q, op="graph"):
    t = time.perf_counter()
    r = c.post("dependencies/" + op, json=q)
    assert r.is_success, r.text
    print(
        op, q.get("direction"), round((time.perf_counter() - t) * 1000), len(r.content)
    )
    return r.json()


def test_bounds():
    u, _ = account()
    v, _ = account()
    d = upload(u).json()
    q = {"root": {"type": "document", "id": d["id"]}}
    for c, status in [(browser(), 401), (v, 404)]:
        assert c.post("dependencies/graph", json=q).status_code == status
    for extra in [
        {"depth": 9},
        {"nodes": 0},
        {"relations": ["arbitrary"]},
        {"sql": ""},
    ]:
        assert u.post("dependencies/graph", json={**q, **extra}).status_code == 422
    assert run(u, dict(**q, nodes=1))["coverage"]["truncated"]
    assert len(run(u, dict(**q, edges=1))["edges"]) == 1
    j = run(u, q, "jobs")["id"]
    assert u.post("dependencies/jobs/" + j + "/cancel").is_success
    assert u.post("dependencies/jobs/" + j + "/retry").is_success
    check()
    assert v.get("dependencies/jobs/" + j).status_code == 404
    assert u.get("dependencies/jobs/" + j).is_success


def test_lineage(monkeypatch):
    async def info(self):
        return {"ready": True, "digest": "test"}

    async def generate(self, messages, metrics, progress):
        progress(1)
        return json.dumps(
            {
                "outcome": "Supported",
                "claims": [{"source": "S1", "quote": DOCS[1].split(".")[0] + "."}],
            }
        )

    monkeypatch.setattr(Ollama, "info", info)
    monkeypatch.setattr(Ollama, "generate", generate)
    u, _ = account()
    admin, _ = account(True)
    model = MiniLM()
    pulse(model, True)
    source = u.post("sources", json={"name": "Synthetic university"}).json()["id"]
    d = upload(u, "guide.txt", DOCS[1].encode(), source=source).json()
    vid = d["current"]["id"]
    process(vid)
    path = "documents/" + d["id"]
    assert admin.post(path + "/review", json={"status": "Approved"}).is_success
    assert u.post(path + "/generate-memory").is_success
    work(model, *claim())
    chat = (
        "chat/sessions/"
        + u.post("chat/sessions", json={"mode": "keyword"}).json()["id"]
    )
    r = ask(u, chat, "university library")
    assert r["answer"], r
    target = {"type": "response", "id": r["id"]}
    root = {"type": "document", "id": d["id"]}
    q = {"root": root, "depth": 8, "destination": target}
    g = run(u, q, "paths")
    assert g["paths"] and not g["issues"]
    assert len(g["impact"]["rankings"]) == 2
    for kind in u.get("dependencies/overview").json()["kinds"]:
        assert u.post("dependencies/search", json={"type": kind}).is_success
    assert len({e["id"] for e in g["edges"]}) == len(g["edges"])
    assert {"RETURNED_IN", "SELECTED_FOR_CONTEXT", "PROVIDED_TO_MODEL", "CITED_BY"} <= {
        e["relation"] for e in g["edges"]
    }
    assert g["impact"]["usage"]["CITED_BY"] == 1
    assert g["impact"]["counts"]["response"] == 1
    assert "opens at" not in json.dumps(run(u, q, "export"))
    assert "CITED_BY" in u.post("dependencies/export?format=csv", json=q).text
    reverse = run(u, {"root": target, "depth": 8, "direction": "reverse"})
    assert "source:" + source in {n["key"] for n in reverse["nodes"]}
    assert not run(admin, q)["paths"]
    assert admin.post("dependencies/graph", json={"root": target}).status_code == 404
    sim = run(u, dict(**q, scenario="unavailable"), "simulate")["impact"]["simulation"]
    assert sim["eligible"] == 1 and sim["projected"] == 0
    with Session() as s:
        assert s.get(Version, vid).review == "Approved"
        m = s.query(Memory).filter_by(version=vid).one()
        assert m.status == "Active"
    assert u.post("memories/" + m.id + "/deactivate").is_success
    assert not run(u, q)["paths"]
    assert u.post("dependencies/export", json={"root": target}).status_code == 404
