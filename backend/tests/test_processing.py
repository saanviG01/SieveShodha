from test_api import account, upload
from test_api import migrate as migrate  # Register the autouse fixture for standalone runs.
import io, uuid, hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from docx import Document as Word
from pypdf import PdfWriter
from pypdf.generic import NameObject, DecodedStreamObject, DictionaryObject
from app.services.extraction import extract, Invalid
from app.services.chunking import chunks
from app.worker import claim, work
from app.storage import storage
from app.db import Session, Job, Version, Document, now
from app.commands.backfill_documents import backfill
from app.services.policy import Limits

opts = Limits().model_dump()


def test_formats():
    f = io.BytesIO()
    d = Word()
    d.core_properties.author = "Author"
    d.add_heading("Heading", 1)
    d.add_paragraph("日本語", style="List Bullet")
    d.add_table(1, 1).cell(0, 0).text = "Table"
    d.save(f)
    r = extract(f.getvalue(), "docx", opts)
    assert r["normalized"] == "Heading\n\n日本語\n\nTable"
    assert r["info"]["properties"]["author"] == "Author"
    assert r["sections"][-1]["heading"] == "Heading"
    f = io.BytesIO()
    w = PdfWriter()
    p = w.add_blank_page(100, 100)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 50 Td (Hello) Tj ET")
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    p[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    p[NameObject("/Contents")] = stream
    w.add_blank_page(100, 100)
    w.write(f)
    r = extract(f.getvalue(), "pdf", opts)
    assert (
        r["normalized"] == "Hello" and r["info"]["pages"] == 2 and r["info"]["warnings"]
    )
    with pytest.raises(Invalid):
        extract(f.getvalue(), "pdf", dict(opts, pages=1))


@pytest.mark.parametrize("data", [b"", b"\xff\xff", b"\x00binary"])
def test_invalid_text(data):
    with pytest.raises(Invalid):
        extract(data, "txt", opts)


def test_chunks():
    r = extract(
        ("e\u0301  hello\r\n\r\n\r\n" + "word " * 10000).encode("utf-8-sig"),
        "txt",
        opts,
    )
    value = r["normalized"]
    assert value.startswith("é hello\n\nword") and r["raw"].startswith("e\u0301")
    rows = list(chunks(value, r["sections"]))
    assert rows == list(chunks(value, r["sections"]))
    assert rows[0]["tokens"] == 500 and rows[1]["start"] == rows[0]["end"] - 374
    for row in rows:
        assert row["body"] == value[row["start"] : row["end"]]
        assert row["sha256"] == hashlib.sha256(row["body"].encode()).hexdigest()
    with pytest.raises(Invalid):
        list(chunks(value, r["sections"], 1, 1))


def process(v):
    lease = claim(v)
    assert lease
    work(*lease)
    with Session() as s:
        j = s.get(Job, lease[0])
        assert j.status == "Completed", j.error
    return lease[0]


def test_workflow():
    c, _ = account()
    other, _ = account()
    source = c.post("sources", json={"name": "Original"}).json()["id"]
    d = upload(c, source=source).json()
    path = "documents/" + d["id"]
    v = d["current"]["id"]
    assert d["current"]["number"] == 1 and d["current"]["processing"] == "Queued"
    assert upload(c).status_code == 409
    assert upload(other).status_code == 201
    jid = process(v)
    for endpoint in [
        "/content",
        "/chunks",
        "/versions",
        "/versions/" + v,
        "/provenance",
        "/integrity",
        "/processing-history",
    ]:
        assert other.get(path + endpoint).status_code == 404
    job = "processing/jobs/" + jid
    assert other.get(job).status_code == 404
    assert c.get(job + "/events").json()["total"] >= 4
    assert c.get(path + "/content?q=ell").json()["hit"] == 1
    assert c.get(path + "/chunks").json()["items"][0]["body"] == "Hello"
    assert c.get("dashboard/processing").json()["words"] == 1
    assert c.get(path + "/metadata").json()["characters"] == 5
    c.patch("sources/" + source, json={"name": "Edited"})
    assert (
        c.get(path + "/provenance").json()["provenance"]["source"]["name"] == "Original"
    )
    d2 = upload(c, data=b"Hello  ").json()
    process(d2["current"]["id"])
    assert c.get(path + "/duplicates").json()["total"] == 1
    assert c.get("documents?duplicate=true").json()["total"] == 2
    assert c.get(path + "/versions/" + d2["current"]["id"]).status_code == 404
    new = c.post(
        path + "/versions", files={"file": ("revision.txt", b"Changed", "text/plain")}
    ).json()
    process(new["id"])
    assert (
        c.get(path + "/versions/compare?left=" + v + "&right=" + new["id"]).json()[
            "rows"
        ][0]["kind"]
        == "replace"
    )
    assert c.get(path + "/versions/" + v + "/download").content == b"Hello"
    restored = c.post(path + "/versions/" + v + "/restore").json()
    assert restored["number"] == 3 and restored["review"] == "Pending"
    assert c.get(path + "/versions").json()["total"] == 3
    assert c.get("notifications").json()[0]["document"] == d["id"]
    assert "Document version restored" in c.get("audit-logs?export=true").text
    with Session() as s:
        files = [
            storage.path(r.storage_key)
            for r in s.query(Version)
            .filter_by(document=d["id"])
            .order_by(Version.number)
        ]
    assert c.post(path + "/integrity/verify").json()["result"] == "Match"
    files[-1].write_bytes(b"Changed")
    assert c.post(path + "/integrity/verify").json()["result"] == "Mismatch"
    files[-1].unlink()
    assert c.post(path + "/integrity/verify").json()["result"] == "File Missing"
    assert c.delete(path).is_success
    assert all(not f.exists() for f in files)


def test_recovery():
    c, _ = account()
    d = upload(c).json()
    v = d["current"]["id"]
    path = "documents/" + d["id"]
    with ThreadPoolExecutor(2) as pool:
        leases = list(pool.map(claim, [v, v]))
    assert leases.count(None) == 1
    token = next(i for i in leases if i)
    with Session.begin() as s:
        s.get(Job, token[0]).heartbeat = now() - timedelta(minutes=2)
    assert not claim(v)
    with Session.begin() as s:
        j = s.get(Job, token[0])
        assert j.status == "Queued"
        j.due = now()
    process(v)
    j = c.post(path + "/reprocess").json()
    assert (
        c.post("processing/jobs/" + j["id"] + "/cancel").json()["status"] == "Cancelled"
    )
    assert c.post("processing/jobs/" + j["id"] + "/retry").is_success
    with Session() as s:
        storage.path(s.get(Version, v).storage_key).write_bytes(b"different")
    work(*claim(v))
    assert c.get(path).json()["current"]["processing"] == "Failed"
    assert c.get(path + "/content").json()["text"] == "Hello"


def test_old():
    c, _ = account()
    owner = c.get("auth/me").json()["id"]
    key = str(uuid.uuid4())
    storage.put(key, b"old")
    with Session.begin() as s:
        s.add(
            Document(
                id=key,
                filename="old.txt",
                owner=owner,
                size=3,
                kind="txt",
                status="Approved",
            )
        )
    backfill()
    assert backfill() == 0
    assert c.get("documents/" + key).json()["current"]["review"] == "Approved"
    assert c.get("settings/processing").status_code == 403
    admin, _ = account(True)
    assert admin.put("settings/processing", json={"overlap": 500}).status_code == 422
    assert admin.get("documents/" + key + "/versions").is_success

    def add(i):
        return c.post(
            "documents/" + key + "/versions",
            files={"file": ("new.txt", str(i).encode(), "text/plain")},
        ).json()["number"]

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(add, [1, 2])) == [2, 3]


