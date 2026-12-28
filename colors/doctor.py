"""Local checks for the task library, packaged Studio, data I/O and simulator."""

import base64
from importlib.metadata import PackageNotFoundError, distribution, version
import json
import os
from pathlib import Path
import platform
import re
from shutil import which
import subprocess
import sys

from .protocol import require

SIM = (
    "mujoco",
    "robosuite",
    "numpy",
    "scipy",
    "numba",
    "opencv-python",
    "Pillow",
    "h5py",
)
PINNED = {"mujoco": "3.2.3", "robosuite": "1.5.1", "numpy": "1.26.4"}
DATA = ("numpy", "Pillow", "h5py")
ROOT = Path(__file__).parent
STUDIO = (
    "studio.html",
    "studio.css",
    "studio.js",
    "workbench.html",
    "workbench.css",
    "workbench.js",
    "workbench_scene.js",
    "workbench_compare.js",
    "workbench_series.js",
    "workbench_series.css",
    "workbench_tasks.js",
    "workbench_props.js",
    "workbench_sheet.js",
    "workbench_editor.js",
    "mark.svg",
    "fonts/geist-latin.woff2",
    "fonts/OFL.txt",
)
REGISTRY = (
    "core/manifest.jsonl",
    "core/certificate.json",
    "core/eligibility.jsonl",
    "core/measurements.jsonl",
    "core/resolved.json",
    "protocols.json",
    "index.json",
    "matched.json",
    "matched-index.json",
    "demonstrations.json",
    "ranges.json",
)
PROTOCOLS = ("generator-0.3.md", "cubes-colors-0.1.md", "matched-1.0.md")
DATA_RECEIPT = {"rgb": [2, 224, 224, 3], "actions": [2, 7], "hdf5": "gzip", "png": True}


def package_versions():
    result = {}
    for k in ("colors-bench", "PyYAML", *SIM):
        try:
            result[k] = version(k)
        except PackageNotFoundError:
            result[k] = None
    return result


def _asset_checks(root):
    """Check the source tree or unpacked wheel without materializing the full UI."""
    from .catalog import list_suites
    from .props import FORMATS, model_specs

    issues = []

    def complete(base, names):
        ok = True
        for name in sorted(names):
            path = base / name
            if not path.is_file() or not path.stat().st_size:
                ok = False
                issues.append(f"Missing or empty resource: {base.name}/{name}")
        return ok

    # Also catch new modules referenced by the exporter but absent from a wheel.
    # A glob alone would silently skip exactly those files.
    extensions = set(STUDIO)
    extensions.update(
        p.name for p in root.glob("workbench_*") if p.suffix in (".js", ".css")
    )
    if (root / "workbench.py").is_file():
        extensions.update(
            re.findall(
                r"\bworkbench_[\w-]+\.(?:js|css)\b",
                (root / "workbench.py").read_text(encoding="utf8"),
            )
        )
    assets = dict(
        workbench=complete(root, extensions | {"workbench.py"}),
        registry=complete(root / "resources", REGISTRY),
        protocol=complete(root.parent / "protocols", PROTOCOLS),
        props=False,
    )
    if complete(root / "resources", ("props.json",)):
        try:
            props = json.loads(
                (root / "resources" / "props.json").read_text(encoding="utf8")
            )
            specs = model_specs()
            require(
                set(props["models"]) == set(specs),
                "model inventory differs from the simulator",
            )
            require(
                set(props["suites"]) == set(list_suites(series="all")),
                "suite inventory differs from the registry",
            )
            for key, spec in specs.items():
                item = props["models"][key]
                require(
                    item["size_mm"] == spec["size_mm"],
                    f"{key} has the wrong dimensions",
                )
                for fmt in FORMATS:
                    raw = base64.b64decode(item[fmt], validate=True)
                    if fmt == "stl":
                        require(
                            len(raw) > 84
                            and len(raw)
                            == 84 + 50 * int.from_bytes(raw[80:84], "little"),
                            f"invalid {key}.stl",
                        )
                    else:
                        require(
                            raw.startswith(b"ISO-10303-21;")
                            and raw.rstrip().endswith(b"END-ISO-10303-21;"),
                            f"invalid {key}.step",
                        )
            for name, section in props["suites"].items():
                require(
                    section["parts"]
                    and all(
                        part["model"] in specs
                        and part["size_mm"] == specs[part["model"]]["size_mm"]
                        for part in section["parts"]
                    ),
                    f"{name} has missing or incompatible parts",
                )
            assets.update(props=True, prop_models=len(specs))
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            issues.append(f"Invalid resources/props.json: {exc}")
    return assets, issues


