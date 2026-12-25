"""Run an immutable image on the local Docker Linux engine only."""

import os
import subprocess
import tempfile
import time
from pathlib import Path

from .config import Invalid, Unavailable, decode, digest, exact, executable, matches, read, require

HOST = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
DRIVER = Path(__file__).with_name("pytest_driver.py")
EMPTY = dict(exit_status=None, collected=0, executed=0, skipped=0, failed=0, timed_out=False,
             report_digest=None, status="INCOMPLETE")


def account(report, nonce, expected, code):
    exact(report, "run_id collected events filtered")
    require(report["run_id"] == nonce and type(report["filtered"]) is bool)
    ids = report["collected"]
    require(type(ids) is list and all(type(x) is str for x in ids))
    require(len(ids) == len(set(ids)) and type(report["events"]) is list)
    phases = {key: {} for key in ids}
    for event in report["events"]:
        require(type(event) is list and len(event) == 3 and all(type(x) is str for x in event))
        key, phase, outcome = event
        require(key in phases and phase in ("setup", "call", "teardown"))
        require(phase not in phases[key] and outcome in ("passed", "failed", "skipped"))
        phases[key][phase] = outcome
    skipped = sum("skipped" in p.values() for p in phases.values())
    executed = sum("call" in p and "skipped" not in p.values() for p in phases.values())
    failed = sum("failed" in p.values() for p in phases.values())
    complete = (not report["filtered"] and ids and set(expected) == set(ids)
                and not skipped and all(list(p) == ["setup", "call", "teardown"]
                                        for p in phases.values()))
    status = "INCOMPLETE"
    if failed or code == 1:
        status = "FAILED"
    elif complete and code == 0:
        status = "PASS"
    return dict(status=status, collected=len(ids), executed=executed, skipped=skipped,
                failed=failed, report_digest=digest(report), exit_status=code,
                partial=not complete)


def independent(report, check, nonce, snapshot_id, code):
    exact(report, "schema_version product operation run_id snapshot_digest tool_version "
                  "profile_digest verdict coverage_complete")
    require(type(report["schema_version"]) is int and report["schema_version"] == 1)
    require(report["product"] == check["kind"] and report["operation"] == "run")
    require(report["run_id"] == nonce and report["snapshot_digest"] == snapshot_id)
    require(report["tool_version"] == check["tool_version"])
    require(report["profile_digest"] == check["profile_digest"])
    require(report["coverage_complete"] is True)
    status, verdict = {0: ("PASS", "PASS"), 1: ("FAILED", "FAIL"),
                       5: ("REVIEW", "REVIEW")}.get(code, (None, None))
    require(status and report["verdict"] == verdict)
    return dict(status=status, partial=False, report_digest=digest(report))


def docker(folder, *args, timeout=30):
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    try:
        return subprocess.run(
            [executable("docker"), "--config", str(folder), "--host", HOST, *args], check=True,
            cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unavailable() from exc


def launch(folder, work, output, policy, check, nonce, snapshot_id):
    argv = check["argv"]
    if check["kind"] == "pytest":
        argv = [argv[0], "-I", "-B", "/driver.py", nonce, *argv[3:]]
    mounts = []
    for src, dst, mode in [(work, "/work", ",readonly"), (output, "/report", ""),
                           (DRIVER.resolve(), "/driver.py", ",readonly")]:
        if any(c in str(src) for c in ',\n\r"'):
            raise Unavailable()
        mounts.extend(["--mount", f"type=bind,src={src},dst={dst}{mode}"])
    cwd = "/work" if check["cwd"] == "." else "/work/" + check["cwd"]
    if not (work / check["cwd"]).is_dir():
        raise Unavailable()
    cid = docker(folder, "create", "--pull=never", "--network=none", "--read-only", "--init",
                 "--no-healthcheck", "--log-driver=none", "--user=65534:65534",
                 "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=128",
                 "--memory=1g", "--tmpfs=/tmp:rw,nosuid,nodev,size=128m", *mounts,
                 "--workdir", cwd, "--entrypoint=/usr/bin/env", policy["image"],
                 "-i", "HOME=/tmp", "PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8",
                 "PYTHONDONTWRITEBYTECODE=1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
                 "PROOFRUN_RUN_ID=" + nonce, "PROOFRUN_SNAPSHOT=" + snapshot_id, *argv).decode()
    if not matches(cid, "[a-f0-9]{64}"):
        raise Unavailable()
    try:
        info = decode(docker(folder, "inspect", cid))[0]
        host = info["HostConfig"]
        mounted = {m["Destination"]: m["RW"] for m in info["Mounts"] if m["Type"] != "tmpfs"}
        if not (info["Platform"] == "linux" and info["Image"] == policy["image"]
                and host["NetworkMode"] == "none" and host["ReadonlyRootfs"]
                and not host["Privileged"] and info["Config"]["User"] == "65534:65534"
                and mounted == {"/work": False, "/report": True, "/driver.py": False}):
            raise Unavailable()
        started = time.monotonic_ns()
        docker(folder, "start", cid)
        raw = docker(folder, "wait", cid, timeout=check["timeout"])
        elapsed = time.monotonic_ns() - started
        state = decode(docker(folder, "inspect", cid))[0]["State"]
        if (state["Running"] or state["Error"] or state["OOMKilled"]
                or raw != str(state["ExitCode"]).encode()):
            raise Unavailable()
        return state["ExitCode"], elapsed
    finally:
        docker(folder, "rm", "--force", "--volumes", cid)


def execute(work, policy, check, nonce, snapshot_id):
    with tempfile.TemporaryDirectory(dir=work.parent) as temp:
        folder = Path(temp)
        output = folder / "report"
        output.mkdir(mode=0o700)
        output.chmod(0o777)
        try:
            code, elapsed = launch(folder, work, output, policy, check, nonce, snapshot_id)
        except Unavailable as exc:
            return {**EMPTY, "partial": True, "timed_out": isinstance(exc.__cause__, subprocess.TimeoutExpired)}
        result = dict(EMPTY, exit_status=code, command_ns=elapsed, partial=True)
        if check["kind"] == "exit":
            if code not in (126, 127):
                result.update(status="PASS" if code == 0 else "FAILED", partial=False)
            return result
        try:
            report = read(output / "result.json", 8 * 1024**2)
            if check["kind"] == "pytest":
                result.update(account(report, nonce, check["tests"], code))
            else:
                result.update(independent(report, check, nonce, snapshot_id, code))
        except (Invalid, OSError):
            if code == 1:
                result["status"] = "FAILED"
        return result