def test_worker_formats_and_retries():
    from app.storage import MIME

    c, _ = account()

    def submit(data, kind, state):
        r = upload(c, "sample." + kind, data, MIME[kind])
        assert r.is_success
        d = r.json()
        v = d["current"]["id"]
        work(*claim(v))
        result = c.get("documents/" + d["id"] + "/metadata").json()
        assert result["processing"] == state
        return result

    f = io.BytesIO()
    d = Word()
    d.add_paragraph("First paragraph")
    d.save(f)
    assert submit(f.getvalue(), "docx", "Completed")["words"] == 2
    f = io.BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(100, 100)
    pdf.write(f)
    r = submit(f.getvalue(), "pdf", "Partially Completed")
    assert r["chunks"] == 0 and "OCR" in r["info"]["warnings"][0]
    page = c.get("documents/" + r["document"] + "/content?number=1").json()
    assert page["text"] == "" and page["page_end"] == 0
    f = io.BytesIO()
    pdf.encrypt(uuid.uuid4().hex)
    pdf.write(f)
    submit(f.getvalue(), "pdf", "Failed")
    submit(b"%PDF-1.5 broken %%EOF", "pdf", "Failed")


def test_running_cancel_and_replay():
    c, _ = account()
    d = upload(c).json()
    v = d["current"]["id"]
    lease = claim(v)
    url = "processing/jobs/" + lease[0]
    assert c.post(url + "/cancel").json()["cancel"]
    work(*lease)
    assert c.get(url).json()["status"] == "Cancelled"
    assert c.post(url + "/retry").is_success
    new = claim(v)
    work(*new)
    work(*new)
    assert c.get("documents/" + d["id"] + "/chunks").json()["total"] == 1


