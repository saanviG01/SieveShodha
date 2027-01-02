import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .services.dependencies.jobs import loop
from . import dependencies, auth, firewall, chat, library, memories, operations, processing, scanner


def client_header(
    x_sieve: str = Header(default="1", description="Set to 1 for mutations"),
):
    pass


@asynccontextmanager
async def lifespan(app):
    checks = asyncio.create_task(loop())
    job = asyncio.create_task(chat.retention())
    try:
        yield
    finally:
        checks.cancel()
        job.cancel()


app = FastAPI(
    lifespan=lifespan,
    title="SieveShodha",
    version="7.0",
    dependencies=[Depends(client_header)],
)
origin = os.getenv("ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin],
    allow_credentials=True,
    allow_headers=["content-type", "x-sieve", "x-purpose", "x-justification"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
)


def error(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if (
            request.headers.get("origin", origin)
            not in (origin, os.getenv("API_ORIGIN", "http://127.0.0.1:8000"))
            or request.headers.get("x-sieve") != "1"
        ):
            return error(403, "Invalid request origin or missing X-Sieve header.")
        length = request.headers.get(
            "content-length", "0" if request.method == "DELETE" else ""
        )
        if not length.isdigit() or int(length) > 101 * 1024 * 1024:
            return error(413, "Missing length or request too large.")
    res = await call_next(request)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Frame-Options"] = "DENY"
    return res


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    e = exc.errors()[0]
    return error(422, f"{e['loc'][-1]}: {e['msg']}")


@app.exception_handler(HTTPException)
async def http(request, exc):
    return error(exc.status_code, exc.detail)


@app.exception_handler(Exception)
async def unexpected(request, exc):
    return error(500, "Unable to complete the request.")


for module in [
    dependencies,
    firewall,
    scanner,
    chat,
    memories,
    auth,
    processing,
    library,
    operations,
]:
    app.include_router(module.router, prefix="/api/v1")
