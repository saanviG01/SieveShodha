#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../backend"
cli=../.local/ollama/ollama.exe
[[ -x "$cli" ]] || cli=ollama
"$cli" --version && "$cli" list || echo "Check Ollama installation and service"
exec "${SIEVE_PYTHON:-.runtime/Scripts/python.exe}" -m app.commands.check_llm