def test_content_owner_and_duplicate_confirm():
    c, _ = account()
    d = upload(c).json()
    v = d["current"]["id"]
    process(v)
    result = upload(c, confirm=True)
    assert result.is_success and result.json()["id"] != d["id"]
    other, _ = account()
    assert other.get("documents?duplicate=true").json()["total"] == 0
    path = "documents/" + d["id"]
    for suffix in [
        "/versions/" + v + "/download",
        "/versions/" + v + "/content",
        "/versions/" + v + "/chunks",
        "/versions/compare?left=" + v + "&right=" + v,
        "/content/download",
        "/sections",
        "/integrity/history",
        "/duplicates",
    ]:
        assert other.get(path + suffix).status_code == 404
    for suffix in ["/integrity/verify", "/versions/" + v + "/restore", "/process"]:
        assert other.post(path + suffix).status_code == 404
    assert c.get(path + "/content/download").content == b"Hello"
    assert c.get(path + "/sections").json()["total"] == 1


def test_worker_process_restart():
    import subprocess
    import sys

    c, _ = account()
    d = upload(c, data=b"Durable job").json()
    v = d["current"]["id"]
    bootstrap = """
from test_server import configure
configure()
import sys
from app.worker import claim,work
job=claim(sys.argv[1])
assert job
"""
    subprocess.run([sys.executable, "-c", bootstrap, v], check=True, timeout=45)
    with Session.begin() as s:
        job = s.query(Job).filter_by(version=v).one()
        assert job.status == "Processing"
        job.heartbeat = now() - timedelta(minutes=2)
    restart = """
from test_server import configure
configure()
import sys,time
from app.worker import claim,work
for _ in range(10):
    token=claim(sys.argv[1])
    if token:
        work(*token)
        break
    time.sleep(1)
else: raise AssertionError("Stale job not recovered")
"""
    subprocess.run([sys.executable, "-c", restart, v], check=True, timeout=60)
    assert c.get("documents/" + d["id"] + "/content").json()["text"] == "Durable job"
    with Session() as s:
        assert s.query(Job).filter_by(version=v).one().attempts == 2
