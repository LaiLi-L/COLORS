#!/bin/sh
# Source installation and interpreter selection for the POSIX launchers.
set -eu
CDPATH=
cd -P "$(dirname "$0")"
fail() { printf 'COLORS: %s\n' "$*" >&2; exit 1; }
usage() {
    printf '%s\n' \
        'Usage: sh setup.sh [--base | --data-only | --sim | --headless] [--python 3.11]' \
        'Default: install the simulator and tests with uv using the frozen lock.' \
        'Use --headless on Linux without desktop input devices.' \
        'UV_PROJECT_ENVIRONMENT selects the installation directory.' \
        'COLORS_PYTHON selects an existing interpreter for studio.sh and scripts/headless.sh.'
}

system=$(uname -s)
case "$system" in
    Linux) native=.venv-linux ;;
    Darwin) native=.venv-macos ;;
    *) native=.venv-posix ;;
esac
envdir=${UV_PROJECT_ENVIRONMENT:-}
if [ -z "$envdir" ]; then
    # Reuse a native checkout. A new WSL checkout on a Windows drive
    # gets a Linux-specific directory even when Windows has not run yet.
    envdir=.venv
    if [ -d "$native" ] || [ -d .venv/Scripts ]; then
        envdir=$native
    elif [ ! -x .venv/bin/python ] && {
        [ -n "${WSL_DISTRO_NAME:-}${WSL_INTEROP:-}" ] ||
        { [ "$system" = Linux ] && grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null; }
    }; then
        envdir=$native
    fi
fi
python=$envdir/bin/python
export PYTHONUTF8=1

# Both launchers use this branch. It never installs, activates or changes a venv.
if [ "${1:-}" = --run ]; then
    shift
    python=${COLORS_PYTHON:-$python}
    command -v "$python" >/dev/null 2>&1 || fail "Python unavailable at $python. Run sh setup.sh or set COLORS_PYTHON to a POSIX interpreter."
    exec "$python" -m colors "$@"
fi

mode=
requested=
while [ "$#" -gt 0 ]; do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --python)
            [ "$#" -ge 2 ] || fail "Provide a Python version such as 3.11."
            requested=$2
            shift ;;
        --base|--data-only|--sim|--headless)
            [ -z "$mode" ] || fail "Choose one installation mode."
            mode=$1 ;;
        *) usage >&2; fail "Unknown option $1" ;;
    esac
    shift
done
mode=${mode:---sim}
if [ "$mode" = --headless ] && [ "$system" != Linux ]; then
    fail "Use --headless on Linux or WSL. Use --sim for a desktop installation."
fi
case "$requested" in
    ''|3.1[0-9]) ;;
    *) fail "Use a Python minor version, for example --python 3.11." ;;
esac
if [ -e "$envdir" ] || [ -L "$envdir" ]; then
    [ -f "$envdir/pyvenv.cfg" ] && [ -x "$python" ] && [ ! -d "$envdir/Scripts" ] ||
        fail "$envdir is not a usable POSIX virtual environment. Choose a new UV_PROJECT_ENVIRONMENT."
    current=$("$python" -c 'import sys; print("%d.%d" % sys.version_info[:2])') ||
        fail "Cannot run $python. Choose a new UV_PROJECT_ENVIRONMENT."
    [ -z "$requested" ] || [ "$requested" = "$current" ] ||
        fail "$envdir already uses Python $current. Choose a new UV_PROJECT_ENVIRONMENT for Python $requested."
    requested=$current
fi
requested=${requested:-3.11}
case "$requested" in
    3.10|3.11|3.12) ;;
    3.1[3-9]) [ "$mode" = --base ] || fail "Choose Python 3.10 to 3.12 for the pinned NumPy." ;;
    *) fail "Python 3.10 or later is required." ;;
esac
command -v uv >/dev/null 2>&1 || fail "Install uv or use the pip instructions in docs/installation.md."
export UV_PROJECT_ENVIRONMENT="$envdir"
set -- sync --frozen --inexact --python "$requested"
case "$mode" in
    --data-only) set -- "$@" --extra data ;;
    --sim|--headless) set -- "$@" --extra sim --extra test ;;
esac
if [ "$mode" = --headless ]; then
    set -- "$@" --no-install-package pynput --no-install-package evdev
fi
printf 'COLORS   %s   Python %s   %s\n' "$envdir" "$requested" "$mode"
uv "$@"
case "$mode" in
    --base) "$python" -m colors doctor ;;
    --data-only) "$python" -m colors doctor --data ;;
    --sim|--headless)
        "$python" -m colors doctor --data
        "$python" -c 'from colors.world import World'
        if [ "$mode" = --headless ]; then
            printf '%s\n' "Test the renderer with sh scripts/headless.sh doctor --sim"
        else
            printf 'Test the renderer with "%s" -m colors doctor --sim\n' "$python"
        fi ;;
esac
