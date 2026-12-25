import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from proofrun.config import Invalid, identity, load
from proofrun.evidence import attempts
from proofrun.record import begin, finish
from proofrun.retention import RETENTION_NS
from proofrun.runner import EMPTY, independent
from proofrun.snapshot import snapshot
from tests.test_verify import Project


class Store(Project):
    def expected(self):
        spec, policy, _ = load(self.root, "release")
        return identity(spec, policy, "build", snapshot(self.root, "WORKTREE", []))

    def test_concurrent(self):
        expected = self.expected()
        with patch("proofrun.record.time.time_ns", return_value=time.time_ns()), \
                ThreadPoolExecutor(max_workers=8) as pool:
            jobs = list(pool.map(lambda _: begin(self.state, expected), range(8)))
        self.assertEqual(len({header["start_tick"] for _, header in jobs}), len(jobs))
        self.assertEqual(len(list(attempts(self.state, "build"))), 8)
        ordered = sorted(jobs, key=lambda job: (job[1]["start_ns"], job[1]["start_tick"]))
        folder, header = ordered.pop()
        (folder / "result.tmp").write_text('{"status":"PASS"')
        for parent, item in ordered:
            finish(parent, item, dict(EMPTY, status="PASS", partial=False, exit_status=0),
                   time.monotonic_ns())
        self.call(code=3)
        (folder / "result.tmp").unlink()
        finish(folder, header, dict(EMPTY, status="FAILED", partial=False, exit_status=1),
               time.monotonic_ns())
        self.call(code=1)
        with self.assertRaises(FileExistsError):
            finish(folder, header, dict(EMPTY, status="PASS", partial=False, exit_status=0),
                   time.monotonic_ns())
        self.call(code=1)

    def test_purge(self):
        then = time.time_ns() - RETENTION_NS - 10**9
        old = self.record(start_ns=then, end_ns=then)
        recent = self.record(seq=2)
        pending, _ = begin(self.state, self.expected())
        foreign = self.record(seq=3, start_ns=then, end_ns=then)
        os.link(foreign, self.base / "linked")
        self.assertEqual(self.call(op="purge")["scope"]["run_ids"], [old.parent.name])
        self.call("--delete", recent.parent.name, op="purge", code=2)
        self.call("--delete", old.parent.name, op="purge")
        self.assertFalse(old.exists())
        self.assertTrue(foreign.exists() and recent.exists() and pending.exists())

    def test_unsupported_state(self):
        (self.state / "v2").mkdir(parents=True)
        for op in ["verify", "run", "purge"]:
            self.call(op=op, code=4)
        self.assertFalse((self.state / "v1").exists())

    def test_external_scope(self):
        for tool in ("assertguard", "deployproof"):
            check = dict(kind=tool, tool_version="1.0", profile_digest="a" * 64)
            report = dict(schema_version=1, product=tool, operation="run", run_id="nonce",
                          snapshot_digest="snapshot", tool_version="1.0", profile_digest="a" * 64,
                          verdict="PASS", coverage_complete=True)
            self.assertEqual(independent(report, check, "nonce", "snapshot", 0)["status"], "PASS")
            for change in [dict(operation="plan"), dict(snapshot_digest="old"), dict(run_id="old"),
                           dict(coverage_complete=False), dict(schema_version=2), dict(verdict="FAIL")]:
                with self.assertRaises(Invalid):
                    independent(dict(report, **change), check, "nonce", "snapshot", 0)

    def test_evidence_privacy(self):
        path = self.record()
        data = json.loads(path.read_text())
        self.assertNotIn("argv", data)
        self.assertNotIn(str(self.root), path.read_text())
        self.assertNotIn("original", path.read_text())
