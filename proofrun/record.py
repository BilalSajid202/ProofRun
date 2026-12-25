"""Publish a start journal before launch and a separate atomic final result."""

import os
import tempfile
import time
import uuid
from pathlib import Path

from .config import Corrupt, Invalid, Unavailable, encode, identity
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
        if hasattr(os, "getuid"):
            info = path.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise Corrupt()
    run_id = uuid.uuid4().hex
    folder = parent / run_id
    header = dict(expected, version=1, run_id=run_id, start_ns=time.time_ns())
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
        initial = snapshot(root, ref, outputs, work)
        if "INVALID" in review(spec, policy, state, initial).values():
            raise Corrupt()
        copied = snapshot(work, ref, [], copied=True)
        if os.name != "nt" and copied != initial:
            raise Corrupt()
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
            if outcome["status"] == "INVALID":
                break
        current = snapshot(root, ref, outputs)
        return review(spec, policy, state, current, partial)
