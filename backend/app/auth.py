import hashlib
import os
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from threading import Lock
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as Unit

from .db import Login, User, db, log, now

router = APIRouter(prefix="/auth", tags=["Authentication"])
DB = Annotated[Unit, Depends(db, scope="function")]
secret = os.environ["JWT_SECRET"]
if len(secret) < 32:
    raise RuntimeError("Set a random JWT_SECRET of at least 32 characters")
secure = os.getenv("SECURE_COOKIES", "true").lower() == "true"
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex())
attempts = defaultdict(deque)
lock = Lock()


def limit(request: Request):
    with lock:
        q = attempts[request.client.host]
        t = time.monotonic()
        while q and q[0] < t - 60:
            q.popleft()
        if len(q) >= 20:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        q.append(t)


def matches(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def save(s):
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(
            409, "That email or name is already in use, or the record is still linked."
        )


def profile(u):
    return dict(
        id=u.id,
        name=u.name,
        email=u.email,
        admin=u.admin,
        active=u.active,
        created=u.created,
        last_login=u.last_login,
    )


class Public(BaseModel):
    id: str
    name: str
    email: str
    admin: bool
    active: bool

    created: datetime
    last_login: datetime | None


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Password = Annotated[str, Field(min_length=10, max_length=128)]


class Profile(Input):
    name: Name
    email: EmailStr


class Register(Profile):
    password: Password


class Credentials(Input):
    email: EmailStr
    password: str = Field(max_length=128, min_length=1)
    remember: bool = False


class Change(Input):
    current: str = Field(max_length=128)
    password: Password


def issue(res, row):
    token = secrets.token_urlsafe(48)
    row.digest = digest(token)
    age = max(1, int((row.expires - now()).total_seconds())) if row.remember else None
    access = jwt.encode(
        dict(sub=row.owner, sid=row.id, exp=now() + timedelta(minutes=15)),
        secret,
        algorithm="HS256",
    )
    for key, value, path in [
        ("access", access, "/api/v1"),
        ("refresh", row.id + "." + token, "/api/v1/auth"),
    ]:
        res.set_cookie(
            key,
            value,
            httponly=True,
            secure=secure,
            samesite="strict",
            path=path,
            max_age=age,
        )


def unauthorized():
    raise HTTPException(401, "Sign in to continue.")


def current(request: Request, s: DB):
    try:
        data = jwt.decode(
            request.cookies.get("access", ""),
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "sid"]},
        )
    except jwt.InvalidTokenError:
        unauthorized()
    row = s.get(Login, data["sid"])
    if not row or row.owner != data["sub"] or row.expires <= now():
        unauthorized()
    u = s.get(User, row.owner)
    if not u.active:
        unauthorized()
    request.state.sid = row.id
    from urllib.parse import unquote
    from .common import normalize

    try:
        pid = request.headers.get("x-purpose")
        s.info.update(
            purpose=normalize(pid) if pid else None,
            sid=row.id,
            justification=unquote(request.headers.get("x-justification", ""))[:500],
            graph="/memory-graph" in request.url.path
            or request.url.path.endswith(("/relationships", "/similar")),
            export=request.url.path.endswith("/export"),
        )
    except ValueError:
        raise HTTPException(422, "Invalid purpose")
    return u


Me = Annotated[User, Depends(current)]


def administrator(u: Me):
    if not u.admin:
        raise HTTPException(403, "Administrator access required.")
    return u


Admin = Annotated[User, Depends(administrator)]


@router.post("/register", status_code=201, dependencies=[Depends(limit)])
def register(body: Register, s: DB) -> Public:
    from .common import config

    if not config(s)["registration"]:
        raise HTTPException(403, "Registration is disabled.")
    u = User(
        name=body.name, email=body.email.lower(), password=hasher.hash(body.password)
    )
    s.add(u)
    try:
        s.flush()
    except IntegrityError:
        raise HTTPException(409, "Email already registered.")
    log(s, u, "Registered")
    save(s)
    return profile(u)


@router.post("/login", dependencies=[Depends(limit)])
def login(body: Credentials, res: Response, s: DB) -> Public:
    u = s.query(User).filter_by(email=body.email.lower()).first()
    if not matches(u.password if u else dummy, body.password) or not u.active:
        log(s, u, "Login failed", outcome="Failure")
        save(s)
        raise HTTPException(401, "Invalid email or password, or inactive account.")
    u.last_login = now()
    row = Login(
        owner=u.id,
        remember=body.remember,
        expires=now() + timedelta(hours=720 if body.remember else 12),
    )
    s.add(row)
    s.flush()
    issue(res, row)
    log(s, u, "Logged in")
    save(s)
    return profile(u)


def refresh_row(request, s):
    import uuid

    key, _, value = request.cookies.get("refresh", "").partition(".")
    try:
        key = str(uuid.UUID(key))
    except ValueError:
        unauthorized()
    row = s.query(Login).filter_by(id=key).with_for_update().first()
    if (
        not row
        or row.expires <= now()
        or not secrets.compare_digest(row.digest, digest(value))
    ):
        unauthorized()
    return row


@router.post("/refresh")
def refresh(request: Request, res: Response, s: DB):
    row = refresh_row(request, s)
    if not s.get(User, row.owner).active:
        unauthorized()
    issue(res, row)
    save(s)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, res: Response, s: DB):
    row = refresh_row(request, s)
    log(s, s.get(User, row.owner), "Logged out")
    s.delete(row)
    save(s)
    for key, path in [("access", "/api/v1"), ("refresh", "/api/v1/auth")]:
        res.delete_cookie(key, path=path, secure=secure, samesite="strict")
    return {"ok": True}


@router.get("/me")
def me(u: Me) -> Public:
    return profile(u)


@router.patch("/me")
def edit(body: Profile, u: Me, s: DB) -> Public:
    u.name = body.name
    u.email = body.email.lower()
    log(s, u, "Profile updated")
    save(s)
    return profile(u)


@router.post("/password", dependencies=[Depends(limit)])
def password(body: Change, u: Me, s: DB):
    if not matches(u.password, body.current):
        raise HTTPException(400, "Current password is incorrect.")
    u.password = hasher.hash(body.password)
    s.execute(delete(Login).where(Login.owner == u.id))
    log(s, u, "Password changed")
    save(s)
    return {"ok": True}
