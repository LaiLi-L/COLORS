"""Run bounded simulator jobs. Retire idle worker processes under memory pressure."""

from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import os
from time import monotonic, sleep

from colors.protocol import require


def available_memory():
    """Windows commit and RAM headroom in decimal GB."""
    if os.name != "nt":
        return float("inf")
    import ctypes

    status = (ctypes.c_ulonglong * 8)()
    status[0] = ctypes.sizeof(status)
    require(
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)),
        "Cannot check memory",
    )
    return min(status[2], status[4]) / 1e9


def memory_reserve():
    """Optional extra headroom for a shared desktop, in decimal GB."""
    value = float(os.environ.get("COLORS_RESERVE_GB", "0"))
    require(0 <= value < float("inf"), "Invalid memory reserve")
    return value


class YieldScene(Exception):
    """Retry this scene from its seed after releasing the worker."""


def wait_for_memory(control, *, margin=1.5):
    """Hold admission to a serial job until both RAM and commit are available."""
    reserve = memory_reserve()
    if reserve:
        while available_memory() < reserve + margin:
            if (control / "pause").is_file():
                return False
            sleep(5)
    return not (control / "pause").is_file()


def workers_for(upper, active, free):
    if free < 1.4:
        return max(0, min(upper, active - 3))
    if free < 2.1:
        return max(0, min(upper, active - 1))
    if free < 3.1:
        return min(upper, active)
    return min(upper, active + 1)


def scheduled(items, worker, *, workers, control, initializer):
    """Yield completed work in arrival order and reduce memory at scene boundaries."""
    source = iter(items)
    live = {}
    idle = []
    pending = []
    reserve = memory_reserve()
    last_spawn = 0.0
    exhausted = False
    last_log = 0.0
    try:
        while live or not exhausted or pending:
            if (control / "pause").is_file():
                exhausted = True
                pending.clear()
            limit = workers
            cap = control / "workers"
            if cap.exists():
                limit = min(limit, max(1, int(cap.read_text().strip() or 1)))
            free = available_memory() - reserve
            active = len(idle) + len(live)
            capacity = workers_for(limit, active, free)
            if exhausted and not pending:
                capacity = 0
            while idle and len(idle) + len(live) > capacity:
                idle.pop().shutdown()
            while len(live) < capacity:
                if not idle:
                    if monotonic() - last_spawn < 8:
                        break
                    idle.append(ProcessPoolExecutor(1, initializer=initializer))
                    last_spawn = monotonic()
                job = pending.pop() if pending else next(source, None)
                if job is None:
                    exhausted = True
                    break
                pool = idle.pop()
                live[pool.submit(worker, *job)] = (pool, job)
            if not live:
                if exhausted and not pending:
                    break
                if monotonic() - last_log > 90 and free < 3.1:
                    print(
                        f"Waiting for memory, {free + reserve:.2f} GB available",
                        flush=True,
                    )
                    last_log = monotonic()
                sleep(5)
                continue
            done, _ = wait(live, timeout=8, return_when=FIRST_COMPLETED)
            for f in done:
                pool, job = live.pop(f)
                try:
                    result = f.result()
                except YieldScene:
                    pool.shutdown()
                    if not (control / "pause").is_file():
                        pending.append(job)
                    continue
                except BaseException:
                    pool.shutdown()
                    raise
                idle.append(pool)
                yield result
    finally:
        for pool in idle + [v[0] for v in live.values()]:
            pool.shutdown()
