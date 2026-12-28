"""Local Studio. A no-server export and a loopback-only generator share one interface."""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
import json
import mimetypes
from pathlib import Path
import re
import secrets
from threading import Lock
import traceback
from urllib.parse import urlsplit
from .generator import Request, domain, generate
from .protocol import require
from .station import canonical
from .studio_data import film, execute_live, save_preview, catalog

ASSET = re.compile(
    r"/assets/(q-[0-9a-f]{16})/(start\.jpg|initial\.png|frame-\d{1,4}\.jpg|replay\.mp4|program\.json|verified\.json)"
)
JOB = re.compile(r"/jobs/([0-9a-f]{24})")


def document(*, library=None, token=None):
    from .workbench import mark_uri

    where = Path(__file__).parent
    text = (where / "studio.html").read_text(encoding="utf8")
    cfg = canonical(dict(library=library, token=token)).replace("<", r"\u003c")
    return (
        text.replace("__CSS__", (where / "studio.css").read_text(encoding="utf8"))
        .replace("__MARK__", mark_uri())
        .replace("__SCRIPT__", (where / "studio.js").read_text(encoding="utf8"))
        .replace("__BOOT__", cfg)
    )


def export(out, source=None, *, video=None):
    path = Path(out)
    if source:
        data = catalog(source, path, video)
    else:
        data = json.loads((path / "catalog.json").read_text(encoding="utf8"))
    from .archive import verify_media

    verify_media(path, data)
    html = document(library=data)
    with (path / "index.html").open("w", encoding="utf8", newline="\n") as file:
        file.write(html)
    print((path / "index.html").resolve())
    return path / "index.html"


def parse(body):
    require(
        isinstance(body, dict) and set(body) <= {"request", "index", "episode_id"},
        "Invalid Studio command",
    )
    req = body.get("request")
    require(
        isinstance(req, dict) and set(req) <= set(Request.__dataclass_fields__),
        "Unknown generation option",
    )
    try:
        request = Request(**req)
        index = body.get("index", 0)
        require(type(index) is int and 0 <= index < 2**31, "Invalid task index")
        s = generate(request, index)
    except (TypeError, OverflowError, KeyError) as exc:
        raise ValueError("Invalid generator options") from exc
    return request, index, s


def work(root, operation, request, index, s):
    if operation == "preview":
        item = save_preview(s, root / "assets", seed=request.seed, index=index)
    else:
        path = execute_live(s, root / "physics")
        item = film(s, path, root / "assets", seed=request.seed, index=index)
    item["available"] = len(domain(request))
    return item


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, root, port=0, worker=work):
        from .workbench import document as workbench

        self.root = Path(root).resolve()
        self.token = secrets.token_hex(24)
        self.physics = worker is not work or all(
            find_spec(m)
            for m in ("robosuite", "mujoco", "PIL", "cv2", "numpy", "scipy", "numba")
        )
        self.recordings = all(find_spec(m) for m in ("numpy", "h5py", "PIL"))
        self.home = workbench(
            token=self.token, physics=self.physics, recordings=self.recordings
        ).encode()
        self.generator = document(token=self.token).encode()
        self.pending = {}
        self.lock = Lock()
        # Graphics and physics live on the main thread of a single spawned
        # interpreter. A request handler must never own an OpenGL context.
        self.executor = (
            ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"))
            if worker is work
            else ThreadPoolExecutor(max_workers=1, thread_name_prefix="test")
        )
        self.worker = worker
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host

    def dispatch(self, operation, body):
        if operation == "recording":
            from .task_config import load_task
            from .workbench import recorded

            require(self.recordings, "Install the data extra to open local recordings.")
            require(
                isinstance(body, dict) and body.get("kind") == "demonstration",
                "Select a training demonstration",
            )
            load_task(body)
            return self.submit(recorded, body)
        require(self.physics, "Install the sim extra to run the simulator.")
        if operation in ("render", "simulate"):
            from .task_config import load_task
            from .workbench import simulate

            load_task(body)
            return self.submit(simulate, body, operation == "simulate")
        request, index, s = parse(body)
        if operation == "play":
            require(
                body.get("episode_id") == s.task.episode_id,
                "Task changed. Refresh the preview first.",
            )
        else:
            require(operation == "preview", "Unknown operation")
        return self.submit(self.worker, self.root, operation, request, index, s)

    def submit(self, worker, *args):
        with self.lock:
            require(
                sum(not f.done() for f in self.pending.values()) < 3,
                "Studio busy. Try again after the current run.",
            )
            while len(self.pending) >= 8:
                first = next(k for k, f in self.pending.items() if f.done())
                del self.pending[first]
            ident = secrets.token_hex(12)
            self.pending[ident] = self.executor.submit(worker, *args)
        return ident

    def server_close(self):
        self.executor.shutdown(wait=True, cancel_futures=True)
        super().server_close()


