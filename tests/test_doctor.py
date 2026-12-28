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


def test_reports_incompatible_version_and_nonzero_exit(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor, "package_versions", lambda: {"PyYAML": "6.0.2", "numpy": "2.0.1"}
    )
    with pytest.raises(SystemExit) as exc:
        doctor.run(sim=True, as_json=True)
    assert exc.value.code == 1
    data = json.loads(capsys.readouterr().out)
    assert not data["ok"] and any("numpy 2.0.1" in v for v in data["errors"])


@pytest.mark.parametrize("failure", ["timeout", "exit", "invalid", "dimensions"])
def test_rendering_failure_cannot_mark_physics_as_ready(monkeypatch, failure):
    monkeypatch.setattr(doctor, "simulator_issues", lambda v: [])

    def child(argv, **kw):
        assert kw["timeout"] == 120
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        bad = {
            "strict": True,
            "verified_reset": True,
            "rgb": [224, 224, 4],
            "proprio": 18,
            "actions": 200,
            "states": 201,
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
