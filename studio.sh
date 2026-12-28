#!/bin/sh
set -eu
cd "$(dirname "$0")"
python=${COLORS_PYTHON:-.venv/bin/python}
if ! command -v "$python" >/dev/null 2>&1; then
  echo "Install the simulation extra with uv sync --frozen --python 3.11 --extra sim" >&2
  echo "For the offline editor, open docs/downloads/COLORS-Studio-0.3.0.html." >&2
  exit 1
fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
exec "$python" -m colors studio --open "$@"