def _package_issues(packages, names):
    issues = [f"{k} is missing" for k in names if not packages.get(k)]
    for name in names:
        actual = packages.get(name)
        if not actual:
            continue
        if name in PINNED and actual != PINNED[name]:
            issues.append(f"{name} {actual} differs from the pinned {PINNED[name]}")
        match = re.match(r"^(\d+)\.(\d+)", actual)
        if match:
            pair = tuple(map(int, match.groups()))
            if (name == "h5py" and pair < (3, 10)) or (
                name == "Pillow" and pair < (10, 0)
            ):
                issues.append(f"{name} {actual} is too old for the data extra")
            if name == "opencv-python" and pair >= (4, 12):
                issues.append(
                    f"opencv-python {actual} requires a different NumPy version. Use opencv-python<4.12."
                )
    return issues


def check_data():
    """Exercise packaged extension modules without opening a user's dataset."""
    from io import BytesIO
    import h5py
    import numpy as np
    from PIL import Image

    rgb = np.arange(2 * 224 * 224 * 3, dtype=np.uint8).reshape(2, 224, 224, 3)
    actions = np.linspace(-1, 1, 14, dtype=np.float32).reshape(2, 7)
    stream = BytesIO()
    with h5py.File(stream, "w") as f:
        f.create_dataset("rgb", data=rgb, compression="gzip")
        f.create_dataset("actions", data=actions)
    stream.seek(0)
    with h5py.File(stream, "r") as f:
        require(
            np.array_equal(f["rgb"][...], rgb)
            and np.array_equal(f["actions"][...], actions),
            "HDF5 round trip failed",
        )
    png = BytesIO()
    Image.fromarray(rgb[0]).save(png, format="PNG")
    png.seek(0)
    with Image.open(png) as image:
        require(np.array_equal(np.asarray(image), rgb[0]), "PNG round trip failed")
    return DATA_RECEIPT.copy()


def prepare_windows():
    """Provide robosuite 1.5.1 with the exact DLL in the active MuJoCo wheel."""
    from base64 import urlsafe_b64encode
    from hashlib import sha256
    from tempfile import TemporaryDirectory

    require(platform.system() == "Windows", "DLL preparation is only needed on Windows")
    try:
        mj, rs = distribution("mujoco"), distribution("robosuite")
    except PackageNotFoundError as exc:
        raise ValueError("Install the sim extra first") from exc
    require(
        mj.version == PINNED["mujoco"] and rs.version == PINNED["robosuite"],
        "Install the pinned MuJoCo and robosuite versions before DLL preparation",
    )
    item = next((f for f in mj.files or () if str(f) == "mujoco/mujoco.dll"), None)
    require(
        item and item.hash and item.hash.mode == "sha256",
        "No MuJoCo wheel checksum available",
    )
    source = Path(mj.locate_file(item))
    target = Path(rs.locate_file("robosuite/utils/mujoco.dll"))
    require(
        source.is_file()
        and not source.is_symlink()
        and target.parent.is_dir()
        and target.parent.resolve().is_relative_to(Path(rs.locate_file("")).resolve())
        and not target.is_symlink(),
        "Unexpected MuJoCo or robosuite installation path",
    )
    raw = source.read_bytes()
    encoded = urlsafe_b64encode(sha256(raw).digest()).decode("ascii").rstrip("=")
    require(
        encoded == item.hash.value, "Installed MuJoCo DLL differs from wheel RECORD"
    )
    if target.exists():
        require(
            target.is_file() and target.read_bytes() == raw,
            "Existing robosuite DLL differs. Use a clean simulation environment.",
        )
        return
    with TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / target.name
        stage.write_bytes(raw)
        require(stage.read_bytes() == raw, "DLL copy failed verification")
        # On Windows rename fails if the destination appeared concurrently.
        stage.rename(target)


