"""Build and verify a reproducible COLORS source archive with its matching wheel."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
TOP = (
    "pyproject.toml",
    "uv.lock",
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "DATA-LICENSE.md",
    "setup.ps1",
    "setup.sh",
    "studio.sh",
    "Start COLORS Studio.cmd",
    "docs/fonts/geist-latin.woff2",
    "docs/fonts/OFL.txt",
    "colors/fonts/geist-latin.woff2",
    "colors/fonts/OFL.txt",
    ".gitignore",
    ".gitattributes",
)
SOURCE = {
    "colors": {".py", ".html", ".css", ".js", ".svg"},
    "colors/resources": {".json"},
    "colors/resources/core": {".json", ".jsonl"},
    "docs/downloads/props": {".zip"},
    "docs": {
        ".md",
        ".svg",
        ".jpg",
        ".png",
        ".mp4",
        ".html",
        ".css",
        ".js",
        ".json",
        ".yaml",
    },
    "examples": {".py"},
    "protocols": {".md"},
    "recipes": {".yaml"},
    "scripts": {".py", ".sh"},
    "tests": {".py"},
    "leaderboard/verified": {".json"},
}
NOTE = """COLORS Benchmark 1.2.0

Open README.md for setup, examples, data downloads and evaluation.
中文说明见 README.zh-CN.md。用浏览器打开 docs/index.html 查看项目和离线示例。
双击 docs/downloads/COLORS-Studio-Web.html 可浏览配对实验、训练场景和跨套件编辑器。
docs/matched.md 介绍 Primitives-Contrasts 的对照协议、采样和相机时间轴。
docs/benchmark-roadmap.md 介绍各套任务的划分和计分方法。
包内有源码、示例、协议、测试、安装脚本、依赖锁、文档及 wheel。
数据版 1.2 的六套训练数据按分片下载。可用 COLORS_TRAINING_DATA 统一指定根目录。
SHA256SUMS 列出包内各文件的校验值。

按需读取训练示教
    python -m pip install ".[data]"
    colors-bench fetch --suite CUBES-COLORS --edition 1.2 --shard 0 --root DATA
    python -m examples.training_windows --root DATA
    见 docs/classic-training.zh-CN.md 及 docs/training-protocols.zh-CN.md。

轻量试用
    uv sync --frozen
    uv run --frozen colors-bench doctor
    uv run --frozen colors-bench list --series all
    uv run --frozen colors-bench compare --axis color
    uv run --frozen colors-bench check-catalog
    uv run --frozen colors-bench check-catalog --suite colors_matched

Windows 完整体验
    .\\setup.ps1
    .\\.venv\\Scripts\\colors-bench.exe doctor --sim
    .\\.venv\\Scripts\\colors-bench.exe demo --suite CUBES-COLORS

Linux 离屏环境请按 docs/getting-started.md 安装。首次安装依赖需要可用的软件源。
"""


def source_paths(root):
    """Read the versioned file list, never the contents of untracked directories."""
    if (root / ".git").exists():
        raw = subprocess.check_output(["git", "ls-files", "-z", "--cached"], cwd=root)
        paths = raw.decode("utf8").rstrip("\0").split("\0")
    elif (root / "SHA256SUMS").is_file():
        paths = [
            row[66:]
            for row in (root / "SHA256SUMS").read_text(encoding="utf8").splitlines()
        ]
    else:
        raise ValueError("Use a Git checkout or an extracted COLORS source package")

    result = {}
    for name in paths:
        path = Path(name)
        if (
            path.is_absolute()
            or path.drive
            or path.as_posix() != name
            or ".." in path.parts
        ):
            raise ValueError("Invalid source path")
        parent = path.parent.as_posix()
        if name == "docs/downloads/COLORS-One-Scene.zip":
            result[name] = root / path
            continue
        if parent == "docs/downloads/props":
            if not re.fullmatch(r"[a-zA-Z0-9_-]+-(stl|step)\.zip", path.name):
                continue
        elif name.startswith("docs/"):
            parent = "docs"
        if (
            name not in TOP
            and name != "leaderboard/verified/.gitkeep"
            and path.suffix not in SOURCE.get(parent, ())
        ):
            continue
        result[name] = root / path
    if not set(TOP).issubset(result):
        raise ValueError("Source tree is incomplete")
    return result


def sources(root, wheel):
    files = source_paths(root)
    if wheel.suffix != ".whl" or not wheel.name.startswith("colors_bench-"):
        raise ValueError("Expected the local COLORS wheel")
    files["wheel/" + wheel.name] = wheel
    data = {}
    for name, p in sorted(files.items()):
        if p.resolve() != p or not p.is_file():
            raise ValueError(f"Missing or redirected input {name}")
        data[name] = p.read_bytes()
    with ZipFile(wheel) as z:
        names = z.namelist()
        metadata = "-".join(wheel.name.split("-")[:2]) + ".dist-info/"
        included = {n for n in names if not n.startswith(metadata)}
        if len({n.casefold() for n in names}) != len(names):
            raise ValueError("Duplicate wheel member")
        expected = {k for k in files if k.startswith(("colors/", "protocols/"))}
        if included != expected or any(z.read(k) != data[k] for k in expected):
            raise ValueError("Source and wheel are not identical")
    data["START-HERE.txt"] = NOTE.encode("utf8")
    return data


def _stream_sha256(stream):
    checksum = sha256()
    while block := stream.read(4 << 20):
        checksum.update(block)
    return checksum.hexdigest()


def verify(path):
    with ZipFile(path) as z:
        names = z.namelist()
        rows = z.read("SHA256SUMS").decode("utf8").splitlines()
        checks = {s[66:]: s[:64] for s in rows}
        if (
            len(set(n.casefold() for n in names)) != len(names)
            or len(checks) != len(rows)
            or set(checks) != set(names) - {"SHA256SUMS"}
        ):
            raise ValueError("Source archive inventory mismatch")
        for name, expected in checks.items():
            with z.open(name) as stream:
                if _stream_sha256(stream) != expected:
                    raise ValueError("Damaged file " + name)
    with path.open("rb") as stream:
        checksum = _stream_sha256(stream)
    return dict(
        files=len(names),
        bytes=path.stat().st_size,
        sha256=checksum,
    )


def build(output, wheel):
    if output.suffix.lower() != ".zip":
        raise ValueError("Choose a new .zip file")
    data = sources(ROOT, wheel.resolve())
    data["SHA256SUMS"] = "".join(
        f"{sha256(b).hexdigest()}  {k}\n" for k, b in sorted(data.items())
    ).encode("utf8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "source.zip"
        with ZipFile(stage, "w") as z:
            for name, raw in sorted(data.items()):
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = (
                    0o100755 if name.endswith(".sh") else 0o100644
                ) << 16
                z.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
        result = verify(stage)
        if output.exists():
            if result != verify(output):
                raise FileExistsError("Choose a new archive name")
        else:
            stage.rename(output)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--wheel",
        type=Path,
        help="Build from this wheel and the matching checkout. Omit to verify.",
    )
    args = parser.parse_args()
    print(build(args.path, args.wheel) if args.wheel else verify(args.path))
