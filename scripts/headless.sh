#!/bin/sh
# Use this script with sh from a source checkout. Pick a separate venv on shared drives.
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")/.." && pwd)
cd "$root"
python=${COLORS_PYTHON:-.venv/bin/python}
if ! command -v "$python" >/dev/null 2>&1
then
    printf '%s\n' "Python unavailable at $python. Set COLORS_PYTHON to the Linux interpreter in your sim environment." >&2
    exit 1
fi
export MUJOCO_GL=${MUJOCO_GL:-egl} EGL_PLATFORM=${EGL_PLATFORM:-surfaceless}
export LIBGL_ALWAYS_SOFTWARE=${LIBGL_ALWAYS_SOFTWARE:-1}
export LP_NUM_THREADS=${LP_NUM_THREADS:-1}
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export PYTHONUTF8=1
exec "$python" -m colors "$@"
