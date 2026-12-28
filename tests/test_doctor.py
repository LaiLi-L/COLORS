"""Installation checks should be actionable even without OpenGL or weights."""

import json
import subprocess
from types import SimpleNamespace
import pytest
from colors import doctor


def test_windows_dll_copy_checks_record_and_preserves_existing(tmp_path, monkeypatch):
    from base64 import urlsafe_b64encode
    from hashlib import sha256
    from importlib.metadata import PackagePath

    item = PackagePath("mujoco/mujoco.dll")
    expected = b"a test payload"
    item.hash = SimpleNamespace(
        mode="sha256",
        value=urlsafe_b64encode(sha256(expected).digest()).decode().rstrip("="),
    )
    source = tmp_path / item
    target = tmp_path / "robosuite/utils/mujoco.dll"
    source.parent.mkdir()
    target.parent.mkdir(parents=True)
    monkeypatch.setattr(doctor.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        doctor,
        "distribution",
        lambda name: SimpleNamespace(
            version=doctor.PINNED[name],
            files=[item],
            locate_file=lambda p: tmp_path / p,
        ),
    )
    source.write_bytes(b"modified")
    with pytest.raises(ValueError, match="RECORD"):
        doctor.prepare_windows()
    assert not target.exists()
    source.write_bytes(expected)
    doctor.prepare_windows()
    doctor.prepare_windows()
    assert target.read_bytes() == expected
    target.write_bytes(b"keep me")
    with pytest.raises(ValueError, match="Existing"):
        doctor.prepare_windows()
    assert target.read_bytes() == b"keep me"
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")
    with pytest.raises(ValueError, match="Windows"):
        doctor.prepare_windows()


def test_lightweight_requires_no_optional_imports(monkeypatch):
    monkeypatch.setattr(doctor, "package_versions", lambda: {"PyYAML": "6.0.2"})

    def forbidden(*a, **kw):
        pytest.fail("A missing simulator must not be launched")

    monkeypatch.setattr(doctor, "subprocess", SimpleNamespace(run=forbidden))
    report = doctor.inspect()
    assert report["ok"] and report["physical"] is None
    assert report["core"]["cubes"] == 20
    assert report["core"]["tiny"] == 32 and report["core"]["order_eval"] == 72
    assert len(report["simulator_issues"]) == len(doctor.SIM)
    assert not doctor.inspect(sim=True)["ok"]


def test_doctor_summarizes_all_installed_suites(monkeypatch, capsys):
    from colors.catalog import list_suites

    monkeypatch.setattr(doctor, "package_versions", lambda: {"PyYAML": "6.0.2"})
    info = doctor.run()["core"]
    assert info["benchmarks"] == len(list_suites(series="all", category="benchmark"))
    assert info["diagnostics"] == len(list_suites(series="all", category="diagnostic"))
    assert "6 benchmarks, 3 diagnostics" in capsys.readouterr().out


def test_reports_incompatible_version_and_nonzero_exit(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor, "package_versions", lambda: {"PyYAML": "6.0.2", "numpy": "2.0.1"}
    )
    with pytest.raises(SystemExit) as exc:
        doctor.run(sim=True, as_json=True)
    assert exc.value.code == 1
    data = json.loads(capsys.readouterr().out)
    assert not data["ok"] and any("numpy 2.0.1" in v for v in data["errors"])


@pytest.mark.parametrize(
    "failure", ["timeout", "exit", "invalid", "dimensions", "arena", "peak"]
)
def test_rendering_failure_cannot_mark_physics_as_ready(monkeypatch, failure):
    monkeypatch.setattr(doctor, "simulator_issues", lambda v: [])

    def child(argv, **kw):
        assert kw["timeout"] == 120
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        bad = {
            "strict": True,
            "verified_reset": True,
            "rgb": [224, 224, 4 if failure == "dimensions" else 3],
            "proprio": 18,
            "actions": 200,
            "states": 201,
            "arena_bytes": 32 * 1024**2 if failure != "arena" else "32M",
            "peak_arena_bytes": 4096 if failure != "peak" else 64 * 1024**2,
            "motion": "a" * 64,
        }
        return subprocess.CompletedProcess(
            argv,
            1 if failure == "exit" else 0,
            stdout="{}" if failure == "invalid" else json.dumps(bad),
            stderr="Missing EGL" if failure == "exit" else "",
        )

    monkeypatch.setattr(
        doctor,
        "subprocess",
        SimpleNamespace(run=child, TimeoutExpired=subprocess.TimeoutExpired),
    )
    data = doctor.inspect(sim=True)
    assert not data["ok"] and data["errors"] and data["physical"] is None
    if failure == "exit":
        assert "Missing EGL" in data["errors"][0]


