"""Read and evaluate the latest local attempt for every required check."""

import os
import time

from .config import Corrupt, Invalid, identity, linked, matches, read, require

STATUSES = {"PASS": None, "FAILED": "PR_FAILED", "MISSING": "PR_MISSING",
            "STALE": "PR_STALE", "INCOMPLETE": "PR_PARTIAL", "INVALID": "PR_INVALID_RECORD",
            "REVIEW": "PR_REVIEW"}
COUNTS = "collected executed skipped failed".split()
HEADER = ("version run_id start_ns start_tick check_id snapshot_digest policy_digest policy_version "
          "command_digest runtime_digest environment scope_digest tool_version profile_digest")
RESULT = ("end_ns duration_ns command_ns exit_status collected executed skipped failed "
          "report_digest status partial timed_out")


def validate(record, key, run_id, complete=True):
    require(type(record) is dict)
    exact_keys = HEADER + (" " + RESULT if complete else "")
    require(record.keys() == set(exact_keys.split()))
    require(type(record["version"]) is int and record["version"] == 1)
    require(record["check_id"] == key and record["run_id"] == run_id)
    for field, value in record.items():
        if field.endswith("_digest") and field not in ("report_digest", "profile_digest"):
            require(matches(value, "[0-9a-f]{64}"))
    if record["tool_version"] is not None:
        require(matches(record["tool_version"], r"[0-9][a-zA-Z0-9.+_-]{0,62}"))
        require(matches(record["profile_digest"], "[0-9a-f]{64}"))
    else:
        require(record["profile_digest"] is None)
    for label in ("environment", "policy_version"):
        require(matches(record[label], "[a-z][a-z0-9_-]{0,62}"))
    start = record["start_ns"]
    require(type(start) is int and start > 0)
    require(type(record["start_tick"]) is int)
    if complete:
        for field in ["duration_ns", "command_ns", "end_ns", *COUNTS]:
            require(type(record[field]) is int and record[field] >= 0)
        require(start <= record["end_ns"])
        require(record["status"] in ("PASS", "FAILED", "INCOMPLETE", "INVALID", "STALE", "REVIEW"))
        code = record["exit_status"]
        require(code is None or type(code) is int)
        report = record["report_digest"]
        require(report is None or matches(report, "[0-9a-f]{64}"))
        require(record["executed"] + record["skipped"] <= record["collected"])
        require(record["failed"] <= record["collected"])
        require(type(record["partial"]) is bool)
        require(type(record["timed_out"]) is bool)
        if record["timed_out"]:
            require(record["status"] in ("INCOMPLETE", "INVALID") and code is None)
        if record["status"] == "REVIEW":
            require(record["tool_version"] and report and code == 5 and not record["partial"])
        if record["status"] == "FAILED":
            require((code is not None and code != 0) or record["failed"])
        if record["status"] == "PASS":
            require(not record["partial"])
            require(code == 0 and not record["skipped"] and not record["failed"])
            require(record["collected"] == record["executed"])


def directory(path):
    info = path.lstat()
    require(not linked(info) and path.is_dir())
    if hasattr(os, "getuid"):
        require(info.st_uid == os.getuid() and not info.st_mode & 0o022)


def check_store(state):
    try:
        directory(state)
        if any(p.name != "v1" for p in state.iterdir()):
            raise Corrupt()
    except FileNotFoundError:
        return
    except Invalid as exc:
        raise Corrupt() from exc


def attempts(state, key):
    folder = state / "v1" / key
    try:
        for path in (state, state / "v1", folder):
            directory(path)
    except FileNotFoundError:
        return
    for run in folder.iterdir():
        if not matches(run.name, "[0-9a-f]{32}"):
            continue
        directory(run)
        try:
            record = read(run / "result.json")
            complete = True
        except FileNotFoundError:
            record = read(run / "started.json")
            complete = False
        validate(record, key, run.name, complete)
        yield record, complete


def evaluate(state, expected, check, age, now, partial):
    latest = None
    for record, complete in attempts(state, expected["check_id"]):
        if record.get("end_ns", record["start_ns"]) > now:
            raise Corrupt()
        order = record["start_ns"], record["start_tick"]
        if latest is None or order > latest[0]:
            latest = order, record, complete
        elif order == latest[0]:
            raise Corrupt()
    if latest is None:
        return "MISSING"
    _, record, complete = latest
    if not complete:
        return "INCOMPLETE"
    if record["status"] == "INVALID":
        return "INVALID"
    if any(record[k] != v for k, v in expected.items()):
        return "STALE"
    if now - record["end_ns"] > age * 10**9:
        return "STALE"
    if record["status"] == "PASS":
        count = len(check.get("tests", ()))
        if count != record["executed"] or (check["kind"] != "exit" and not record["report_digest"]):
            raise Corrupt()
    if record["status"] == "FAILED" and record["partial"]:
        partial.append(expected["check_id"])
    return record["status"]


def review(spec, policy, state, snapshot, partial=None):
    check_store(state)
    statuses = {}
    if partial is None:
        partial = []
    for key in spec["required"]:
        try:
            statuses[key] = evaluate(state, identity(spec, policy, key, snapshot),
                                     policy["checks"][key], spec["max_age_seconds"], time.time_ns(), partial)
        except (Invalid, Corrupt, OSError):
            statuses[key] = "INVALID"
    return statuses
