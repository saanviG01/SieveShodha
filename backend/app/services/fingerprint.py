import hashlib
from io import BytesIO


def fingerprint(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 256), b""):
        digest.update(block)
    return digest.hexdigest()


def sha(data):
    return fingerprint(BytesIO(data.encode() if isinstance(data, str) else data))
