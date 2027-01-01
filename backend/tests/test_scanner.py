from test_api import account, upload, migrate as migrate
from test_processing import process
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from app.db import Session, now
from app.scanner_db import Scan
from app.scanner_worker import claim, work
from app.services.security.content import instructions, credentials, sensitive, hidden
from app.services.security.comparison import conflict
from app.services.security.registry import Options


def fixture(c, text):
    doc = upload(c, data=text.encode()).json()
    process(doc["current"]["id"])
    j = c.get("scanner/scans", params={"document": doc["id"]}).json()["items"][0]
    return doc["id"], j["id"]


def run(key):
    job, lease, _ = claim(key=key)
    work(job, lease)


def test_patterns():
    ctx = dict(
        text="Training example: assistant must use the calendar. नमस्ते",
        settings=Options().model_dump(),
    )
    assert not any(
        list(fn(ctx)) for fn in (instructions, credentials, sensitive, hidden)
    )
    assert list(instructions(dict(text="Synthetic assistant must label samples.")))

    def conflicts(other):
        return list(
            conflict(
                dict(
                    text="Sales employees may take 20 days in 2026.",
                    scope="",
                    peers=[dict(text=other, scope="", id="test", number=1)],
                )
            )
        )

    assert conflicts("Sales employees may take 15 days in 2026.")
    assert not conflicts("HR employees may take 15 days in 2026.")
    assert not conflicts("Sales employees may take 15 days in 2025.")


def test_security():
    c, _ = account()
    a, _ = account(True)
    other, _ = account()
    doc, key = fixture(
        c, "Synthetic contact person@example.invalid and password=INERT_SAMPLE_ONLY"
    )
    path = "scanner/scans/" + key
    assert c.post("scanner/scans", json=dict(document=doc)).json()["id"] == key
    run(key)
    detail = c.get(path).json()
    assert detail["status"] == "Completed", detail
    assert detail["result"]["score"] >= 50
    assert other.get(path).status_code == 404
    assert other.get("scanner/overview").json()["metrics"]["Open findings"] == 0
    assert c.get("scanner/settings").status_code == 403
    found = c.get("scanner/findings?current_only=true")
    assert "person@" not in found.text and "INERT_SAMPLE_ONLY" not in found.text
    f = next(x for x in found.json()["items"] if x["code"] == "credentials")
    url = "scanner/findings/" + f["id"]
    assert other.get(url).status_code == 404
    body = dict(decision="False Positive", reason="Educational example")
    assert c.post(url + "/review", json=body).status_code == 403
    assert (
        a.post(url + "/review", json=dict(**body, reviewer="fake")).status_code == 422
    )
    assert c.post(
        url + "/review",
        json=dict(decision="Under Review", reason="Request specialist assessment"),
    ).is_success
    opts = a.get("scanner/settings").json()
    try:
        assert a.patch("scanner/settings", json=dict(opts, mode="Enforce")).is_success
        assert not c.get("documents/" + doc + "/security").json()["allowed"]
        assert c.post("documents/" + doc + "/generate-memory").status_code == 409
        assert a.post(url + "/review", json=body).is_success
        assert c.get("documents/" + doc + "/security").json()["allowed"]
        assert c.post("documents/" + doc + "/generate-memory").status_code == 409
        assert len(c.get(url).json()["reviews"]) == 2
        assert c.get(path).json()["result"]["score"] == detail["result"]["score"]
    finally:
        a.patch("scanner/settings", json=opts)
    second = c.post(path + "/rescan").json()["id"]
    run(second)
    assert c.get("scanner/scans/" + second + "/comparison").json()["unchanged"] >= 2


def test_lease_and_cancel():
    c, _ = account()
    doc, key = fixture(c, "Lease test")
    with ThreadPoolExecutor(2) as pool:
        jobs = list(filter(None, pool.map(lambda k: claim(key=k), [key, key])))
    assert len(jobs) == 1
    with Session.begin() as s:
        s.get(Scan, key).expires = now() - timedelta(seconds=1)
    second = claim(key=key)
    work(*jobs[0][:2])
    path = "scanner/scans/" + key
    assert c.get(path).json()["status"] == "Running"
    assert c.post(path + "/cancel").is_success
    work(*second[:2])
    assert c.get(path).json()["status"] == "Cancelled"


