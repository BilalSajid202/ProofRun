"""Publish a start journal before launch and a separate atomic final result."""

import os
import tempfile
import time
import uuid
from pathlib import Path

from .config import Corrupt, Invalid, Unavailable, digest, encode, identity
from .evidence import directory, review, validate
from .runner import execute
from .snapshot import snapshot


def publish(path, data):
    temporary = path.with_suffix(".tmp")
    with temporary.open("xb") as stream:
        stream.write(encode(data) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.link(temporary, path)
    temporary.unlink()


def begin(state, expected):
    parent = state / "v1" / expected["check_id"]
    for path in (state, state / "v1", parent):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory(path)
    run_id = uuid.uuid4().hex
    folder = parent / run_id
    # Windows before CPython 3.13 can use a coarse tick for monotonic_ns.
    # perf_counter is shared across processes on all supported Python versions.
    header = dict(expected, version=1, run_id=run_id, start_ns=time.time_ns(),
                  start_tick=time.perf_counter_ns())
    with tempfile.TemporaryDirectory(dir=parent, prefix=".pending-") as temp:
        staging = Path(temp)
        publish(staging / "started.json", header)
        staging.rename(folder)
    return folder, header


def finish(folder, header, outcome, start):
    record = dict(header, **outcome, end_ns=time.time_ns(),
                  duration_ns=time.monotonic_ns() - start)
    record.setdefault("command_ns", record["duration_ns"])
    validate(record, header["check_id"], folder.name)
    publish(folder / "result.json", record)


def run(root, spec, policy, state, partial):
    ref, outputs = spec["ref"], policy["outputs"]
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp) / "snapshot"
        if work.is_relative_to(root):
            raise Unavailable()
        work.mkdir()
        copy_manifest = []
        initial = snapshot(root, ref, outputs, work, copy_manifest=copy_manifest)
        if "INVALID" in review(spec, policy, state, initial).values():
            raise Corrupt()
        copied = digest(sorted(copy_manifest))
        del copy_manifest
        if snapshot(work, ref, [], copied=True) != copied:
            raise Corrupt()
        own = {}
        for key in spec["required"]:
            folder, header = begin(state, identity(spec, policy, key, initial))
            start = time.monotonic_ns()
            outcome = execute(work, policy, policy["checks"][key], header["run_id"], initial)
            try:
                if snapshot(work, ref, [], copied=True) != copied:
                    outcome.update(status="INVALID", partial=True)
            except (OSError, Invalid, Unavailable):
                outcome.update(status="INVALID", partial=True)
            finish(folder, header, outcome, start)
            own[key] = outcome
            if outcome["status"] == "INVALID":
                break
        current = snapshot(root, ref, outputs)
        statuses = review(spec, policy, state, current, partial)
        for key, outcome in own.items():
            # Another writer may have finished after our check started. Its pass
            # must never turn this invocation's failure into a successful exit.
            if statuses[key] == "INVALID":
                continue
            if current != initial:
                statuses[key] = "STALE"
            elif outcome["status"] in ("FAILED", "INVALID") or statuses[key] == "PASS":
                statuses[key] = outcome["status"]
                if outcome["status"] == "FAILED" and outcome["partial"] and key not in partial:
                    partial.append(key)
        return statuses
