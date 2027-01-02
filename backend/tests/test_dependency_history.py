from uuid import uuid4

from sqlalchemy import text
from test_api import account, upload
from test_api import migrate as migrate  # noqa: PLC0414 - pytest fixture registration
from test_dependencies import run
from test_processing import process
from test_scanner import run as scan

from app.commands.reconcile_dependencies import reconcile
from app.db import Session, engine, now
from app.services.dependencies.engine import paths
from app.services.dependencies.types import Edge, Query


def test_history():
    u, _ = account()
    d = upload(u, "guide.txt", b"University contact example@example.org").json()
    v = d["current"]["id"]
    process(v)
    path = "documents/" + d["id"]
    scan(u.get(path + "/security").json()["scan"])
    g = run(u, {"root": {"type": "version", "id": v}, "depth": 5, "related": True})
    assert "example@example.org" not in str(g)
    assert {"HAS_FINDING", "LOCATION_OVERLAP"} <= {e["relation"] for e in g["edges"]}
    new = u.post(
        path + "/versions",
        files={"file": ("revision.txt", b"Changed requirements", "text/plain")},
    ).json()
    process(new["id"])
    restored = u.post(path + "/versions/" + v + "/restore").json()
    process(restored["id"])
    q = {
        "root": {"type": "version", "id": restored["id"]},
        "direction": "reverse",
        "depth": 2,
    }
    g = run(u, q)
    assert any(
        e["relation"] == "RESTORED_FROM" and e["source"] == "version:" + v
        for e in g["edges"]
    )
    assert any(
        e["relation"] == "VERSION_SUCCESSOR" and e["source"] == "version:" + new["id"]
        for e in g["edges"]
    )
    assert not any(n["historical"] for n in run(u, dict(**q, current=True))["nodes"])


def test_reconcile():
    assert engine.url.database.endswith("_test")
    # Use one outer transaction, including PostgreSQL transactional DDL.
    with engine.connect() as conn:
        tx = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            s.execute(text("DROP INDEX public.ix_dep_generation"))
            assert reconcile(s)["proposed_updates"] == 1
            assert reconcile(s, True)["applied"] == 1
            assert reconcile(s, True)["applied"] == 0
        tx.rollback()


def test_paths_cycle():
    keys = [str(uuid4()) for _ in range(4)]
    q = Query(
        root={"type": "memory", "id": keys[0]},
        destination={"type": "memory", "id": keys[-1]},
        depth=5,
    )
    edges = [
        Edge(
            id=str(i),
            source="memory:" + keys[x],
            target="memory:" + keys[y],
            reference="fixture",
            created=now(),
            evidence="Fixture",
            relation="Fixture",
            directed=i != 4,
        )
        for i, (x, y) in enumerate([(0, 1), (0, 2), (1, 3), (2, 3), (1, 2), (2, 0)])
    ]
    route = paths(q, edges, set())
    assert [len(p.edges) for p in route] == [2, 2, 3, 3]
    assert [p.association for p in route] == [False, False, True, True]
    assert not paths(q, edges[:2], set())
