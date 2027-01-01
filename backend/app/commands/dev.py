"""Local dev services. Track only processes started here, including creation time."""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import psutil
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.db import ROOT, engine

local = ROOT / ".local"
local.mkdir(exist_ok=True)
state = local / "managed.json"
managed = json.loads(state.read_text()) if state.exists() else {}
data = Path(os.getenv("SIEVE_PGDATA", local / "data")).resolve()
ctl = Path(
    os.getenv(
        "SIEVE_PG_CTL",
        local / "node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe",
    )
)
api = "http://127.0.0.1:8000"
web = "http://localhost:5173"
action = sys.argv[1]
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def remember():
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps(managed))
    tmp.replace(state)


def ours(name):
    if name not in managed:
        return
    pid, created = managed[name]
    try:
        proc = psutil.Process(pid)
        if proc.create_time() == created:
            return proc
    except psutil.Error:
        pass


def exists(url):
    try:
        with urlopen(url, timeout=3) as res:
            if url == web:
                return b"/src/main.tsx" in res.read()
            if url.endswith("openapi.json"):
                info = json.load(res)["info"]
                return info["title"] == "SieveShodha" and info["version"] == "6.0"
            return all(json.load(res).values())
    except Exception:
        return False


def worker(module="app.worker"):
    for p in psutil.process_iter(["cmdline", "name"]):
        try:
            if (
                (p.info["name"] or "").lower().startswith("python")
                and (p.info["cmdline"] or [])[1:] == ["-m", module]
                and Path(p.cwd()).resolve() == ROOT / "backend"
            ):
                return True
        except psutil.Error:
            pass
    return False


def scanner_ready():
    if not worker("app.scanner_worker"):
        return False
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM scanner_workers WHERE heartbeat > now() - interval '40 seconds')"
            )
        ).scalar()


def ensure(name, ready, args, cwd):
    if ready():
        print(name, "already running")
        return True
    if action != "start":
        print(name, "unavailable")
        return False
    if name in ("api", "frontend"):
        host, port = ("127.0.0.1", 8000) if name == "api" else ("localhost", 5173)
        try:
            with socket.create_connection((host, port), timeout=1):
                pass
        except OSError:
            pass
        else:
            for _ in range(8):
                time.sleep(0.5)
                if ready():
                    print(name, "already running")
                    return True
            raise SystemExit(
                f"Port {port} is occupied but the expected service is unavailable."
            )
    if not ours(name):
        with (local / (name + "-dev.log")).open("ab") as log:
            child = subprocess.Popen(
                args,
                cwd=cwd,
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
                start_new_session=os.name != "nt",
            )
        managed[name] = [child.pid, psutil.Process(child.pid).create_time()]
        remember()
    for _ in range(50):
        time.sleep(0.4)
        if ready():
            print(name, "ready")
            return True
        if not ours(name):
            break
    raise SystemExit(name + " startup failed. Inspect .local/" + name + "-dev.log")


def database():
    with engine.connect() as conn:
        return conn.execute(text("select version_num from alembic_version")).scalar()