def check_renderer():
    """Runs in a child. A missing driver cannot terminate the calling CLI."""
    from tempfile import TemporaryDirectory
    from .contrast import quartet
    from .trials import capture
    from .validation import row_for
    from .evaluate import observe
    from .station import HORIZON, digest
    import numpy as np

    task = quartet(("red", "cube", "left"), scope="doctor", seed=43)
    with (
        TemporaryDirectory(prefix="colors-check-") as directory,
        task.make_env() as env,
    ):
        obs = observe(env)
        require(
            set(obs) == {"rgb", "language", "proprio"}
            and obs["rgb"].shape == (224, 224, 3)
            and obs["rgb"].dtype == np.uint8
            and obs["language"] == task.language
            and obs["proprio"].shape == (18,)
            and np.isfinite(obs["proprio"]).all(),
            "Unexpected public observation",
        )
        receipt = capture(
            task,
            Path(directory),
            "scripted",
            expected=digest(obs["rgb"].tolist()),
            environment=env,
        )
        score = row_for(task.record(), Path(directory), "scripted", deep=True)
        require(
            score["strict"] and score["first_correct"] and not score["issues"],
            "Physical check failed. Inspect the renderer and pinned simulator.",
        )
        return dict(
            episode=task.episode_id,
            rgb=list(obs["rgb"].shape),
            proprio=18,
            actions=HORIZON,
            states=HORIZON + 1,
            verified_reset=True,
            strict=score["strict"],
            motion=receipt["physics"],
            arena_bytes=int(env.m.narena),
            peak_arena_bytes=int(env.d.maxuse_arena),
        )


def simulator_issues(packages):
    problems = _package_issues(packages, SIM)
    if (
        platform.system() == "Windows"
        and packages.get("mujoco")
        and packages.get("robosuite")
    ):
        from .archive import file_hash

        try:
            source = Path(distribution("mujoco").locate_file("mujoco/mujoco.dll"))
            target = Path(
                distribution("robosuite").locate_file("robosuite/utils/mujoco.dll")
            )
            ready = (
                source.is_file()
                and target.is_file()
                and file_hash(source) == file_hash(target)
            )
        except (PackageNotFoundError, OSError):
            ready = False
        if not ready:
            problems.append(
                "Missing or mismatched robosuite/utils/mujoco.dll. Run colors-bench doctor --prepare-windows."
            )
    return problems


