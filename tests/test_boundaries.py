import contextlib
import io
import json
import os
import stat
import sys
from pathlib import Path
from unittest.mock import patch

from proofrun import cli
from proofrun.config import Invalid, decode
from proofrun.runner import EMPTY
from tests.test_verify import Project


class Boundaries(Project):
    def test_controlled_errors(self):
        for options in [["--help"], ["--profile", "another"], ["--unknown", "SECRET\x1b"],
                        ["--delete", "../x"]]:
            self.assertEqual(self.call("--summary-only", *options, code=2)["codes"], ["PR_INVALID"])
        with self.assertRaises(Invalid):
            decode(b'{"a":{"k":1,"k":2}}')
        with patch.object(sys, "stdout", None):
            self.assertEqual(cli.main(["verify", "--profile", "release"]), 4)
        with contextlib.redirect_stdout(io.StringIO()) as out, patch.object(sys, "stderr", None):
            self.assertEqual(cli.main(["verify", "--profile", "release"]), 3)
        self.assertIn("PR_MISSING", out.getvalue())

    def test_untrusted_git(self):
        with (self.root / ".git/config").open("a") as stream:
            stream.write('\n[include]\n path = ../foreign\n')
        self.call(code=2)
        self.assertFalse(self.state.exists())

    def test_links(self):
        try:
            Path("foreign").symlink_to(self.base / "config")
        except OSError:
            self.skipTest("no link privilege")
        self.call(code=2)
        Path("foreign").unlink()
        path = self.config / "profiles/release.json"
        path.rename(self.base / "other")
        path.symlink_to(self.base / "other")
        self.call(code=2)

    def test_remote_profile(self):
        os.environ["PROOFRUN_CONFIG"] = "//server/share"
        self.call(code=2)

    def test_modes(self):
        self.record()
        self.source.chmod(stat.S_IREAD)
        try:
            self.call(code=3)
        finally:
            self.source.chmod(stat.S_IREAD | stat.S_IWRITE)

    def test_input_limit(self):
        for _ in range(3):
            with patch("proofrun.snapshot.MAX_BYTES", 1):
                self.assertEqual(self.call(op="run", code=3)["codes"], ["PR_UNAVAILABLE"])
        self.assertFalse(self.state.exists())

    def test_unknown_record(self):
        path = self.record()
        data = json.loads(path.read_bytes())
        data["version"] = 99
        path.write_text(json.dumps(data))
        before = path.read_bytes()
        self.call(op="run", code=4)
        self.assertEqual(path.read_bytes(), before)

    def test_simultaneous_pass_cannot_mask_this_failure(self):
        def other(*args):
            self.record()
            return dict(EMPTY, exit_status=1, status="FAILED", partial=True)
        with patch("proofrun.record.execute", other):
            response = self.call(op="run", code=1)
        self.assertFalse(response["coverage_complete"])
        self.assertEqual(response["codes"], ["PR_FAILED", "PR_PARTIAL"])
        self.call()

    def test_incomplete_test_evidence(self):
        self.policy["checks"]["build"].update(kind="pytest", tests=["one", "two"],
                                              argv=["/bin/python", "-m", "pytest"])
        self.save()
        self.record(collected=1, executed=1, report_digest="a"*64)
        self.call(code=4)
