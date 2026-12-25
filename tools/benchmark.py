"""Run inside an offline Linux machine with the candidate wheel installed."""

import json
import math
import os
import platform
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from proofrun.config import identity, load
from proofrun.record import begin, finish
from proofrun.runner import EMPTY
from proofrun.snapshot import snapshot


def benchmark(base):
    root = base / "project"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    os.environ.update(PROOFRUN_CONFIG=str(base), PROOFRUN_STATE=str(base / "state"))
    count, size = 10000, 100 * 1024**2
    for i in range(count):
        path = root / str(i // 100) / f"f{i}"
        if i % 100 == 0:
            path.parent.mkdir()
        path.write_bytes(bytes([i % 256]) * (size // count + int(i < size % count)))
    checks = {f"check{i}": dict(kind="exit", argv=["/bin/true"], environment="test", cwd=".")
              for i in range(20)}
    policy = dict(version="benchmark", image="sha256:" + "a" * 64, inventory=["fixture"],
                  outputs=[], required=list(checks), checks=checks)
    spec = dict(policy="benchmark", ref="WORKTREE", required=list(checks), max_age_seconds=3600)
    for folder, obj in [("profiles", spec), ("policies", policy)]:
        (base / folder).mkdir()
        (base / folder / "benchmark.json").write_text(json.dumps(obj))
    spec, policy, state = load(root, "benchmark")
    actual = snapshot(root, "WORKTREE", [])
    for key in checks:
        folder, header = begin(state, identity(spec, policy, key, actual))
        finish(folder, header, dict(EMPTY, status="PASS", exit_status=0, partial=False), time.monotonic_ns())
    timings = []
    for _ in range(35):
        start = time.perf_counter()
        subprocess.run(["proofrun", "verify", "--profile", "benchmark"], cwd=root, check=True,
                       stdout=subprocess.DEVNULL, timeout=60)
        timings.append(round(time.perf_counter() - start, 6))
    measured = timings[5:]
    return dict(files=count, bytes=size, checks=len(checks), snapshot=actual,
                linux=platform.release(), machine=platform.machine(), python=platform.python_version(),
                peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                warmup_seconds=timings[:5], measured_seconds=measured,
                p95_seconds=sorted(measured)[math.ceil(.95 * len(measured))-1])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(benchmark(Path(folder)), indent=2))
