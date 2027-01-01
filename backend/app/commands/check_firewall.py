"""Aggregate only. Never emit resource names or account attributes."""

import json

from app.db import Session
from app.firewall import readiness


def check():
    with Session() as s:
        print(json.dumps(readiness(s, True), indent=2))


if __name__ == "__main__":
    check()
