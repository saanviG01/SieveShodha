"""Local DB operator command. Verify references in bounded pages, never rewrite evidence."""

import argparse
import json

from sqlalchemy import text

from app.db import Session, log


def inspect(s):
    status = s.execute(
        text("""select i.indisvalid,pg_get_indexdef(i.indexrelid)
       from pg_index i where i.indexrelid=to_regclass('public.ix_dep_generation')""")
    ).first()
    if status and (
        "response_memory_links" not in status[1] or "generation" not in status[1]
    ):
        raise RuntimeError("Review conflicting index definition")
    return "missing" if not status else "valid" if status[0] else "invalid"


def report(s, progress=False):
    result = {
        "index": inspect(s),
        "inspected": 0,
        "valid": 0,
        "historical_unresolved": 0,
        "inconsistent": 0,
    }
    result["proposed_updates"] = int(result["index"] != "valid")
    for sql in [
        """select m.id,case when c.content=m.content and a.version=m.version and v.document=m.document and m.position=c.position then 'valid' else 'inconsistent' end
      from memory_entries m join document_chunks c on c.id=m.chunk join extracted_contents a on a.id=c.content join document_versions v on v.id=m.version""",
        """select m.id,case when g.id is null then 'historical_unresolved' when g.memory=m.memory and x.version=m.version and m.manifest->>'id'=m.memory::text then 'valid' else 'inconsistent' end
      from response_memory_links m left join memory_versions g on g.id::text=m.manifest->>'generation' left join memory_entries x on x.id=g.memory""",
    ]:
        last = "00000000-0000-0000-0000-000000000000"
        while True:
            rows = s.execute(
                text(sql + " where m.id>cast(:last as uuid) order by m.id limit 500"),
                {"last": last},
            ).all()
            for key, state in rows:
                result["inspected"] += 1
                result[state] += 1
                last = str(key)
            if progress and rows:
                print("Inspected", result["inspected"], flush=True)
            if len(rows) < 500:
                break
    return result


def reconcile(s, apply=False):
    s.execute(text("SET LOCAL lock_timeout='3s'"))
    s.execute(text("SET LOCAL statement_timeout='30s'"))
    if apply:
        s.execute(text("select pg_advisory_xact_lock(707011)"))
        log(s, None, "Dependency reconciliation requested", "Dependencies")
    r = report(s, True)
    if apply:
        if r["index"] == "missing":
            s.execute(
                text(
                    "CREATE INDEX ix_dep_generation ON public.response_memory_links ((manifest ->> 'generation'))"
                )
            )
        if r["index"] == "invalid":
            s.execute(text("REINDEX INDEX public.ix_dep_generation"))
        if inspect(s) != "valid":
            raise RuntimeError("Index verification failed")
        log(s, None, "Dependency reconciliation completed", "Dependencies")
        r["applied"] = r["proposed_updates"]
        s.commit()
    return r


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with Session() as s:
        print(json.dumps(reconcile(s, args.apply), indent=2))
