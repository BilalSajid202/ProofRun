"""Read and evaluate the latest local attempt for every required check."""

import time

from .config import Corrupt, Invalid, identity, linked, matches, read, require

STATUSES = {"PASS": None, "FAILED": "PR_FAILED", "MISSING": "PR_MISSING",
            "STALE": "PR_STALE", "INCOMPLETE": "PR_PARTIAL", "INVALID": "PR_INVALID_RECORD"}
COUNTS = "collected executed skipped failed".split()
HEADER = ("version run_id start_ns check_id snapshot_digest policy_digest policy_version "
          "command_digest runtime_digest environment scope_digest")
RESULT = ("end_ns duration_ns command_ns exit_status collected executed skipped failed "
          "report_digest status partial timed_out")


def validate(record, key, run_id, complete=True):
    require(type(record) is dict)
    exact_keys = HEADER + (" " + RESULT if complete else "")
    require(record.keys() == set(exact_keys.split()))
    require(type(record["version"]) is int and record["version"] == 1)
    require(record["check_id"] == key and record["run_id"] == run_id)
    for field, value in record.items():
        if field.endswith("_digest") and field != "report_digest":
            require(matches(value, "[0-9a-f]{64}"))
    for label in ("environment", "policy_version"):
        require(matches(record[label], "[a-z][a-z0-9_-]{0,62}"))
    start = record["start_ns"]
    require(type(start) is int and start > 0)
    if complete:
        for field in ["duration_ns", "command_ns", "end_ns", *COUNTS]:
            require(type(record[field]) is int and record[field] >= 0)
        require(start <= record["end_ns"])
        require(record["status"] in ("PASS", "FAILED", "INCOMPLETE", "INVALID", "STALE"))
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
        if record["status"] == "PASS":
            require(not record["partial"])
            require(code == 0 and not record["skipped"] and not record["failed"])
            require(record["collected"] == record["executed"])


def directory(path):
    info = path.lstat()
    require(not linked(info) and path.is_dir())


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
        if latest is None or record["start_ns"] > latest[0]["start_ns"]:
            latest = record, complete
        elif record["start_ns"] == latest[0]["start_ns"]:
            raise Corrupt()
    if latest is None:
        return "MISSING"
    record, complete = latest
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
        if count != record["executed"] or (count and not record["report_digest"]):
            raise Corrupt()
    if record["status"] == "FAILED" and record["partial"]:
        partial.append(expected["check_id"])
    return record["status"]


def review(spec, policy, state, snapshot, partial=None):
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
