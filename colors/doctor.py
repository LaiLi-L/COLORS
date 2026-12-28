"""Local checks for the lightweight API, optional simulator and an actual demo."""

from importlib.metadata import PackageNotFoundError, distribution, version
import json
import os
from pathlib import Path
import platform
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


def package_versions():
    result = {}
    for k in ("colors-bench", "PyYAML", *SIM):
        try:
            result[k] = version(k)
        except PackageNotFoundError:
            result[k] = None
    return result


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
        )


def simulator_issues(packages):
    problems = [f"{k} is missing" for k in SIM if not packages.get(k)]
    problems.extend(
        f"{k} {packages[k]} differs from the pinned {expected}"
        for k, expected in PINNED.items()
        if packages.get(k) not in (None, expected)
    )
    if (
        platform.system() == "Windows"
        and packages.get("mujoco")
        and packages.get("robosuite")
    ):
        from .archive import file_hash

        source = Path(distribution("mujoco").locate_file("mujoco/mujoco.dll"))
        target = Path(
            distribution("robosuite").locate_file("robosuite/utils/mujoco.dll")
        )
        if (
            not source.is_file()
            or not target.is_file()
            or file_hash(source) != file_hash(target)
        ):
            problems.append(
                "Missing or mismatched robosuite/utils/mujoco.dll. Run colors-bench doctor --prepare-windows."
            )
    return problems


def inspect(*, sim=False):
    from .benchmark import load
    from .generator import sample
    from .studio import document
    from .catalog import list_suites, CORE_ROOT

    versions = package_versions()
    simulator = simulator_issues(versions)
    errors = []
    if versions.get("PyYAML") is None:
        errors.append("PyYAML is missing. Install the base package.")
    if sys.version_info < (3, 10):
        errors.append("Python 3.10 or later is required.")
    try:
        core = {
            "cubes": len(load("CUBES-COLORS")),
            "tiny": len(load("colors_tiny")),
            "order_eval": len(load("colors_order_language")),
            "program": sample(seed=43).task.episode_id,
            "ui": "const BOOT=" in document(),
            "release_suites": len(list_suites()),
            "workbench": all(
                (Path(__file__).parent / ("workbench." + ext)).is_file()
                for ext in ("html", "css", "js")
            ),
            "registry": (CORE_ROOT / "manifest.jsonl").is_file()
            and (CORE_ROOT.parent / "protocols.json").is_file(),
            "protocol": all(
                (Path(__file__).parents[1] / "protocols" / name).is_file()
                for name in ("generator-0.3.md", "cubes-colors-0.1.md")
            ),
        }
        require(
            core["cubes"] == 20
            and core["tiny"] == 32
            and core["order_eval"] == 72
            and core["ui"]
            and core["workbench"]
            and core["registry"]
            and core["release_suites"] == 8
            and core["protocol"],
            "Missing installed resources or wrong suite size",
        )
    except (OSError, ValueError, ImportError) as e:
        core = {}
        errors.append(str(e))
    physical = None
    if sim and not simulator and not errors:
        try:
            child = subprocess.run(
                [sys.executable, "-m", "colors.doctor", "--render-child"],
                capture_output=True,
                encoding="utf8",
                errors="replace",
                timeout=120,
                check=False,
                env={**os.environ, "PYTHONUTF8": "1"},
            )
            if child.returncode:
                reason = (child.stderr or child.stdout).strip().splitlines()
                simulator.append(
                    f"Simulator probe exited {child.returncode}. "
                    + " ".join(reason[-4:])[-700:]
                )
            else:
                report = json.loads(child.stdout.strip().splitlines()[-1])
                require(
                    isinstance(report, dict)
                    and report.get("strict") is True
                    and report.get("verified_reset") is True
                    and report.get("rgb") == [224, 224, 3]
                    and report.get("proprio") == 18
                    and report.get("actions") == 200
                    and report.get("states") == 201
                    and isinstance(report.get("motion"), str)
                    and len(report["motion"]) == 64,
                    "Simulator returned an invalid physical receipt",
                )
                physical = report
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as exc:
            simulator.append(f"Simulator probe failed. {exc}")
    if sim:
        errors.extend(simulator)
    return dict(
        ok=not errors,
        mode="physical" if sim else "lightweight",
        platform=platform.system(),
        python=platform.python_version(),
        packages=versions,
        gl=os.environ.get("MUJOCO_GL", "default"),
        ffmpeg=which("ffmpeg") is not None,
        core=core,
        physical=physical,
        simulator_issues=simulator,
        errors=errors,
    )


def run(*, sim=False, as_json=False):
    data = inspect(sim=sim)
    if as_json:
        print(json.dumps(data, indent=2))
    else:
        print(f"COLORS   {data['platform']}   Python {data['python']}   {data['mode']}")
        if data["core"]:
            print(
                "Core OK    5 benchmarks, 3 diagnostics, task registry and Studio assets"
            )
        print(
            "Video      "
            + (
                "FFmpeg available"
                if data["ffmpeg"]
                else "use still frames with --no-video"
            )
        )
        if data["physical"]:
            print(
                "Panda OK   224 x 224 RGB, 18 proprioception values, 200 actions, 201 checked states"
            )
        elif not sim:
            print(
                "Panda      "
                + (
                    "optional packages missing or mismatched"
                    if data["simulator_issues"]
                    else "packages found, run colors-bench doctor --sim to test physics"
                )
            )
        for error in data["errors"]:
            print("Check      " + error)
        if sim and data["simulator_issues"]:
            print(
                "Setup      "
                + (
                    "Run setup.ps1"
                    if data["platform"] == "Windows"
                    else "Sync the sim extra. For a headless CPU renderer use sh scripts/headless.sh doctor --sim."
                )
            )
    if not data["ok"]:
        raise SystemExit(1)
    return data


if __name__ == "__main__" and sys.argv[1:] == ["--render-child"]:
    print(json.dumps(check_renderer()))