def _probe(kind, issues):
    name = "Simulator" if kind == "render" else "Data"
    try:
        child = subprocess.run(
            [sys.executable, "-m", "colors.doctor", f"--{kind}-child"],
            capture_output=True,
            encoding="utf8",
            errors="replace",
            timeout=120 if kind == "render" else 30,
            check=False,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        if child.returncode:
            reason = (child.stderr or child.stdout).strip().splitlines()
            issues.append(
                f"{name} probe exited {child.returncode}. "
                + " ".join(reason[-4:])[-700:]
            )
            return None
        report = json.loads(child.stdout.strip().splitlines()[-1])
        if kind == "data":
            require(report == DATA_RECEIPT, "Invalid data I/O receipt")
        else:
            require(
                isinstance(report, dict)
                and report.get("strict") is True
                and report.get("verified_reset") is True
                and report.get("rgb") == [224, 224, 3]
                and report.get("proprio") == 18
                and report.get("actions") == 200
                and report.get("states") == 201
                and type(report.get("arena_bytes")) is int
                and type(report.get("peak_arena_bytes")) is int
                and 0 < report["peak_arena_bytes"] <= report["arena_bytes"]
                and isinstance(report.get("motion"), str)
                and re.fullmatch("[0-9a-f]{64}", report["motion"]),
                "Simulator returned an invalid physical receipt",
            )
        return report
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as exc:
        issues.append(f"{name} probe failed. {exc}")
        return None


def inspect(*, sim=False, data=False):
    from .benchmark import load
    from .generator import sample
    from .studio import document
    from .catalog import list_suites

    versions = package_versions()
    simulator = simulator_issues(versions)
    reading = _package_issues(versions, DATA)
    errors = []
    if versions.get("PyYAML") is None:
        errors.append("PyYAML is missing. Install the base package.")
    if sys.version_info < (3, 10):
        errors.append("Python 3.10 or later is required.")
    try:
        assets, issues = _asset_checks(ROOT)
        errors.extend(issues)
        core = {
            "cubes": len(load("CUBES-COLORS")),
            "tiny": len(load("colors_tiny")),
            "order_eval": len(load("colors_order_language")),
            "program": sample(seed=43).task.episode_id,
            "ui": assets["workbench"] and "const BOOT=" in document(),
            "release_suites": len(list_suites()),
            "matched_suites": len(list_suites(series="matched")),
            "benchmarks": len(list_suites(series="all", category="benchmark")),
            "diagnostics": len(list_suites(series="all", category="diagnostic")),
            **assets,
        }
        if core["workbench"] and not core["ui"]:
            errors.append("Cannot build the generator UI from the installed resources.")
        require(
            core["cubes"] == 20
            and core["tiny"] == 32
            and core["order_eval"] == 72
            and core["release_suites"] == 8
            and core["matched_suites"] == 1,
            "Missing installed resources or wrong suite size",
        )
    except (OSError, ValueError, ImportError, KeyError, TypeError) as e:
        core = {}
        errors.append(str(e))
    core_ok = not errors
    physical = (
        _probe("render", simulator) if sim and not simulator and core_ok else None
    )
    io = _probe("data", reading) if data and not reading and core_ok else None
    if data:
        errors.extend(reading)
    if sim:
        errors.extend(simulator)
    system = platform.system()
    wsl = system == "Linux" and bool(
        os.environ.get("WSL_DISTRO_NAME") or "microsoft" in platform.release().lower()
    )
    return dict(
        ok=not errors,
        mode="physical" if sim else "data" if data else "lightweight",
        platform=system,
        wsl=wsl,
        architecture=platform.machine(),
        environment="venv" if sys.prefix != sys.base_prefix else "system",
        python=platform.python_version(),
        packages=versions,
        gl=os.environ.get("MUJOCO_GL", "default"),
        ffmpeg=which("ffmpeg") is not None,
        core=core,
        core_ok=core_ok,
        data=io,
        data_issues=reading,
        physical=physical,
        simulator_issues=simulator,
        errors=list(dict.fromkeys(errors)),
    )


def run(*, sim=False, data=False, as_json=False):
    report = inspect(sim=sim, data=data)
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        host = "Linux (WSL)" if report["wsl"] else report["platform"]
        print(
            f"COLORS   {host} {report['architecture']}   Python {report['python']}   {report['mode']}"
        )
        if report["core_ok"]:
            print(
                f"Core OK    {report['core']['benchmarks']} benchmarks, "
                f"{report['core']['diagnostics']} diagnostics, task registry and Studio assets, "
                f"{report['core']['prop_models']} prop models"
            )
        if report["data"]:
            print("Data OK    compressed HDF5, RGB, actions and PNG round trip")
        elif data and report["data_issues"]:
            print(
                'Setup      Install the data extra with python -m pip install ".[data]" from source or add [data] to the wheel name.'
            )
        elif not data:
            print(
                "Data       "
                + (
                    "install the data extra for HDF5 recordings"
                    if report["data_issues"]
                    else "packages found, run colors-bench doctor --data to test I/O"
                )
            )
        print(
            "Video      "
            + (
                "FFmpeg available"
                if report["ffmpeg"]
                else "use still frames with --no-video"
            )
        )
        if report["physical"]:
            print(
                "Panda OK   224 x 224 RGB, 18 proprioception values, 200 actions, 201 checked states"
            )
            trial = report["physical"]
            print(
                f"Arena      {trial['peak_arena_bytes'] / 1024:.1f} KiB peak "
                f"of {trial['arena_bytes'] / 1024**2:g} MiB for this scene"
            )
        elif not sim:
            print(
                "Panda      "
                + (
                    "install the sim extra for physical trials"
                    if report["simulator_issues"]
                    else "packages found, run colors-bench doctor --sim to test physics"
                )
            )
        for error in report["errors"]:
            print("Check      " + error)
        if sim and report["simulator_issues"]:
            print(
                "Setup      "
                + (
                    "Run .\\setup.ps1 or install the sim extra and run colors-bench doctor --prepare-windows."
                    if report["platform"] == "Windows"
                    else "Install the sim extra. For a Linux headless renderer try MUJOCO_GL=egl EGL_PLATFORM=surfaceless colors-bench doctor --sim."
                    if report["platform"] == "Linux"
                    else "Install the sim extra in a compatible Python environment and check the native OpenGL backend."
                )
            )
    if not report["ok"]:
        raise SystemExit(1)
    return report


if __name__ == "__main__" and sys.argv[1:] == ["--render-child"]:
    print(json.dumps(check_renderer()))
elif __name__ == "__main__" and sys.argv[1:] == ["--data-child"]:
    print(json.dumps(check_data()))
