"""Offline parsers. All locations use one-based indices and half-open Python offsets."""

import io
import platform
import re
import unicodedata
import zipfile
from importlib.metadata import version
from time import monotonic

from charset_normalizer import from_bytes
from defusedxml.ElementTree import fromstring


class Invalid(ValueError):
    pass


def decode(data):
    encoding = "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    try:
        value = data.decode(encoding)
    except UnicodeError:
        match = from_bytes(data, cp_isolation=["cp1252", "iso8859_1"]).best()
        if not match or match.chaos > 0.1 or len(data) < 8:
            raise Invalid("Unsupported encoding.")
        value, encoding = str(match), match.encoding
    if any(unicodedata.category(c) == "Cc" and c not in "\t\n\r\f" for c in value):
        raise Invalid("Binary text is unsupported.")
    return value, encoding


def normalize(text):
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def txt(data, meta, opts, warnings):
    value, meta["encoding"] = decode(data)
    for line in value.splitlines(keepends=True):
        yield line, None, "line", ""


def pdf(data, meta, opts, warnings):
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise Invalid("Encrypted PDF is unsupported.")
    if len(reader.pages) > opts["pages"]:
        raise Invalid("PDF page limit exceeded.")
    for key in ("Title", "Author", "Subject", "CreationDate", "ModDate", "Producer"):
        meta[key] = str((reader.metadata or {}).get("/" + key, ""))[:2000]
    for i, page in enumerate(reader.pages, 1):
        value = page.extract_text() or ""
        if not value.strip():
            warnings.append(f"Page {i} has no extractable text. OCR may be required.")
        for part in re.split(r"\n\s*\n", value):
            yield part, i, "paragraph", ""


def docx(data, meta, opts, warnings):
    from docx import Document
    from docx.table import Table

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 2000 or sum(i.file_size for i in entries) > 64 * 1024**2:
            raise Invalid("Archive limit exceeded.")
        for entry in entries:
            if entry.filename.lower().endswith(("vbaproject.bin", ".vba")):
                raise Invalid("Macros are unsupported.")
            if entry.filename.endswith((".xml", ".rels")):
                fromstring(archive.read(entry), forbid_dtd=True)
    doc = Document(io.BytesIO(data))
    for k in (
        "author",
        "title",
        "created",
        "modified",
        "subject",
        "language",
        "last_modified_by",
    ):
        meta[k] = str(getattr(doc.core_properties, k) or "")[:2000]
    heading = ""
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                yield "\t".join(c.text for c in row.cells), None, "table", heading
        else:
            style = block.style.name if block.style else ""
            kind = "paragraph"
            if style.startswith(("Heading", "Title")):
                heading = block.text[:500]
                kind = "heading"
            elif style.startswith("List") or block._p.xpath("./w:pPr/w:numPr"):
                kind = "list"
            yield block.text, None, kind, heading


def extract(data, kind, opts):
    start = monotonic()
    engine = {"txt": "Python", "pdf": "pypdf", "docx": "python-docx"}[kind]
    meta, warnings, sections, raw, norm = {}, [], [], [], []
    a = b = pages = 0
    blank = False
    for i, (part, page, typ, heading) in enumerate(
        {"pdf": pdf, "txt": txt, "docx": docx}[kind](data, meta, opts, warnings), 1
    ):
        if i > 50000:
            raise Invalid("Section limit exceeded.")
        part = part.replace("\0", "\ufffd")
        if kind != "txt" and raw:
            raw.append("\n\n")
            a += 2
        raw.append(part)
        value = normalize(part)
        if value and norm:
            sep = "\n\n" if blank or kind != "txt" else "\n"
            norm.append(sep)
            b += len(sep)
        blank = not value
        if value:
            norm.append(value)
        sections.append(
            dict(
                position=i,
                kind=typ,
                page=page,
                heading=heading,
                start=b,
                end=b + len(value),
                raw_start=a,
                raw_end=a + len(part),
            )
        )
        pages = page or pages
        a += len(part)
        b += len(value)
        if max(a, b) > opts["characters"]:
            raise Invalid("Extraction output limit exceeded.")
    if not norm:
        if not pages:
            raise Invalid("No text found.")
        warnings.append("OCR required. No text was extracted.")
    normalized = "".join(norm)
    info = dict(
        format=kind,
        engine=engine,
        engine_version=version(engine) if kind != "txt" else platform.python_version(),
        properties=meta,
        pages=pages or None,
        paragraphs=(normalized.count("\n\n") + 1 if normalized else 0)
        if kind == "txt"
        else len(sections),
        warnings=warnings,
        normalization="NFC-v1",
        seconds=round(monotonic() - start, 4),
    )
    return dict(raw="".join(raw), normalized=normalized, info=info, sections=sections)
