#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
py="${SIEVE_PYTHON:-.runtime/Scripts/python.exe}"
[[ -x "$py" ]] || { echo "Set SIEVE_PYTHON to your project interpreter." >&2; exit 1; }
"$py" -c "import importlib.util as u; assert all(u.find_spec(m) for m in ('torch','sentence_transformers','pgvector','numpy'))" || { echo "Install backend requirements and requirements-ml.txt first."; exit 1; }
exec "$py" -m app.commands.check_embeddings
