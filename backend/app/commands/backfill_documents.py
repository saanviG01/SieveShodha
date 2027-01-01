from app.db import Document, Session, Version
from app.services.versions import append
from app.storage import storage


def backfill():
    count = 0
    with Session() as s:
        while True:
            d = (
                s.query(Document)
                .filter(
                    ~s.query(Version).filter(Version.document == Document.id).exists()
                )
                .with_for_update(skip_locked=True)
                .first()
            )
            if not d:
                break
            try:
                data = storage.path(d.id).read_bytes()
            except OSError:
                data = None
            append(s, d, None, data, d.kind, d.filename, legacy=True)
            count += 1
    return count


if __name__ == "__main__":
    print("Backfilled", backfill())
