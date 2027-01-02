import json

from sqlalchemy import text

from app.commands.reconcile_dependencies import report
from app.db import Session
from app.firewall import readiness
from app.services.dependencies.edges import RELATIONS
from app.services.dependencies.permissions import TABLE


def check():
    with Session() as s:
        # Phase 6 takes a shared row lock. This session never commits.
        s.execute(text("SET LOCAL statement_timeout='15s'"))
        revision = s.scalar(text("select version_num from alembic_version"))
        ready = revision == "7dac0226f102"
        print(
            json.dumps(
                {
                    "database": "Connected",
                    "schema": revision,
                    "graph_schema_ready": ready,
                    "engine": "Bounded BFS",
                    "types": len(TABLE),
                    "relationships": len(RELATIONS),
                    "authorization": "Phase 6 Batch and private chat evidence resolution",
                    "firewall": readiness(s, True),
                    "jobs": "API lifespan polling, liveness not asserted"
                    if ready
                    else "Migration required",
                    "limitations": "Reference check covers segment joins and historical generation links only",
                    "consistency": report(s),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    check()
