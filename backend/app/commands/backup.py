"""Windows current-user protected, repeatable-read export of public table data."""

import ctypes as c
import io
import zipfile

from sqlalchemy import inspect

from app.db import ROOT, engine, now


class Blob(c.Structure):
    _fields_ = [("size", c.c_ulong), ("ptr", c.c_void_p)]

    def __init__(self, data=b""):
        self.buf = c.create_string_buffer(data)
        super().__init__(len(data), c.addressof(self.buf))

    def bytes(self):
        try:
            return c.string_at(self.ptr, self.size)
        finally:
            c.windll.kernel32.LocalFree(c.c_void_p(self.ptr))


def protect(data, decode=False):
    src, out = Blob(data), Blob()
    fn = (
        c.windll.crypt32.CryptUnprotectData
        if decode
        else c.windll.crypt32.CryptProtectData
    )
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(out)):
        raise c.WinError()
    return out.bytes()


if __name__ == "__main__":
    buf = io.BytesIO()
    with (
        engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn,
        zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z,
    ):
        with conn.connection.cursor() as cur:
            for table in inspect(conn).get_table_names(schema="public"):
                ident = engine.dialect.identifier_preparer.quote_identifier(table)
                with (
                    cur.copy(f"COPY public.{ident} TO STDOUT WITH CSV HEADER") as rows,
                    z.open(table + ".csv", "w") as dest,
                ):
                    for row in rows:
                        dest.write(row)
    path = ROOT / ".local" / now().strftime("backup-%Y%m%d-%H%M%S.dpapi")
    with path.open("xb") as f:
        f.write(protect(buf.getvalue()))
    assert protect(path.read_bytes(), True) == buf.getvalue()
    print(path.name, "verified")