def test_data_mode_is_independent_of_sim_and_validates_child(monkeypatch):
    installed = {
        "PyYAML": "6.0.2",
        "numpy": "1.26.4",
        "Pillow": "11.2.0",
        "h5py": "3.11.0",
    }
    monkeypatch.setattr(doctor, "package_versions", lambda: installed)
    result = doctor.DATA_RECEIPT.copy()

    def child(args, **kwargs):
        assert args[-1] == "--data-child" and kwargs["timeout"] == 30
        return subprocess.CompletedProcess(
            args, 0, stdout=json.dumps(result), stderr=""
        )

    monkeypatch.setattr(
        doctor,
        "subprocess",
        SimpleNamespace(run=child, TimeoutExpired=subprocess.TimeoutExpired),
    )
    report = doctor.inspect(data=True)
    assert report["ok"] and report["mode"] == "data"
    assert report["data"]["actions"] == [2, 7] and report["physical"] is None
    assert report["simulator_issues"] and not report["data_issues"]
    result["rgb"] = [2, 224, 224, 1]
    report = doctor.inspect(data=True)
    assert not report["ok"] and report["data"] is None
    assert "Invalid data" in report["errors"][0]
    installed["h5py"] = "3.9.0"
    installed["Pillow"] = "9.1.0"
    issues = doctor.inspect(data=True)["errors"]
    assert [i.split()[0] for i in issues] == ["Pillow", "h5py"]


def test_data_round_trip_without_dataset():
    pytest.importorskip("numpy")
    pytest.importorskip("h5py")
    pytest.importorskip("PIL.Image")
    assert doctor.check_data() == doctor.DATA_RECEIPT


def test_doctor_cli_routes_data_flag(monkeypatch):
    from colors import cli

    received = {}
    monkeypatch.setattr(doctor, "run", lambda **kwargs: received.update(kwargs))
    cli.execute(
        SimpleNamespace(
            command="doctor", prepare_windows=False, sim=False, data=True, json=True
        )
    )
    assert received == dict(sim=False, data=True, as_json=True)


def test_optional_data_never_passes_if_missing(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "package_versions", lambda: {"PyYAML": "6.0.2"})
    with pytest.raises(SystemExit) as exc:
        doctor.run(data=True, as_json=True)
    assert exc.value.code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["core_ok"] and not report["ok"]
    assert report["data"] is None and report["data_issues"] == report["errors"]
    assert all(any(k in msg for msg in report["errors"]) for k in doctor.DATA)


def test_workbench_extensions_and_props_are_required(tmp_path, monkeypatch, capsys):
    import shutil

    root = tmp_path / "colors"
    shutil.copytree(doctor.ROOT, root, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(
        doctor.ROOT.parent / "protocols",
        tmp_path / "protocols",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    monkeypatch.setattr(doctor, "ROOT", root)
    info = doctor.inspect()
    assert info["core_ok"] and info["core"]["prop_models"] == 25
    for name in (
        "workbench_props.js",
        "workbench_tasks.js",
        "workbench_scene.js",
        "workbench_sheet.js",
        "workbench_editor.js",
    ):
        (root / name).write_text("", encoding="utf8")
    with (root / "workbench.py").open("a", encoding="utf8") as f:
        f.write('\nasset="workbench_future.js"\n')
    props = root / "resources/props.json"
    payload = json.loads(props.read_text(encoding="utf8"))
    payload["models"]["cube-32"]["step"] = "c3RlcA=="
    props.write_text(json.dumps(payload), encoding="utf8")
    with pytest.raises(SystemExit):
        doctor.run()
    output = capsys.readouterr().out
    assert "Core OK" not in output
    for name in (
        "workbench_props.js",
        "workbench_tasks.js",
        "workbench_scene.js",
        "workbench_sheet.js",
        "workbench_editor.js",
        "workbench_future.js",
        "props.json",
        "cube-32.step",
    ):
        assert name in output
    props.unlink()
    info = doctor.inspect()
    assert not info["core_ok"] and not info["core"]["props"]
    assert any("resources/props.json" in message for message in info["errors"])


def test_platform_hints_distinguish_wsl_and_macos(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "package_versions", lambda: {"PyYAML": "6.0.2"})
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")
    assert doctor.inspect()["wsl"] is True
    monkeypatch.setattr(doctor.platform, "system", lambda: "Darwin")
    with pytest.raises(SystemExit):
        doctor.run(sim=True)
    report = capsys.readouterr().out
    assert "Darwin" in report and "WSL" not in report and "EGL" not in report
