from test_server import configure

configure()
import io
import secrets
import uuid

import pytest
from alembic import command
from alembic.config import Config
from app.auth import attempts
from app.db import Session, User
from app.main import app
from fastapi.testclient import TestClient
from pypdf import PdfWriter


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")


def browser():
    return TestClient(
        app, base_url="http://testserver/api/v1/", headers={"X-Sieve": "1"}
    )


def account(admin=False):
    attempts.clear()
    c = browser()
    auth = dict(email=uuid.uuid4().hex + "@example.org", password=secrets.token_hex(12))
    data = c.post("auth/register", json=dict(name="Test User", **auth))
    assert data.status_code == 201, data.text
    if admin:
        with Session() as s:
            s.get(User, data.json()["id"]).admin = True
            s.commit()
    r = c.post("auth/login", json=auth)
    assert r.status_code == 200, r.text
    return c, auth


def upload(c, name="sample.txt", data=b"Hello", mime="text/plain", **fields):
    return c.post("documents", files={"file": (name, data, mime)}, data=fields)


def test_auth():
    c, auth = account()
    assert c.post("auth/register", json=dict(name="Test", **auth)).status_code == 409
    assert (
        c.post("auth/register", json=dict(name="Test", admin=True, **auth)).status_code
        == 422
    )
    assert (
        c.post("auth/login", json={**auth, "password": "incorrect"}).status_code == 401
    )
    assert c.get("auth/me").json()["admin"] is False
    old = c.cookies.get("refresh")
    assert c.post("auth/refresh").is_success
    assert old != c.cookies.get("refresh")
    assert c.post("auth/logout").is_success
    assert c.get("documents").status_code == 401
    assert c.post("auth/refresh").status_code == 401


def test_protection():
    c, _ = account()
    assert (
        c.post(
            "sources", json={"name": "Docs"}, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert c.get("users").status_code == 403
    assert browser().get("dashboard").status_code == 401
    assert (
        c.put(
            "settings/application", json=dict(mb=5, types=["txt"], registration=True)
        ).status_code
        == 403
    )


def test_library():
    c, _ = account()
    other, _ = account()
    assert c.get("dashboard").json()["total"] == 0
    source = c.post("sources", json={"name": "Engineering"}).json()["id"]
    path = "sources/" + source
    assert c.patch(path, json={"name": "Policy"}).is_success
    assert other.patch(path, json={"name": "Private"}).status_code == 404
    r = upload(c, source=source)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["scan"] == "Not Scanned" and d["status"] == "Pending"
    doc = "documents/" + d["id"]
    assert c.get(doc + "/download").content == b"Hello"
    assert c.get("documents?q=samp").json()["total"] == 1
    assert c.delete(path).status_code == 409
    for endpoint in [doc, doc + "/download"]:
        assert other.get(endpoint).status_code == 404
    assert other.delete(doc).status_code == 404
    assert other.get("dashboard").json()["total"] == 0
    assert c.get("dashboard?days=7").json()["size"] == 5
    assert c.post(doc + "/review", json={"status": "Approved"}).status_code == 403
    admin, _ = account(True)
    assert admin.post(
        doc + "/review", json={"status": "Approved", "comments": "Manual"}
    ).is_success
    assert admin.post(path + "/verify", json={"notes": "Owner confirmed"}).is_success
    assert c.get(doc).json()["reviews"][0]["comments"] == "Manual"
    assert c.get(doc).json()["scan"] == "Not Scanned"
    assert (
        c.patch(doc, json={"title": "New", "source": source}).json()["status"]
        == "Pending"
    )
    assert c.delete(doc).is_success
    assert c.delete(path).is_success
    assert c.get(doc).status_code == 404
    assert "Document deleted" in c.get("audit-logs?export=true").text
    assert "Document deleted" not in other.get("audit-logs?export=true").text
    assert c.get("notifications").json()
    assert c.post("notifications/read").is_success


@pytest.mark.parametrize(
    "name,data,mime,code",
    [
        ("a.txt", b"\0", "text/plain", 422),
        ("a.pdf", b"bad", "application/pdf", 422),
        (
            "a.docx",
            b"bad",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            422,
        ),
        ("a.txt", b"abc", "application/pdf", 415),
        ("../file.txt", b"a", "text/plain", 400),
        ("a.txt", b"a" * (10 * 1024**2 + 1), "text/plain", 413),
    ],
)
def test_invalid(name, data, mime, code):
    c, _ = account()
    assert upload(c, name, data, mime).status_code == code


def test_pdf():
    c, _ = account()
    buf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(buf)
    assert upload(c, "file.pdf", buf.getvalue(), "application/pdf").status_code == 201


def test_preferences():
    c, auth = account()
    data = c.get("settings").json()["personal"]
    data["theme"] = "dark"
    assert c.put("settings", json=data).is_success
    assert c.get("settings").json()["personal"] == data
    assert c.patch("auth/me", json=dict(name="New", email=auth["email"])).is_success
    assert c.post(
        "auth/password",
        json=dict(current=auth["password"], password=secrets.token_hex()),
    ).is_success
    assert c.get("auth/me").status_code == 401


def test_administration():
    c, _ = account(True)
    target, _ = account()
    me = c.get("auth/me").json()["id"]
    uid = target.get("auth/me").json()["id"]
    body = {"admin": False, "active": False}
    assert c.patch("users/" + me, json=body).status_code == 409
    assert c.patch("users/" + uid, json=body).is_success
    assert target.get("auth/me").status_code == 401
    assert c.patch("users/" + uid, json=dict(admin=True, active=True)).is_success
    assert c.get("users?role=admin").json()["total"] >= 2


def test_docx():
    import zipfile

    c, _ = account()
    buf = io.BytesIO()
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "[Content_Types].xml",
            f'<Types><Override PartName="/word/document.xml" ContentType="{mime}.main+xml"/></Types>',
        )
        z.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
        )
    assert upload(c, "doc.docx", buf.getvalue(), mime).is_success


def test_rate_limit():
    attempts.clear()
    c = browser()
    for _ in range(20):
        c.post("auth/login", json={})
    assert c.post("auth/login", json={}).status_code == 429
    attempts.clear()
