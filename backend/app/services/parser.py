"""Child process protocol. No DB connection or storage access required."""

import json
import logging
import sys

from .chunking import chunks
from .extraction import Invalid, extract

logging.disable(logging.CRITICAL)
opts = json.loads(sys.argv[2])
try:
    data = sys.stdin.buffer.read()
    result = extract(data, sys.argv[1], opts)
    print("Normalized", flush=True)
    rows = []
    output = 0
    for i, row in enumerate(
        chunks(
            result["normalized"],
            result["sections"],
            opts["chunk_size"],
            opts["overlap"],
            opts["strategy"],
        ),
        1,
    ):
        output += len(row["body"])
        if i > 20000 or output > 12000000:
            raise Invalid("Chunk output limit exceeded.")
        rows.append(dict(position=i, **row))
    result["chunks"] = rows
except Invalid as e:
    result = {"error": str(e)}
except Exception:
    result = {"error": "Damaged or unsupported document."}
print(json.dumps(result, ensure_ascii=True))
