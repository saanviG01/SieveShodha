from argparse import ArgumentParser

from app.catalog import published
from app.db import Document, Session, User, Version
from app.services.security.eligibility import ACTIVE, decision, enqueue
from app.services.versions import latest


def backfill(apply=False, batch=25):
    counts = {
        "eligible": 0,
        "scanned": 0,
        "required": 0,
        "outdated": 0,
        "missing": 0,
        "excluded": 0,
        "active": 0,
        "jobs": 0,
    }
    cursor = None
    while True:
        with Session.begin() as s:
            q = (
                s.query(Document, Version)
                .join(Version)
                .filter(latest())
                .order_by(Document.id)
            )
            if cursor:
                q = q.filter(Document.id > cursor)
            rows = q.limit(batch).all()
            if not rows:
                return counts
            for d, v in rows:
                cursor = d.id
                if not published(s, v):
                    counts["missing"] += 1
                    continue
                if (
                    not s.get(User, d.owner).active
                    or v.blocked
                    or v.processing != "Completed"
                    or d.status == "Rejected"
                ):
                    counts["excluded"] += 1
                    continue
                counts["eligible"] += 1
                x = decision(s, d, v)
                if x["fresh"] and x["coverage"] == "Partial":
                    counts["excluded"] += 1
                    counts["eligible"] -= 1
                    continue
                if x["status"] in ACTIVE:
                    counts["active"] += 1
                elif (
                    x["fresh"]
                    and x["coverage"] == "Complete"
                    and "Required checks missing" not in x["reasons"]
                ):
                    counts["scanned"] += 1
                else:
                    counts["required"] += 1
                    counts["outdated"] += int(x["status"] == "Outdated")
                    if apply:
                        enqueue(s, d, v, profile="Full", trigger="Backfill")
                    counts["jobs"] += 1


if __name__ == "__main__":
    parser = ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--dry-run", action="store_true")
    parser.add_argument("--batch", type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.batch <= 100:
        parser.error("Batch size must be 1 to 100")
    print(backfill(args.apply, args.batch))
