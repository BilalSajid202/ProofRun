"""Stable decisions and bounded diagnostics. Never echo untrusted input."""

import argparse
import sys
from pathlib import Path

from . import VERSION
from .config import Corrupt, Invalid, Unavailable, encode, load, name
from .record import run
from .retention import purge
from .evidence import STATUSES, review
from .snapshot import snapshot

EXITS = dict(PASS=0, FAIL=1, INVALID=2, INCOMPLETE=3, ERROR=4, REVIEW=5)
ORDER = ["ERROR", "INVALID", "FAIL", "INCOMPLETE", "REVIEW", "PASS"]
CATALOG = {
    "PR_FAILED": ("FAIL", "The check failed.", "Investigate and rerun the check."),
    "PR_STALE": ("INCOMPLETE", "Evidence no longer applies.", "Rerun the check."),
    "PR_MISSING": ("INCOMPLETE", "No attempt was found.", "Run the check."),
    "PR_PARTIAL": ("INCOMPLETE", "Coverage is incomplete.", "Restore coverage and rerun."),
    "PR_INVALID_RECORD": ("ERROR", "Evidence is invalid.", "Inspect the local evidence store."),
    "PR_INVALID": ("INVALID", "Invalid options or inputs.", "Review help and trusted configuration."),
    "PR_UNAVAILABLE": ("INCOMPLETE", "A local prerequisite is unavailable.", "Check local inputs and limits."),
    "PR_ERROR": ("ERROR", "Unable to finish safely.", "Check local permissions and storage."),
    "PR_REVIEW": ("REVIEW", "Advisory findings remain.", "Review findings locally."),
    "SUMMARY_LIMIT": ("INCOMPLETE", "Summary exceeds its limit.", "Review the full result locally."),
}


def result(operation, profile=None, statuses=None, errors=(), summary=False, partial=()):
    statuses = statuses or {}
    issues = [(code, "") for code in errors]
    issues.extend(("PR_PARTIAL", key) for key in partial)
    issues.extend((STATUSES[v], k) for k, v in statuses.items() if v != "PASS")
    findings = []
    for code, key in sorted(issues):
        disposition, message, action = CATALOG[code]
        item = dict(code=code, disposition=disposition, explanation=message, action=action)
        if key:
            item["check"] = key
        findings.append(item)
    levels = {item["disposition"] for item in findings}
    verdict = next(v for v in ORDER if v in levels or v == "PASS")
    response = dict(schema_version=1, product="proofrun", operation=operation,
                    verdict=verdict, coverage_complete=not levels.intersection(
                        {"ERROR", "INVALID", "INCOMPLETE"}),
                    codes=sorted({c for c, _ in issues}), finding_count=len(issues))
    if summary:
        if len(encode(response)) >= 4096:
            return result(operation, errors=["SUMMARY_LIMIT"], summary=True)
        return response
    response["findings"] = findings
    response["scope"] = dict(version=VERSION, profile=profile, requested=list(statuses),
                             completed=[k for k, v in statuses.items() if v in ("PASS", "FAILED", "REVIEW") and k not in partial],
                             skipped=[k for k, v in statuses.items() if v == "INCOMPLETE" or k in partial],
                             unavailable=[k for k, v in statuses.items() if v in ("MISSING", "STALE", "INVALID")],
                             checks=statuses)
    return response


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid()


def parser():
    p = Parser(prog="proofrun", allow_abbrev=False,
               description="Review local evidence. For SUMMARY_LIMIT, omit --summary-only for the full result.")
    p.add_argument("--version", action="version", version=f"proofrun {VERSION}")
    p.add_argument("operation", choices=["verify", "run", "purge"])
    p.add_argument("--delete", action="append", metavar="RUN_ID",
                   help="Delete a listed expired run. Purge defaults to a preview.")
    p.add_argument("--profile", required=True)
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--summary-only", action="store_true")
    return p


def render(response, as_json):
    if as_json:
        return encode(response).decode("ascii")
    lines = [response["verdict"]]
    lines.extend(response["scope"].get("run_ids", []))
    for key, value in response["scope"]["checks"].items():
        lines.append(f"{key} {value}")
    for item in response["findings"]:
        lines.append(" ".join((item["code"], item.get("check", ""), item["explanation"], item["action"])))
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    summary = "--summary-only" in argv
    as_json = summary or "--format=json" in argv or any(
        pair == ("--format", "json") for pair in zip(argv, argv[1:]))
    op = argv[0] if argv and argv[0] in ("verify", "run", "purge") else "verify"
    profile = None
    errors = []
    partial = []
    statuses = {}
    ids = []
    deleting = False
    try:
        if any(arg in ("-h", "--help", "--version") for arg in argv) and len(argv) != 1:
            raise Invalid()
        for flag in ("--format", "--profile", "--summary-only"):
            if sum(arg.split("=", 1)[0] == flag for arg in argv) > 1:
                raise Invalid()
        args = parser().parse_args(argv)
        op = args.operation
        if summary and args.format != "json":
            raise Invalid()
        if args.delete and op != "purge":
            raise Invalid()
        profile = name(args.profile)
        root = Path.cwd()
        spec, policy, state = load(root, profile)
        if op == "purge":
            deleting = bool(args.delete)
            ids = purge(state, spec["required"], args.delete)
        elif op == "run":
            statuses = run(root, spec, policy, state, partial)
        else:
            current = snapshot(root, spec["ref"], policy["outputs"])
            statuses = review(spec, policy, state, current, partial)
    except KeyboardInterrupt:
        return 130
    except Invalid:
        errors.append("PR_INVALID")
    except Corrupt:
        errors.append("PR_INVALID_RECORD")
    except Unavailable:
        errors.append("PR_UNAVAILABLE")
    except Exception:
        errors.append("PR_ERROR")
    response = result(op, profile, statuses, errors, summary, partial)
    if op == "purge" and not summary:
        response["scope"].update(run_ids=ids, deleted=bool(ids and deleting))
    try:
        if sys.stdout is None:
            return 4
        print(render(response, as_json), flush=True)
    except (OSError, ValueError):
        return 4
    return EXITS[response["verdict"]]
