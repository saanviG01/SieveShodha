#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
py="${SIEVE_PYTHON:-.runtime/Scripts/python.exe}"
[[ -x "$py" ]] || { echo "Set SIEVE_PYTHON to your project interpreter." >&2; exit 1; }
exec "$py" -m app.commands.dev check
