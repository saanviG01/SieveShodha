import json
from test_api import account, upload, migrate as migrate
from test_processing import process
from test_scanner import run
from test_chat import ask
from app.services.llm import Ollama
from app.services.embeddings import MiniLM
from app.memory_worker import claim, pulse, work
from app.db import Session, Version
from app.storage import storage


def test_missing_content_and_mismatch():
    u, _ = account()
    d = upload(u, data=b"Synthetic text only").json()
    v = d["current"]["id"]
    key = u.post("scanner/scans", json=dict(document=d["id"])).json()["id"]
    run(key)
    assert u.get("scanner/scans/" + key).json()["status"] == "Partial"
    with Session() as s:
        assert not s.get(Version, v).blocked
    process(v)
    with Session() as s:
        path = storage.path(s.get(Version, v).storage_key)
    path.write_bytes(b"Synthetic mismatch")
    key = u.get("documents/" + d["id"] + "/security").json()["scan"]
    run(key)
    assert u.get("scanner/findings?code=integrity").json()["total"] == 1
    with Session() as s:
        assert s.get(Version, v).blocked


def test_revoke_during_generation(monkeypatch):
    u, _ = account()
    a, _ = account(True)
    source = u.post("sources", json=dict(name="Test archive")).json()["id"]
    assert a.post(
        "sources/" + source + "/verify", json=dict(notes="Synthetic source")
    ).is_success
    d = upload(u, data=b"Library hours are posted on Mondays.", source=source).json()
    path = "documents/" + d["id"]
    process(d["current"]["id"])
    assert a.post(path + "/review", json=dict(status="Approved")).is_success
    old = a.get("scanner/settings").json()
    try:
        assert a.patch(
            "scanner/settings", json=dict(old, mode="Enforce", verified=True)
        ).is_success
        assert u.post(path + "/generate-memory").status_code == 409
        key = u.post("scanner/scans", json=dict(document=d["id"])).json()["id"]
        run(key)
        assert u.post(path + "/generate-memory").is_success
        model = MiniLM()
        pulse(model, True)
        work(model, *claim())
        m = u.get("memories").json()["items"][0]
        direct = u.post(
            "scanner/scans", json=dict(document=d["id"], memory=m["id"])
        ).json()["id"]
        run(direct)
        assert u.get("memories/" + m["id"] + "/security").json()["direct"]["allowed"]
        chat = (
            "chat/sessions/"
            + u.post("chat/sessions", json=dict(mode="keyword")).json()["id"]
        )
        calls = []

        async def info(self):
            return dict(ready=True, digest="mock")

        async def generate(self, messages, metrics, progress):
            calls.append(1)
            if len(calls) == 2:
                assert u.patch(
                    "sources/" + source, json=dict(name="Updated archive")
                ).is_success
            progress(1)
            return json.dumps(
                dict(
                    outcome="Supported",
                    claims=[
                        dict(source="S1", quote="Library hours are posted on Mondays.")
                    ],
                )
            )

        monkeypatch.setattr(Ollama, "info", info)
        monkeypatch.setattr(Ollama, "generate", generate)
        first = ask(u, chat, "Library hours")
        assert first["answer"] and first["evidence"][0]["security"]["fresh"]
        assert not ask(u, chat, "Library hours")["answer"]
        assert len(calls) == 2
        assert not u.get("ai/responses/" + first["id"]).json()["evidence"]
        assert all(not m["answer"] for m in u.get(chat + "/export").json()["messages"])
        assert not u.post("search/keyword", json=dict(query="Library")).json()["items"]
        assert not ask(u, chat, "Library or archive hours?")["answer"]
        assert len(calls) == 2
    finally:
        assert a.patch("scanner/settings", json=old).is_success
