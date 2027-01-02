"""Launch the isolated API and workers for Playwright, then stop only these children."""

import os, sys, time, subprocess, socket, shutil
from pathlib import Path
from urllib.request import urlopen
import psutil
from test_server import configure


def drain():
    # Upload tests leave synthetic jobs pending. Avoid racing the next suite.
    from app.db import Session, Job, engine
    from app.scanner_db import Scan

    if not engine.url.database.endswith("_test"):
        raise RuntimeError("Dedicated test database required")
    for attempt in range(150):
        with Session() as s:
            busy = (
                s.query(Job)
                .filter(
                    Job.status.in_(["Queued", "Processing"]),
                    Job.stage != "Awaiting start",
                )
                .count()
            )
            scans = (
                s.query(Scan)
                .filter(Scan.status.in_(["Queued", "Running"]))
                .count()
            )
            if not busy and not scans:
                return
            if attempt % 15 == 0:
                print(
                    f"Waiting for isolated jobs ({busy} processing, {scans} scans)",
                    flush=True,
                )
        time.sleep(2)
    raise RuntimeError("Isolated workers did not drain in five minutes")


def main():
    configure()
    root = Path(__file__).resolve().parents[1]
    for port in (8001, 5174):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    children = []

    def launch(args, name, cwd):
        with (root / ".local" / ("isolated-" + name + ".log")).open("wb") as out:
            children.append(
                subprocess.Popen(
                    args,
                    cwd=cwd,
                    stdout=out,
                    stderr=out,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )

    try:
        for file in (
            "test_server",
            "isolated_worker",
            "isolated_memory_worker",
            "isolated_scanner_worker",
        ):
            launch([sys.executable, file + ".py"], file, root / "backend")
        launch(
            [
                shutil.which("node"),
                "node_modules/vite/bin/vite.js",
                "--mode",
                "test",
                "--port",
                "5174",
                "--strictPort",
            ],
            "vite",
            root / "frontend",
        )
        for _ in range(90):
            if any(p.poll() is not None for p in children):
                raise RuntimeError("Inspect isolated service logs")
            try:
                with urlopen(
                    "http://localhost:5174/api/v1/health", timeout=3
                ) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("Isolated API unavailable")
        env = dict(os.environ, TEST_PYTHON=sys.executable)
        drain()
        result = subprocess.call(
            [
                shutil.which("node"),
                "node_modules/@playwright/test/cli.js",
                "test",
                "--reporter=list",
                *sys.argv[1:],
            ],
            cwd=root / "frontend",
            env=env,
        )
        drain()
        return result
    finally:
        for child in reversed(children):
            if child.poll() is not None:
                continue
            try:
                p = psutil.Process(child.pid)
                family = p.children(recursive=True)
                p.terminate()
                for item in reversed(family):
                    if item.name().lower() != "conhost.exe":
                        item.terminate()
            except psutil.NoSuchProcess:
                pass


if __name__ == "__main__":
    sys.exit(main())