def byte_range(header, size):
    if header is None:
        return 0, size - 1
    value = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    require(value is not None and any(value.groups()), "Invalid range")
    left, right = value.groups()
    if not left:
        start = max(0, size - int(right))
        end = size - 1
    else:
        start = int(left)
        end = min(int(right), size - 1) if right else size - 1
    require(0 <= start <= end < size, "Range not satisfiable")
    return start, end


class Handler(BaseHTTPRequestHandler):
    def version_string(self):
        return "COLORS Studio"

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src 'self' data:; media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'",
        )
        super().end_headers()

    def trusted(self, api=False):
        origin = self.headers.get("Origin")
        return (
            self.headers.get("Host") == self.server.host
            and (not origin or origin == self.server.origin)
            and (
                not api
                or secrets.compare_digest(
                    self.headers.get("X-Colors-Token", "").encode(),
                    self.server.token.encode(),
                )
            )
        )

    def reply(self, code, value):
        binary = isinstance(value, bytes)
        body = value if binary else canonical(value).encode()
        self.send_response(code)
        self.send_header(
            "Content-Type",
            ("text/html" if binary else "application/json") + "; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_POST(self):
        if not self.trusted(True):
            return self.reply(403, {"error": "Local Studio requests only"})
        operation = {
            "/api/preview": "preview",
            "/api/play": "play",
            "/api/render": "render",
            "/api/simulate": "simulate",
            "/api/recording": "recording",
        }.get(self.path)
        if not operation:
            return self.reply(404, {"error": "Unknown endpoint"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            require(
                0 < n <= 4096 and self.headers.get_content_type() == "application/json",
                "Expected small JSON body",
            )
            from .task_config import _unique

            data = json.loads(self.rfile.read(n), object_pairs_hook=_unique)
            ident = self.server.dispatch(operation, data)
        except (ValueError, RecursionError, OverflowError):
            return self.reply(
                400, {"error": "Invalid Studio request. Check the task configuration."}
            )
        self.reply(202, {"job": ident})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "Local Studio requests only"})
        path = urlsplit(self.path).path
        if path == "/":
            return self.reply(200, self.server.home)
        if path == "/generator":
            return self.reply(200, self.server.generator)
        token = JOB.fullmatch(path)
        if token:
            from .workbench import MissingRecording

            if not self.trusted(True):
                return self.reply(403, {"error": "Open Studio again"})
            with self.server.lock:
                future = self.server.pending.get(token.group(1))
            if future is None:
                return self.reply(404, {"error": "Expired request"})
            if not future.done():
                return self.reply(202, {"pending": True})
            try:
                item = future.result()
            except MissingRecording:
                # FileNotFoundError can contain an absolute local path. Give
                # the browser a fixed remedy, never the worker's exception.
                return self.reply(
                    404,
                    {
                        "error": " Set COLORS_DATA to the folder containing the HDF5 file and its verification index, then restart Studio."
                    },
                )
            except Exception:
                traceback.print_exc()
                return self.reply(
                    500,
                    {
                        "error": "Studio job failed. Check the local terminal for details."
                    },
                )
            return self.reply(200, item)
        asset = ASSET.fullmatch(path)
        if asset:
            root = self.server.root / "assets"
            file = root.joinpath(*asset.groups()).resolve()
            if file.is_relative_to(root) and file.is_file():
                return self.send_asset(file)
        self.reply(404, {"error": "Unavailable Studio asset"})

    def send_asset(self, file):
        size = file.stat().st_size
        header = self.headers.get("Range")
        try:
            left, right = byte_range(header, size)
        except ValueError:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        self.send_response(206 if header else 200)
        self.send_header(
            "Content-Type",
            mimetypes.guess_type(str(file))[0] or "application/octet-stream",
        )
        self.send_header("Content-Length", str(right - left + 1))
        self.send_header("Accept-Ranges", "bytes")
        if header:
            self.send_header("Content-Range", f"bytes {left}-{right}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with file.open("rb") as f:
            f.seek(left)
            remaining = right - left + 1
            while remaining:
                data = f.read(min(remaining, 65536))
                if not data:
                    return
                try:
                    self.wfile.write(data)
                except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                    return
                remaining -= len(data)


def serve(root, port=0, show=False):
    require(type(port) is int and 0 <= port <= 65535, "Expected port 0 to 65535")
    with StudioServer(root, port) as server:
        print("COLORS Studio", server.origin, "  Ctrl+C to stop", flush=True)
        if show:
            import webbrowser

            webbrowser.open(server.origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
