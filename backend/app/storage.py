import io
import os
import zipfile
from pathlib import Path

from defusedxml.ElementTree import fromstring
from fastapi import HTTPException
from pypdf import PdfReader

from .db import ROOT

MIME = {
    "pdf": "application/pdf",
    "txt": "text/plain",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class LocalStorage:
    def __init__(self):
        self.root = Path(os.getenv("UPLOAD_DIR", ROOT / "storage/uploads")).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key):
        import uuid

        return self.root / str(uuid.UUID(key))

    def put(self, key, data):
        with self.path(key).open("xb") as f:
            f.write(data)

    def remove(self, key):
        self.path(key).unlink(missing_ok=True)

    def ready(self):
        return self.root.is_dir() and os.access(self.root, os.W_OK | os.R_OK)


storage = LocalStorage()


def validate(file, config):
    name = file.filename or ""
    kind = name.rsplit(".", 1)[-1].lower()
    if (
        not name
        or "." not in name
        or len(name) > 240
        or any(c in name for c in "/\\:")
        or not name.isprintable()
    ):
        raise HTTPException(400, "Invalid filename.")
    if kind not in config["types"] or file.content_type != MIME.get(kind):
        raise HTTPException(415, "Unsupported file type or MIME type.")
    limit = config["mb"] * 1024**2
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "Document exceeds upload limit.")
    try:
        if not data:
            raise ValueError
        if kind == "txt":
            if data.startswith(b"%PDF-") or any(
                ord(c) < 32 and c not in "\n\r\t\f" for c in data.decode("utf-8-sig")
            ):
                raise ValueError
        elif kind == "pdf":
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
                raise ValueError
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted or "/Root" not in reader.trailer:
                raise ValueError
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if (
                    len(z.infolist()) > 2000
                    or sum(i.file_size for i in z.infolist()) > 64 * 1024**2
                    or any(
                        i.filename.lower().endswith("vbaproject.bin")
                        for i in z.infolist()
                    )
                ):
                    raise ValueError
                types = fromstring(z.read("[Content_Types].xml"))
                if not any(
                    el.get("ContentType") == MIME["docx"] + ".main+xml"
                    and el.get("PartName") == "/word/document.xml"
                    for el in types
                ):
                    raise ValueError
                if not fromstring(z.read("word/document.xml")).tag.endswith(
                    "}document"
                ):
                    raise ValueError
    except Exception:
        raise HTTPException(
            422, "File is empty, damaged or does not match its extension."
        )
    return data, kind, name