def main():
    if action == "stop":
        for name in ("frontend", "scanner", "memory", "worker", "api", "ollama"):
            p = ours(name)
            if p:
                children = p.children(recursive=True)
                for child in reversed(children):
                    if child.name().lower() == "conhost.exe":
                        continue
                    try:
                        child.terminate()
                    except psutil.NoSuchProcess:
                        pass
                if p.is_running():
                    p.terminate()
                psutil.wait_procs([p, *children], timeout=5)
                print("Stopped managed", name)
            managed.pop(name, None)
        if (
            ours("postgres")
            and managed.get("cluster") == str(data)
            and (data / "postmaster.pid").read_text().splitlines()[0]
            == str(managed["postgres"][0])
        ):
            subprocess.run([ctl, "-D", data, "stop", "-m", "fast"], check=True)
            managed.pop("postgres")
        remember()
        return
    try:
        rev = database()
    except Exception:
        if (
            action != "start"
            or engine.url.host != "127.0.0.1"
            or not (data / "PG_VERSION").exists()
            or not ctl.exists()
        ):
            raise SystemExit(
                "Start configured PostgreSQL, check credentials and apply migrations."
            )
        if (
            subprocess.run([ctl, "-D", data, "status"], capture_output=True).returncode
            == 0
        ):
            raise SystemExit(
                "Cluster already running. Check connection and migrations."
            )
        subprocess.run(
            [
                ctl,
                "-D",
                data,
                "-l",
                local / "pg.log",
                "-o",
                f"-p {int(engine.url.port or 5432)} -h 127.0.0.1",
                "start",
            ],
            check=True,
        )
        pid = int((data / "postmaster.pid").read_text().splitlines()[0])
        managed.update(
            postgres=[pid, psutil.Process(pid).create_time()], cluster=str(data)
        )
        remember()
        rev = database()
    if rev != ScriptDirectory.from_config(Config("alembic.ini")).get_current_head():
        raise SystemExit(
            "Back up, run alembic upgrade head and backfill_documents first."
        )
    print("Database ready at revision", rev)
    if (
        not shutil.which("node")
        or not (ROOT / "frontend/node_modules/vite/bin/vite.js").exists()
    ):
        raise SystemExit("Install Node and run npm ci in frontend.")
    from app.services.embeddings import CACHE

    print(
        "Model cached"
        if (CACHE / "model.safetensors").exists()
        else "Model unavailable. Run setup-embeddings.sh"
    )
    checks = [
        ensure(
            "scanner",
            scanner_ready,
            [sys.executable, "-m", "app.scanner_worker"],
            ROOT / "backend",
        ),
        ensure(
            "memory",
            lambda: worker("app.memory_worker"),
            [sys.executable, "-m", "app.memory_worker"],
            ROOT / "backend",
        ),
        ensure(
            "api",
            lambda: exists(api + "/api/v1/health") and exists(api + "/openapi.json"),
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--no-proxy-headers",
                "--no-access-log",
            ],
            ROOT / "backend",
        ),
        ensure(
            "worker", worker, [sys.executable, "-m", "app.worker"], ROOT / "backend"
        ),
        ensure(
            "frontend",
            lambda: exists(web),
            [shutil.which("node"), "node_modules/vite/bin/vite.js"],
            ROOT / "frontend",
        ),
    ]
    with engine.connect() as conn:
        print(
            "Scanner heartbeat",
            conn.execute(text("SELECT max(heartbeat) FROM scanner_workers")).scalar(),
        )
        print(
            "pgvector",
            conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            ).scalar(),
        )
        print(
            "Embedding worker status",
            conn.execute(
                text(
                    "SELECT status FROM embedding_models WHERE heartbeat>now()-interval '90 seconds' ORDER BY heartbeat DESC LIMIT 1"
                )
            ).scalar()
            or "Starting or offline",
        )
    try:
        from app.chat import config
        from app.db import Session
        from app.services.llm import URL, Ollama

        with Session() as session:
            c, _ = config(session)
        llm = Ollama(c)
        info = asyncio.run(llm.info())
        runtime = local / "ollama" / "ollama.exe"
        if (
            action == "start"
            and not info["online"]
            and runtime.is_file()
            and URL == "http://127.0.0.1:11434"
        ):
            os.environ.update(OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1")
            try:
                ensure(
                    "ollama",
                    lambda: asyncio.run(llm.info())["online"],
                    [str(runtime), "serve"],
                    local,
                )
            except SystemExit:
                print("Could not start local Ollama.")
            info = asyncio.run(llm.info())
        print(
            "Ollama online:", info["online"], "Model:", c.model, "ready:", info["ready"]
        )
        print(
            "RAG dependencies ready:",
            all(checks) and info["ready"] and (CACHE / "model.safetensors").exists(),
        )
    except Exception:
        print("AI Workspace unavailable. Check local model and configuration.")
    print(web, api, api + "/docs")
    if not all(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(
            "Local service failure ("
            + type(e).__name__
            + "). Check local configuration and logs."
        )
