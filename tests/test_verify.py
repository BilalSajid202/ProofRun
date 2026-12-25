import contextlib
import copy
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from proofrun import cli
from proofrun.config import identity, load
from proofrun.snapshot import snapshot


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "repo"
        self.config = self.base / "config"
        self.state = self.base / "state"
        self.root.mkdir()
        change = contextlib.chdir(self.root)
        change.__enter__()
        self.addCleanup(change.__exit__, None, None, None)
        for var, path in [("PROOFRUN_CONFIG", self.config), ("PROOFRUN_STATE", self.state)]:
            if var in os.environ:
                self.addCleanup(os.environ.__setitem__, var, os.environ[var])
            else:
                self.addCleanup(os.environ.pop, var, None)
            os.environ[var] = str(path)
        self.git("init", "-q")
        self.source = self.root / "code.py"
        self.source.write_bytes(b"original")
        self.git("add", "code.py")
        self.git("commit", "-qm", "fixture")
        self.spec = dict(ref="WORKTREE", required=["build"], max_age_seconds=60, policy="local")
        self.policy = dict(version="v1", image="sha256:" + "a" * 64, inventory=["python-3.12"],
                           outputs=["out"], required=["build"], checks={
                               "build": dict(kind="exit", argv=["/bin/true"], cwd=".", environment="test")})
        self.save()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=fixture", "-c",
                                        "user.email=test@example.org", "-c", "commit.gpgsign=false",
                                        *args]).decode().strip()

    def save(self):
        for path, data in [("profiles/release.json", self.spec), ("policies/local.json", self.policy)]:
            file = self.config / path
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(json.dumps(data), encoding="utf-8")

    def call(self, *opts, op="verify", code=0):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            rc = cli.main([op, "--profile", "release", "--format", "json", *opts])
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(rc, code, out.getvalue())
        return json.loads(out.getvalue())

    def record(self, key="build", seq=1, **updates):
        spec, policy, state = load(self.root, "release")
        now = time.time_ns()
        run_id = f"{seq:032x}"
        record = dict(identity(spec, policy, key, snapshot(self.root, "WORKTREE", [])),
                      version=1, start_ns=now, end_ns=now, duration_ns=0, command_ns=0,
                      partial=False, timed_out=False, exit_status=0, start_tick=time.perf_counter_ns(),
                      run_id=run_id, collected=0, executed=0, skipped=0, failed=0,
                      report_digest=None, status="PASS")
        record.update(updates)
        path = state / "v1" / key / run_id / "result.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(record))
        return path


class Verify(Project):
    def test_read_only_summary(self):
        (self.root / "sitecustomize.py").write_text("open('unsafe','w')")
        response = self.call("--summary-only", code=3)
        self.assertEqual(set(response), set("schema_version product operation verdict coverage_complete codes finding_count".split()))
        self.assertEqual(response["codes"], ["PR_MISSING"])
        self.assertFalse(self.state.exists() or Path("unsafe").exists())

    def test_content(self):
        self.record()
        self.call()
        stamp = self.source.stat().st_mtime_ns
        self.source.write_bytes(b"modified")
        os.utime(self.source, ns=(stamp, stamp))
        self.assertEqual(self.call(code=3)["codes"], ["PR_STALE"])
        self.source.write_bytes(b"original")
        Path("new.py").touch()
        self.call(code=3)
        Path("new.py").unlink()
        Path("out").touch()
        self.call()
        self.source.unlink()
        self.call(code=3)

    def test_revision(self):
        rev = self.git("rev-parse", "HEAD")
        before = snapshot(self.root, rev, [])
        self.source.unlink()
        self.assertEqual(snapshot(self.root, rev, []), before)

    def test_pinned(self):
        Path("release.json").write_text("{}")
        self.policy["required"].append("unit")
        self.save()
        self.call(code=2)

    def test_latest(self):
        self.record()
        self.record(seq=2, status="FAILED", exit_status=1)
        self.assertEqual(self.call(code=1)["codes"], ["PR_FAILED"])
        self.policy["inventory"].append("new")
        self.save()
        self.call(code=3)

    def test_time_and_corruption(self):
        now = time.time_ns()
        self.record(start_ns=now-70*10**9, end_ns=now-69*10**9)
        self.call(code=3)
        path = self.record(seq=2, end_ns=now+3600*10**9)
        self.call(code=4)
        path.write_text("{")
        self.call(code=4)

    def test_validation(self):
        for raw in [b'{"a":1,"a":2}', b"{", b"\xff", b" "*65537, b"[]"]:
            (self.config / "profiles/release.json").write_bytes(raw)
            self.call(code=2)
        for key, value in [("ref", "HEAD"), ("policy", "../secret"), ("max_age_seconds", True),
                           ("required", []), ("extra", "sensitive\x1b")]:
            spec = copy.deepcopy(self.spec)
            spec[key] = value
            (self.config / "profiles/release.json").write_text(json.dumps(spec))
            self.assertNotIn("sensitive", str(self.call(code=2)))

    def test_contract(self):
        statuses = dict(a="FAILED", b="MISSING", c="MISSING")
        res = cli.result("verify", statuses=statuses)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertFalse(res["coverage_complete"])
        self.assertEqual(res["finding_count"], 3)
        self.assertEqual(res["codes"], ["PR_FAILED", "PR_MISSING"])
        self.assertEqual(cli.result("verify", errors=["PR_REVIEW"])["verdict"], "REVIEW")
        self.assertEqual(cli.result("verify", statuses=statuses, errors=["PR_ERROR"])["verdict"], "ERROR")
