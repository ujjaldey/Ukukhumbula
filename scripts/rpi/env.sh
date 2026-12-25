#!/usr/bin/env bash
# Sourced by Pi-side scripts: resolves the project's Python interpreter and puts
# src/ plus locally installed dependencies (.deps/) on PYTHONPATH.
# Expects ROOT to be set to the project root on the Pi.
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
[[ -x "$PYTHON" ]] || PYTHON="$(command -v python3)"
export PYTHONPATH="$ROOT/src:$ROOT/.deps${PYTHONPATH:+:$PYTHONPATH}"
