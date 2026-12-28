"""Exercise local request boundaries without needing a renderer or a network service."""

from concurrent.futures import Future
from http.client import HTTPConnection
from threading import Thread
import json
import pytest
from colors.studio import StudioServer, byte_range, document, parse
from colors.generator import freeze, Request, check, sample
from colors.workbench import MissingRecording


def test_portable_markup_and_escaping():
    html = document(library={"items": ["</script><aside>"]})
    assert "__BOOT__" not in html and "__SCRIPT__" not in html and "__CSS__" not in html
    assert "</script><aside>" not in html
    assert "https://" not in html and "<script src=" not in html


def test_byte_ranges():
    assert byte_range(None, 10) == (0, 9)
    assert byte_range("bytes=3-", 10) == (3, 9)
    assert byte_range("bytes=3-5", 10) == (3, 5)
    assert byte_range("bytes=-3", 10) == (7, 9)
    for raw in (
        "bytes=3-1",
        "bytes=11-14",
        "bytes=-0",
        "bytes=0-2,5-6",
        "a",
        "bytes=-",
    ):
        with pytest.raises(ValueError):
            byte_range(raw, 10)


def test_sample_direct_index(tmp_path):
    request = Request(seed=811)
    samples = freeze(request, 2, tmp_path, start=4)
    assert samples == check(tmp_path) == [sample(seed=811, index=i) for i in (4, 5)]
    _, i, s = parse({"request": {"seed": 811}, "index": 4})
    assert i == 4 and s == samples[0]
    for x in [
        {"file": "bad"},
        {"request": {"seed": 2, "path": "bad"}},
        {"request": {}, "index": -1},
        {"request": {"operation": 5, "sequence": 1}},
    ]:
        with pytest.raises(ValueError):
            parse(x)


def test_loopback_origin_and_catalog(tmp_path):
    def echo(root, op, request, index, s):
        return {"operation": op, "seed": request.seed, "query": s.task.episode_id}

    with StudioServer(tmp_path, worker=echo) as app:
        thread = Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:

            def http(uri="/", body=None, **headers):
                c = HTTPConnection("127.0.0.1", app.server_port, timeout=5)
                method = "GET" if body is None else "POST"
                c.request(
                    method,
                    uri,
                    body=None if body is None else json.dumps(body),
                    headers=headers,
                )
                response = c.getresponse()
                data = response.read()
                c.close()
                return response.status, data

            assert http()[0] == 200
            assert http(Host="example.org")[0] == 403
            assert http("/assets/../pyproject.toml")[0] == 404
            opts = {"request": {"seed": 23}}
            headers = {"Content-Type": "application/json", "X-Colors-Token": app.token}
            req = "/api/preview"
            assert http(req, opts)[0] == 403
            assert http(req, opts, Origin="https://invalid.test", **headers)[0] == 403
            assert http(req, {"request": {"out": "../test"}}, **headers)[0] == 400
            code, msg = http(req, opts, Origin=app.origin, **headers)
            assert code == 202
            job = json.loads(msg)["job"]
            app.pending[job].result(timeout=4)
            assert http("/jobs/" + job)[0] == 403
            info = json.loads(http("/jobs/" + job, **headers)[1])
            assert info["operation"] == "preview" and info["seed"] == 23
            failed = Future()
            failed.set_exception(ValueError("private-directory-example"))
            with app.lock:
                app.pending["a" * 24] = failed
            status, message = http("/jobs/" + "a" * 24, **headers)
            assert status == 500 and b"private-directory-example" not in message
            assert b"local terminal" in message
            missing = Future()
            missing.set_exception(MissingRecording("private-directory-example"))
            with app.lock:
                app.pending["b" * 24] = missing
            status, message = http("/jobs/" + "b" * 24, **headers)
            assert status == 404 and b"private-directory-example" not in message
            assert b"COLORS_DATA" in message and b"HDF5" in message
            assert http("/api/play", opts, **headers)[0] == 400
            assert (
                http("/api/play", dict(opts, episode_id=info["query"]), **headers)[0]
                == 202
            )
            file = tmp_path / "assets" / info["query"] / "replay.mp4"
            file.parent.mkdir(parents=True)
            file.write_bytes(b"0123456789")
            url = "/assets/" + info["query"] + "/replay.mp4"
            assert http(url, Range="bytes=3-6") == (206, b"3456")
            assert http(url, Range="bytes=99-100")[0] == 416
        finally:
            app.shutdown()
            thread.join(timeout=5)
