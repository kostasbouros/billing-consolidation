"""Run the database tests in parallel, each part on its own throwaway Postgres.

    uv run python tools/test_db.py                      # all of tests/api
    uv run python tools/test_db.py tests/api/test_x.py  # any pytest paths or options

Needs Docker, not `docker compose up`. Tests are shared out by the time each took last time
(.test_times.json), so the parts end together. Fails if any collected test did not run.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
TIMES = BACKEND / ".test_times.json"
PARTS = int(os.environ.get("TEST_DB_PARTS", "6"))
READY_S = 60  # a new Postgres answers within seconds
PART_S = 20 * 60  # a part that takes longer hangs
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=READY_S)
    if done.returncode:
        raise SystemExit(f"docker {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def start_postgres(name: str) -> None:
    env = [x for k in ("DB", "USER", "PASSWORD") for x in ("-e", f"POSTGRES_{k}=portal")]
    docker(
        "run", "-d", "--rm", "--name", name, *env, "--tmpfs", "/var/lib/postgresql/data",
        "-p", "127.0.0.1::5432", "postgres:16-alpine", "-c", "fsync=off",
    )  # fmt: skip


def server_url(name: str) -> str:
    """Waits for the server; -h, because the image's setup phase answers on the socket only."""
    ready = ["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "portal"]
    deadline = time.monotonic() + READY_S
    while subprocess.run(ready, capture_output=True, timeout=READY_S).returncode:
        docker("inspect", name)  # stops here if the container is gone
        if time.monotonic() > deadline:
            raise SystemExit(f"{name} was not ready in {READY_S} s")
        time.sleep(0.3)
    port = docker("port", name, "5432").splitlines()[0].rsplit(":", 1)[1]
    return f"postgresql+asyncpg://portal:portal@127.0.0.1:{port}/portal"


def collect(args: Sequence[str]) -> list[str]:
    done = subprocess.run(
        [*PYTEST, "--collect-only", *args], cwd=BACKEND, capture_output=True, text=True, timeout=120
    )
    if done.returncode:
        raise SystemExit(done.stdout + done.stderr)
    return [line for line in done.stdout.splitlines() if "::" in line and ".py" in line]


def share_out(tests: list[str], times: dict[str, float], parts: int) -> list[list[str]]:
    """Longest first, each to the part with the least work. A new test counts as average."""
    known = [times[t] for t in tests if t in times]
    average = sum(known) / len(known) if known else 1.0
    shares: list[list[str]] = [[] for _ in range(parts)]
    load = [0.0] * parts
    for test in sorted(tests, key=lambda t: -times.get(t, average)):
        i = load.index(min(load))
        shares[i].append(test)
        load[i] += times.get(test, average)
    return [s for s in shares if s]


def results(report: Path) -> dict[str, float]:
    if not report.exists():
        return {}
    return {
        f"{case.get('classname', '').replace('.', '/')}.py::{case.get('name')}": float(
            case.get("time", 0)
        )
        for case in ET.parse(report).iter("testcase")
    }


def main(args: list[str]) -> int:
    began = time.monotonic()
    tests = collect(args or ["tests/api"])
    times: dict[str, float] = json.loads(TIMES.read_text()) if TIMES.exists() else {}
    shares = share_out(tests, times, PARTS)
    run = uuid.uuid4().hex[:8]
    names = [f"portal-test-{run}-{i}" for i in range(len(shares))]
    running: list[subprocess.Popen[bytes]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        try:
            with ThreadPoolExecutor() as pool:
                list(pool.map(start_postgres, names))
                urls = list(pool.map(server_url, names))
            for i, (share, url) in enumerate(zip(shares, urls, strict=True)):
                (work / f"{i}.txt").write_text("\n".join(share), encoding="utf-8")
                with (work / f"{i}.log").open("wb") as log:
                    running.append(
                        subprocess.Popen(
                            [*PYTEST, f"--junitxml={work / f'{i}.xml'}", f"@{work / f'{i}.txt'}"],
                            cwd=BACKEND,
                            env={**os.environ, "TEST_DATABASE_URL": url},
                            stdout=log,
                            stderr=subprocess.STDOUT,
                        )
                    )
            codes = [p.wait(timeout=PART_S) for p in running]
        finally:
            for p in running:
                if p.poll() is None:
                    p.kill()
                    p.wait()
            subprocess.run(["docker", "rm", "-f", *names], capture_output=True, timeout=READY_S)
        ran: dict[str, float] = {}
        for i, code in enumerate(codes):
            ran |= results(work / f"{i}.xml")
            log_text = (work / f"{i}.log").read_text(encoding="utf-8", errors="replace")
            print(f"part {i + 1}: {log_text.strip().splitlines()[-1]}")
            if code:
                print(log_text)
    missing = sorted(set(tests) - set(ran))
    for test in missing:
        print(f"NOT RUN: {test}")
    TIMES.write_text(json.dumps(times | ran, indent=0, sort_keys=True))
    ok = not missing and not any(codes)
    seconds = time.monotonic() - began
    print(
        f"{'PASSED' if ok else 'FAILED'}: {len(ran)} of {len(tests)} tests ran in {seconds:.0f} s"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
