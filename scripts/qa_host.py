"""Own a temporary, supervised, loopback-only server for automated UI tests."""

from pathlib import Path
from time import monotonic
from colors.studio import StudioServer
import sys


def run(path, stopfile):
    import faulthandler

    faulthandler.dump_traceback_later(180, repeat=True)
    with StudioServer(path) as server:
        server.timeout = 0.35
        print(server.origin, flush=True)
        deadline = monotonic() + 600
        while not Path(stopfile).is_file() and monotonic() < deadline:
            server.handle_request()
    faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
