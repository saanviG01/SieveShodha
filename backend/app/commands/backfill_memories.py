"""Operator-only explicit backfill. Default to a dry run."""

from argparse import ArgumentParser
from collections import Counter
from app.db import Session, Document, User
from app.services.memory import enqueue, current, eligibility
from app.memory_db import Task
from app.services.embeddings import REV


def backfill(apply=False, batch=25):
    counts = Counter()
    cursor = None
    while True:
        with Session.begin() as s:
            q = s.query(Document).order_by(Document.id)
            if cursor:
                q = q.filter(Document.id > cursor)
            docs = q.limit(batch).all()
            if not docs:
                return dict(counts)
            for d in docs:
                cursor = d.id
                e = eligibility(s, d, current(s, d.id))
                if not e["eligible"]:
                    counts[e["reasons"][0]["code"]] += 1
                    continue
                tasks = s.query(Task).filter_by(content=e["content"])
                if any(
                    j.status in ("Queued", "Processing")
                    or (
                        j.status == "Completed"
                        and j.settings["revision"] == REV
                        and not j.settings["chunk"]
                    )
                    for j in tasks
                ):
                    counts["existing"] += 1
                    continue
                if apply:
                    enqueue(s, s.get(User, d.owner), d.id)
                counts["queued" if apply else "eligible"] += 1


if __name__ == "__main__":
    parser = ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--dry-run", action="store_true")
    parser.add_argument("--batch", type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.batch <= 100:
        parser.error("Choose a batch size from 1 to 100")
    print(backfill(args.apply, args.batch))
