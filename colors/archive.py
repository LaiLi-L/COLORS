"""Verify and package the static Studio without a simulator or web server."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json

from .generator import Request, generate
from .protocol import require
from .station import digest, canonical, HZ
from .studio_data import describe


def file_hash(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_media(root, data):
    """Return an explicit allowlist of registered files. Ignore unrelated QA and run files."""
    root = Path(root).resolve()
    request = Request(**data["request"])
    items = data["items"]
    require(
        items and len({i["episode_id"] for i in items}) == len(items),
        "Empty or duplicate clips",
    )
    registered = {}
    records = []
    for entry in items:
        sample = generate(request, entry["index"], _version=data["version"])
        key = sample.task.episode_id
        require(key == entry["episode_id"], "Unregistered clip")
        folder = root / "assets" / key
        require(folder.resolve() == folder, "Assets must be inside the export")
        source = folder / "verified.json"
        require(
            source.is_file() and source.resolve() == source, "Missing clip evidence"
        )
        meta = json.loads(source.read_text(encoding="utf8"))
        verdict = entry["verdict"]
        frames = {int(e["frame"]) for e in verdict["events"]} | {entry["seconds"] * HZ}
        files = {"start.jpg", "program.json", "initial.png", "preview.json"} | {
            f"frame-{n}.jpg" for n in frames if n
        }
        if entry["video"]:
            files.add("replay.mp4")
        require(files == set(meta["files"]), "Unexpected playback files")
        require(
            meta["actions"] == entry["seconds"] * HZ == meta["checked_states"] - 1,
            "Unverified playback duration",
        )
        for name in sorted(files):
            path = folder / name
            require(
                path.resolve() == path
                and path.is_file()
                and file_hash(path) == meta["files"][name],
                f"Missing or modified clip file {key}/{name}",
            )
            registered[path.relative_to(root).as_posix()] = path
        registered[source.relative_to(root).as_posix()] = source
        photo = json.loads((folder / "preview.json").read_text(encoding="utf8"))
        task = json.loads((folder / "program.json").read_text(encoding="utf8"))
        stamp = meta["source"]
        require(
            stamp["task"] == digest(task) == entry["task_digest"]
            and stamp["score"] == digest(verdict)
            and stamp["images"] == digest(photo)
            and verdict["episode_id"] == key,
            "Unbound clip evidence",
        )
        expected = describe(
            sample,
            photo,
            verdict=verdict,
            video=entry["video"],
            seed=request.seed,
            index=entry["index"],
        )
        require(
            canonical(expected) == canonical(entry),
            "Catalog and verified clip disagree",
        )
        records.append(sample.record())
    require(
        digest("".join(canonical(r) + "\n" for r in records)) == data["source"],
        "Wrong source batch",
    )
    return registered


def package(root, output):
    """Create a deterministic local ZIP with an entry point independent of the host report."""
    from .studio import document

    root, output = Path(root), Path(output)
    require(output.suffix.lower() == ".zip", "Offline bundle must be a ZIP file")
    data = json.loads((root / "catalog.json").read_text(encoding="utf8"))
    assets = verify_media(root, data)
    count = len(data["items"])
    note = f"""COLORS Studio · 本地离线题库
完整解压文件夹，然后用浏览器打开 index.html。无需安装 Python、仿真器或启动服务。
本包有 {count} 道已执行的诊断题。用左右方向键切题，按 1 至 4 选物。可切换策略输入、查看答案和点击事件。
如浏览器无法解码视频，点击事件可查看对应的关键帧。保留 assets 目录和 index.html 的相对位置。
实时生成需要单独的 COLORS 运行环境。生成器版本为 {data["version"]}，批次摘要为 {data["source"]}。
"""
    content = {
        "index.html": document(library=data).encode(),
        "catalog.json": canonical(data).encode(),
        "README.txt": note.encode("utf-8-sig"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".bundle-") as tmp:
        path = Path(tmp) / "verified.zip"
        hashes = {}
        with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:

            def insert(name, raw):
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
                hashes[name] = sha256(raw).hexdigest()

            for name, raw in content.items():
                insert(name, raw)
            for name, file in sorted(assets.items()):
                insert(name, file.read_bytes())
            insert(
                "SHA256SUMS",
                "".join(f"{h}  {n}\n" for n, h in sorted(hashes.items())).encode(),
            )
        with ZipFile(path) as archive:
            require(
                len(hashes) == len(archive.namelist())
                and all(
                    sha256(archive.read(n)).hexdigest() == h for n, h in hashes.items()
                ),
                "Bundle read-back failed",
            )
        if output.exists():
            require(
                file_hash(path) == file_hash(output),
                "A different bundle already exists. Choose a new filename.",
            )
        else:
            path.rename(output)
    return dict(
        archive=str(output),
        episodes=count,
        files=len(hashes),
        bytes=output.stat().st_size,
        sha256=file_hash(output),
    )
