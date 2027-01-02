"""Isolated rollback-only section fan-out benchmark. Run without competing test workers."""

from test_server import configure

configure()
import sys

sys.path.insert(0, "tests")
import time

import psutil
from sqlalchemy import event, insert
from test_api import account, upload
from test_processing import process

from app.db import Content, Section, Session, User, engine
from app.services.dependencies.engine import analyze
from app.services.dependencies.types import Query


def main():
    assert engine.url.database.endswith("_test")
    c, _ = account()
    uid = c.get("auth/me").json()["id"]
    d = upload(c, "campus.txt", b"Campus hours are nine to five.").json()
    vid = d["current"]["id"]
    process(vid)
    with Session() as s:
        user = s.get(User, uid)
        content = s.query(Content).filter_by(version=vid).one()
        root = {"type": "content", "id": content.id}
        last = 0
        counter = []
        event.listen(engine, "before_cursor_execute", lambda *args: counter.append(1))
        for size in (100, 1000, 5000):
            s.execute(
                insert(Section),
                [
                    {
                        "content": content.id,
                        "position": i + 1000,
                        "start": 0,
                        "end": 5,
                        "raw_start": 0,
                        "raw_end": 5,
                    }
                    for i in range(last, size)
                ],
            )
            last = size
            for label, opts in [
                ("expand", {"depth": 1}),
                ("forward", {"depth": 8}),
                ("reverse", {"direction": "reverse", "depth": 8}),
                (
                    "path",
                    {
                        "direction": "reverse",
                        "depth": 8,
                        "destination": {"type": "document", "id": d["id"]},
                    },
                ),
            ]:
                counter.clear()
                before = time.perf_counter()
                g = analyze(s, user, Query(root=root, **opts))
                print(
                    size,
                    label,
                    round((time.perf_counter() - before) * 1000),
                    len(counter),
                    len(g.model_dump_json().encode()),
                    round(psutil.Process().memory_info().rss / 1048576),
                    len(g.nodes),
                    g.coverage.limits,
                    flush=True,
                )
                assert len(g.nodes) <= 150
        s.rollback()


if __name__ == "__main__":
    main()
