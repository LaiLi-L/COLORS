"""Launch from another directory with spaces, no downloads or real Studio."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
POSIX = pytest.mark.skipif(WINDOWS, reason="Run POSIX wrappers on Linux or macOS")
WIN = pytest.mark.skipif(
    not WINDOWS, reason="Run PowerShell and CMD wrappers on Windows"
)


@pytest.fixture
def checkout(tmp_path):
    project = tmp_path / "COLORS source"
    (project / "scripts").mkdir(parents=True)
    for name in (
        "setup.ps1",
        "setup.sh",
        "studio.sh",
        "Start COLORS Studio.cmd",
        "scripts/headless.sh",
    ):
        shutil.copyfile(ROOT / name, project / name)
    package = project / "colors"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf8")
    (package / "world.py").write_text("class World: pass\n", encoding="utf8")
    (package / "__main__.py").write_text(
        "import json,os,sys\nfrom pathlib import Path\n"
        "keys=['MUJOCO_GL','EGL_PLATFORM','COLORS_MATCHED_DATA','UV_PROJECT_ENVIRONMENT']\n"
        "Path('calls.log').write_text(json.dumps(dict(args=sys.argv[1:],python=sys.executable,"
        "settings={k:os.environ.get(k) for k in keys})),encoding='utf8')\n",
        encoding="utf8",
    )
    tools = project / "test tools"
    tools.mkdir()
    if WINDOWS:
        (tools / "uv.cmd").write_text(
            "@echo off\necho %* > sync.log\necho %UV_PROJECT_ENVIRONMENT% > env.log\nexit /b 0\n",
            encoding="ascii",
        )
    else:
        (tools / "uv").write_text(
            '#!/bin/sh\nprintf "%s\\n" "$*" >sync.log\nprintf "%s\\n" "$UV_PROJECT_ENVIRONMENT" >env.log\n',
            encoding="ascii",
        )
        (tools / "uv").chmod(0o755)
    return project


def interpreter(root, name):
    env = root / name
    if WINDOWS:
        subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip", str(env)],
            check=True,
            timeout=60,
        )
        return env / "Scripts/python.exe"
    binary = env / "bin/python"
    binary.parent.mkdir(parents=True)
    binary.symlink_to(sys.executable)
    (env / "pyvenv.cfg").write_text(
        f"home = {Path(sys.executable).parent}\n", encoding="utf8"
    )
    return binary


def launch(root, script, *args, fail=False, **overrides):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(
            ("UV_", "COLORS_", "PYTHONPATH", "PYTHONHOME", "WSL_", "EGL_", "MUJOCO_")
        )
    }
    env.update(
        PATH=str(root / "test tools") + os.pathsep + os.environ["PATH"],
        PYTHONDONTWRITEBYTECODE="1",
        UV_OFFLINE="1",
        **overrides,
    )
    if script.endswith(".ps1"):
        shell = shutil.which("pwsh") or shutil.which("powershell")
        cmd = [shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)]
    elif script.endswith(".cmd"):
        # Keep cmd's outer quote stripping away from paths containing spaces.
        cmd = ["cmd.exe", "/d", "/c", "call", str(root / script)]
    else:
        cmd = ["sh", str(root / script)]
    result = subprocess.run(
        [*cmd, *args],
        cwd=root.parent,
        env=env,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        text=True,
        errors="replace",
        timeout=45,
    )
    assert (result.returncode != 0) == fail, (result.stdout, result.stderr)
    if fail:
        assert not (root / "sync.log").exists()
        return result.stderr
    return json.loads((root / "calls.log").read_text(encoding="utf8"))


@pytest.mark.parametrize(
    "mode,extra",
    [("base", ""), ("data-only", "--extra data"), ("sim", "--extra sim --extra test")],
)
def test_shared_drive_selects_native_environment(checkout, mode, extra):
    if WINDOWS:
        native = ".venv-windows"
        foreign = checkout / ".venv/bin/python"
        script = "setup.ps1"
        flags = {"base": ["-BaseOnly"], "data-only": ["-DataOnly"], "sim": []}[mode]
    else:
        native = ".venv-macos" if sys.platform == "darwin" else ".venv-linux"
        foreign = checkout / ".venv/Scripts/python.exe"
        script = "setup.sh"
        flags = ["--" + mode]
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"untouched")
    exe = interpreter(checkout, native)
    result = launch(checkout, script, *flags)
    assert Path(result["python"]) == exe
    expected = ["doctor"] + ([] if mode == "base" else ["--data"])
    if WINDOWS and mode == "sim":
        expected.append("--prepare-windows")
    assert result["args"] == expected
    assert (checkout / "env.log").read_text().strip() == native
    py = "%d.%d" % sys.version_info[:2]
    assert (
        checkout / "sync.log"
    ).read_text().strip() == f"sync --frozen --inexact --python {py} {extra}".strip()
    assert foreign.read_bytes() == b"untouched"


def test_setup_refuses_foreign_or_wrong_python_before_sync(checkout):
    (checkout / "other project").mkdir()
    script = "setup.ps1" if WINDOWS else "setup.sh"
    err = launch(checkout, script, fail=True, UV_PROJECT_ENVIRONMENT="other project")
    assert "UV_PROJECT_ENVIRONMENT" in err
    interpreter(checkout, ".venv")
    different = "3.11" if sys.version_info[:2] != (3, 11) else "3.12"
    err = launch(
        checkout, script, "-Python" if WINDOWS else "--python", different, fail=True
    )
    assert "already uses Python" in err


def test_studio_argument_and_directory_resolution(checkout):
    native = (
        ".venv-windows"
        if WINDOWS
        else ".venv-macos"
        if sys.platform == "darwin"
        else ".venv-linux"
    )
    exe = interpreter(checkout, native)
    (checkout / "data").mkdir()
    (checkout / "data/matched-index.json").write_text("{}")
    script = "Start COLORS Studio.cmd" if WINDOWS else "studio.sh"
    result = launch(checkout, script, "--out", "two words")
    assert result["args"] == ["studio", "--open", "--out", "two words"]
    assert Path(result["python"]) == exe
    assert Path(result["settings"]["COLORS_MATCHED_DATA"]) == checkout / "data"
    override = launch(
        checkout,
        script,
        "--help",
        COLORS_PYTHON=sys.executable,
        UV_PROJECT_ENVIRONMENT="missing",
        COLORS_MATCHED_DATA="my recordings",
    )
    assert Path(override["python"]) == Path(sys.executable)
    assert override["settings"]["COLORS_MATCHED_DATA"] == "my recordings"
    assert not (checkout / "sync.log").exists()


@POSIX
def test_wsl_fresh_environment_selects_linux_first(checkout):
    if sys.platform != "linux":
        pytest.skip("WSL is Linux")
    # A successful sync must materialize the interpreter. The stub does not.
    env = {
        **os.environ,
        "WSL_DISTRO_NAME": "Ubuntu",
        "UV_PROJECT_ENVIRONMENT": "",
        "PATH": str(checkout / "test tools") + os.pathsep + os.environ["PATH"],
    }
    result = subprocess.run(
        ["sh", str(checkout / "setup.sh"), "--headless"],
        cwd=checkout.parent,
        env=env,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert (checkout / "env.log").read_text().strip() == ".venv-linux"
    args = (checkout / "sync.log").read_text()
    assert (
        "--extra sim" in args
        and "--no-install-package pynput --no-install-package evdev" in args
    )


@POSIX
def test_posix_legacy_paths_and_backend_overrides(checkout):
    exe = interpreter(checkout, ".venv")
    script = "scripts/headless.sh"
    base = launch(checkout, script, "doctor", "--data", WSL_DISTRO_NAME="Ubuntu")
    assert Path(base["python"]) == exe and base["args"] == ["doctor", "--data"]
    if sys.platform == "linux":
        assert base["settings"]["MUJOCO_GL"] == "egl"
        assert base["settings"]["EGL_PLATFORM"] == "surfaceless"
    else:
        assert base["settings"]["MUJOCO_GL"] is None
    other = interpreter(checkout, "custom venv")
    override = launch(
        checkout,
        script,
        "doctor",
        "--sim",
        MUJOCO_GL="osmesa",
        UV_PROJECT_ENVIRONMENT="custom venv",
    )
    assert Path(override["python"]) == other
    assert override["settings"]["MUJOCO_GL"] == "osmesa"
    assert override["settings"]["EGL_PLATFORM"] is None


@WIN
def test_default_windows_install_and_launcher_share_interpreter(checkout):
    exe = interpreter(checkout, ".venv")
    assert Path(launch(checkout, "setup.ps1", "-BaseOnly")["python"]) == exe
    assert Path(launch(checkout, "Start COLORS Studio.cmd", "--help")["python"]) == exe
