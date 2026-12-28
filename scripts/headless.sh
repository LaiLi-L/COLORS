#!/bin/sh
# Linux and WSL use EGL by default. Preserve explicit renderer choices.
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")/.." && pwd)
cd "$root"
if [ "$(uname -s)" = Linux ]; then
    export MUJOCO_GL=${MUJOCO_GL:-egl}
    if [ "$MUJOCO_GL" = egl ]; then
        export EGL_PLATFORM=${EGL_PLATFORM:-surfaceless}
        export LIBGL_ALWAYS_SOFTWARE=${LIBGL_ALWAYS_SOFTWARE:-1}
        export LP_NUM_THREADS=${LP_NUM_THREADS:-1}
    fi
fi
export OPENBLAS_NUM_THREADS=${OPENBLAS_NUM_THREADS:-1} MKL_NUM_THREADS=${MKL_NUM_THREADS:-1}
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-1} NUMBA_NUM_THREADS=${NUMBA_NUM_THREADS:-1}
exec sh ./setup.sh --run "$@"
