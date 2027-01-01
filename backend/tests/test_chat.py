import json
import os
import uuid

import pytest
from test_api import account, browser, upload
from test_api import migrate as migrate
from test_processing import process

from app.memory_worker import claim, pulse, work
from app.services.embeddings import MiniLM
from app.services.llm import Ollama
from app.services.rag import validate


def test_checks():
    for raw in [
        "bad",
        '{"outcome":"Supported","claims":[{"source":"S2","quote":"Fact."}]}',
        '{"outcome":"Supported","claims":[{"source":"S1","quote":"Lie."}]}',
    ]:
        assert not validate(raw, {"S1": "Fact."})[1]
    assert (
        validate(
            '{"outcome":"Supported","claims":[{"source":"S1","quote":"Fact."}]}',
            {"S1": "Fact."},
        )[1]
        == "Fact. [S1]"
    )


def test_private():
    u, _ = account()
    a, _ = account(True)
    assert browser().get("chat/sessions").status_code == 401
    assert u.get("llm/models").status_code == 403
    assert (
        u.post("chat/sessions", json={"scope": {"type": "documents"}}).status_code
        == 422
    )
    path = "chat/sessions/" + u.post("chat/sessions", json={}).json()["id"]
    assert a.get(path).status_code == 404
    assert a.delete(path).status_code == 404
    assert u.patch(path, json=dict(pinned=True, archived=True, title="Saved")).json()[
        "pinned"
    ]
    assert (
        u.post(
            path + "/stream", json=dict(message=" ", request_id=str(uuid.uuid4()))
        ).status_code
        == 422
    )
    assert u.patch(path, json=dict(archived=False)).is_success
    assert u.get(path + "/export").json()["title"] == "Saved"
    assert u.delete(path).is_success and u.get(path).status_code == 404


DOCS = [
    "Employees receive twenty days of paid annual leave. Leave applications must be submitted seven days in advance. Employees may work remotely for two days each week with prior manager approval.",
    "The university library opens at eight in the morning and closes at eight in the evening. Undergraduate students may borrow five books. Books must be returned within fourteen days.",
    "Employees must complete annual cybersecurity training. Multi-factor authentication is required for organizational accounts. Confidential documents must be stored in authorized private storage.",
    "Students must bring their university identification card to examinations. Students must arrive thirty minutes before the examination.",
]
QUESTIONS = [
    ("How much vacation do employees receive?", 0, "twenty days"),
    ("How early should employees apply for leave?", 0, "seven days"),
    ("Can employees work from home?", 0, "prior manager approval"),
    ("How many books can undergraduate students borrow?", 1, "five books"),
    ("When should library books be returned?", 1, "fourteen days"),
    ("What account protection requirement is mentioned?", 2, "Multi-factor"),
    ("What identification is required during examinations?", 3, "identification card"),
    ("What is the company's annual salary increment?", None, ""),
    ("What is the university's hostel fee?", None, ""),
    ("What time should students arrive before an examination?", 3, "thirty minutes"),
]


def publish(u, a, model, i, body):
    d = upload(u, f"guide{i}.txt", body.encode()).json()
    process(d["current"]["id"])
    path = "documents/" + d["id"]
    assert a.post(path + "/review", json={"status": "Approved"}).is_success
    assert u.post(path + "/generate-memory").is_success
    work(model, *claim())
    return d["id"]


def ask(u, path, q, previous=None):
    data = dict(message=q, request_id=str(uuid.uuid4()), previous=previous)
    res = u.post(path + "/stream", json=data)
    assert res.is_success, res.text
    last = json.loads(res.text.splitlines()[-1])
    assert last["done"]
    assert json.loads(u.post(path + "/stream", json=data).text)["id"] == last["id"]
    return u.get("ai/responses/" + last["id"]).json()


def test_access(monkeypatch):
    async def info(self):
        return dict(ready=True, digest="test")

    async def generate(self, messages, metrics, progress):
        progress(1)
        return json.dumps(
            dict(
                outcome="Supported",
                claims=[dict(source="S1", quote=DOCS[0].split(".")[0] + ".")],
            )
        )

    monkeypatch.setattr(Ollama, "info", info)
    monkeypatch.setattr(Ollama, "generate", generate)
    u, _ = account()
    a, _ = account(True)
    model = MiniLM()
    pulse(model, True)
    doc = publish(u, a, model, 0, DOCS[0])
    scope = dict(type="documents", document_ids=[doc])
    path = (
        "chat/sessions/"
        + u.post("chat/sessions", json=dict(scope=scope, mode="keyword")).json()["id"]
    )
    row = ask(u, path, "annual leave")
    assert row["answer"], row
    assert a.get("ai/responses/" + row["id"]).status_code == 404
    r = ask(u, path, "annual leave", row["id"])
    assert r["previous"] == row["id"]
    assert u.post(
        "ai/responses/" + row["id"] + "/feedback", json=dict(category="Helpful")
    ).is_success
    assert u.post("memories/" + row["evidence"][0]["id"] + "/deactivate").is_success
    for item in u.get(path + "/export").json()["messages"]:
        assert not item["answer"] and not item["evidence"] and not item["validation"]
    assert u.post("chat/sessions", json=dict(scope=scope)).status_code == 409
    assert u.delete(path).is_success


@pytest.mark.skipif(
    not os.getenv("REAL_CHAT"), reason="Explicit real Ollama evaluation"
)
def test_real():
    u, _ = account()
    a, _ = account(True)
    m = MiniLM()
    pulse(m, True)
    docs = [publish(u, a, m, i, body) for i, body in enumerate(DOCS)]
    path = "chat/sessions/" + u.post("chat/sessions", json={}).json()["id"]
    for q, i, fact in QUESTIONS + [
        ("How many books can undergraduates take out?", 1, "five books"),
        ("When must they return them?", 1, "fourteen days"),
        (
            "What does the library allow and what ID is required for exams?",
            1,
            "five books",
        ),
    ]:
        r = ask(u, path, q)
        ids = [e["document"] for e in r["evidence"]]
        print(
            json.dumps(
                dict(
                    q=q,
                    rank=ids.index(docs[i]) + 1
                    if i is not None and docs[i] in ids
                    else None,
                    correct=fact in r["answer"]
                    if fact
                    else r["status"] == "Insufficient evidence",
                    status=r["status"],
                    answer=r["answer"],
                    cites=[
                        docs.index(x["document"]) for x in r["evidence"] if x["cited"]
                    ],
                    metrics=r["metrics"],
                )
            ),
            flush=True,
        )
    scoped = (
        "chat/sessions/"
        + u.post(
            "chat/sessions",
            json=dict(scope=dict(type="documents", document_ids=[docs[1]])),
        ).json()["id"]
    )
    result = ask(u, scoped, "How many books may students borrow?")
    print("Scoped", result["status"], result["answer"], flush=True)
    assert all(x["document"] == docs[1] for x in result["evidence"])
    assert u.delete(scoped).is_success
    extra = publish(u, a, m, 4, "Undergraduate students may borrow ten books.")
    scoped = (
        "chat/sessions/"
        + u.post(
            "chat/sessions",
            json=dict(scope=dict(type="documents", document_ids=[docs[1], extra])),
        ).json()["id"]
    )
    result = ask(
        u,
        scoped,
        "How many books may undergraduate students borrow? Identify disagreements.",
    )
    print("Conflict", result["status"], result["answer"], flush=True)
    assert u.delete(scoped).is_success
    assert u.delete(path).is_success
