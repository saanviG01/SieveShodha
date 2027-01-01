"""Local operational metadata only."""

from datetime import timedelta

from app.db import Session, now
from app.scanner import distribution
from app.scanner_db import Scan, Worker
from app.services.security.registry import revision, rules, settings


def check():
    with Session() as s:
        opts = settings(s)
        rs = rules(s)
        print("Database connected ·", opts["mode"], "· rules", revision(opts, rs))
        print(
            "Worker online",
            bool(
                s.query(Worker)
                .filter(Worker.heartbeat > now() - timedelta(seconds=40))
                .first()
            ),
        )
        for k, v in rs.items():
            print(
                k,
                "available" if v["available"] else "missing optional provider",
                "enabled" if v["enabled"] else "disabled",
            )
        counts = distribution(s.query(Scan), Scan.status)
        for state in ("Queued", "Running", "Failed"):
            print(state, counts.get(state, 0))
        print(
            "Last completed",
            s.query(Scan.finished)
            .filter_by(status="Completed")
            .order_by(Scan.finished.desc())
            .limit(1)
            .scalar(),
        )


if __name__ == "__main__":
    check()
