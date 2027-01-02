"""Leased, requester-bound background verification. Delivery always runs a fresh projection."""

import asyncio
import logging
import os
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_

from app.db import Login, Session, User, log, now
from app.dependency_db import Analysis as Job
from app.services.firewall import settings

from .engine import analyze
from .types import Query


class Cancelled(Exception):
    pass


def work():
    with Session.begin() as s:
        j = (
            s.query(Job)
            .filter(
                or_(
                    Job.status == "Queued",
                    (Job.status == "Running") & (Job.expires < now()),
                )
            )
            .order_by(Job.created)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not j:
            days = max(1, min(365, int(os.getenv("DEPENDENCY_JOB_DAYS", "30"))))
            expired = (
                s.query(Job.id)
                .filter(
                    Job.updated < now() - timedelta(days=days),
                    ~Job.status.in_(["Running", "Queued"]),
                )
                .limit(100)
            )
            s.query(Job).filter(Job.id.in_(expired.statement)).delete(
                synchronize_session=False
            )
            return
        if j.attempts >= 3:
            j.status = "Failed"
            return
        j.token = token = str(uuid4())
        j.attempts += 1
        j.status = "Running"
        j.expires = now() + timedelta(seconds=45)

    def pulse():
        with Session.begin() as s:
            if (
                not s.query(Job)
                .filter_by(id=j.id, status="Running", token=token)
                .filter(Job.expires > now())
                .update({"expires": now() + timedelta(seconds=45)})
            ):
                raise Cancelled

    try:
        with Session.begin() as s:
            u = s.get(User, j.owner)
            login = s.get(Login, j.session)
            if (
                not u.active
                or not login
                or login.owner != u.id
                or login.expires <= now()
                or settings(s).revision != j.revision
            ):
                raise HTTPException(403)
            s.info.update(sid=j.session, purpose=j.purpose)
            graph = analyze(s, u, Query(**j.config), pulse)
            outcome = "Partial" if graph.coverage.truncated else "Completed"
    except Cancelled:
        return
    except HTTPException:
        outcome = "Superseded"
    except Exception as exc:  # noqa: BLE001 - isolate worker failures and log only their type
        logging.getLogger(__name__).warning(
            "Dependency check failed (%s)", type(exc).__name__
        )
        outcome = "Failed"
    with Session.begin() as s:
        if settings(s).revision != j.revision:
            outcome = "Superseded"
        if (
            s.query(Job)
            .filter_by(id=j.id, status="Running", token=token)
            .filter(Job.expires > now())
            .update({"status": outcome, "expires": None})
        ):
            log(
                s,
                s.get(User, j.owner),
                "Dependency check " + outcome,
                "Dependencies",
                j.id,
            )


async def loop():
    while True:
        await asyncio.sleep(4)
        try:
            await asyncio.to_thread(work)
        except Exception as exc:  # noqa: BLE001 - isolate worker failures and log only their type
            logging.getLogger(__name__).warning(
                "Dependency worker unavailable (%s)", type(exc).__name__
            )
            await asyncio.sleep(15)