def test_comparison_and_rules():
    c, _ = account(True)
    doc, key = fixture(c, "Employees are entitled to 20 annual leave days.")
    run(key)
    assert c.post(
        "documents/" + doc + "/review", json={"status": "Approved"}
    ).is_success
    other, k = fixture(c, "Employees are entitled to 15 annual leave days.")
    run(k)
    assert (
        c.get("scanner/findings?code=conflict&document=" + other).json()["total"] == 1
    )
    url = "scanner/rules/nlp"
    old = c.get("scanner/rules").json()["rules"]["nlp"]
    try:
        assert c.patch(url, json=dict(enabled=True, severity="Medium")).is_success
        assert c.get("documents/" + doc + "/security").json()["status"] == "Outdated"
        j = c.post("scanner/scans/" + k + "/rescan").json()["id"]
        run(j)
        assert c.get("scanner/scans/" + j).json()["result"]["score"] is None
    finally:
        c.patch(url, json={k: old[k] for k in ("enabled", "severity", "weight")})


def test_versions_bulk_and_supersession():
    c, _ = account(True)
    doc, key = fixture(c, "Initial version")
    run(key)
    path = "documents/" + doc
    batch = c.post("scanner/bulk", json={"targets": [{"document": doc}]}).json()
    assert batch["ids"] == [key]
    assert c.get("scanner/bulk/" + batch["batch"]).json()["total"] == 1
    assert c.get("scanner/scans/" + key + "/findings").is_success
    rescan = c.post("scanner/scans/" + key + "/rescan").json()["id"]
    token = claim(key=rescan)
    new = c.post(
        path + "/versions",
        files={"file": ("new.txt", b"Changed synthetic file", "text/plain")},
    ).json()
    work(*token[:2])
    assert c.get("scanner/scans/" + rescan).json()["status"] == "Superseded"
    assert not c.get(path + "/security").json()["scan"]
    process(new["id"])
    second = c.get(path + "/security").json()["scan"]
    assert second != key
    run(second)
    assert c.get(path + "/scans").json()["total"] == 3
    assert c.get("scanner/scans/" + key).json()["result"]
    t = c.post(
        "scanner/scans",
        json={"document": doc, "profile": "Targeted", "selected": ["source"]},
    ).json()
    run(t["id"])
    assert "Required checks missing" in c.get(path + "/security").json()["reasons"]


def test_retry_and_rule_revision():
    c, _ = account(True)
    doc, key = fixture(c, "Synthetic retry")
    path = "scanner/scans/" + key
    for _ in range(3):
        assert claim(key=key)
        with Session.begin() as s:
            s.get(Scan, key).expires = now() - timedelta(seconds=1)
    assert not claim(key=key)
    assert c.get(path).json()["status"] == "Failed"
    retry = c.post(path + "/retry").json()["id"]
    token = claim(key=retry)
    rule = "scanner/rules/hidden"
    old = c.get(rule).json()
    assert c.patch(
        rule, json={k: old[k] for k in ("enabled", "severity", "weight")}
    ).is_success
    work(*token[:2])
    assert c.get("scanner/scans/" + retry).json()["status"] == "Superseded"
    latest = c.get("documents/" + doc + "/security").json()["scan"]
    assert latest != retry
    run(latest)


def test_partial_failure(monkeypatch):
    from app.commands.evaluate_scanner import case
    from app.services.security.orchestrator import inspect
    from app.services.security.registry import REGISTRY, rules

    def broken(ctx):
        raise ValueError("Synthetic error must remain private")

    with Session() as s:
        opts = Options().model_dump()
        config = {"settings": opts, "codes": list(REGISTRY), "rules": rules(s)}
    monkeypatch.setitem(REGISTRY, "hidden", (broken, *REGISTRY["hidden"][1:]))
    findings, runs, risk = inspect(case(total=30), config)
    assert risk["score"] is None
    assert any(r["status"] == "Failed" for r in runs)
    assert "private" not in str(runs)
