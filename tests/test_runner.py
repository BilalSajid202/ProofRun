import json
import os
import threading
import unittest
from unittest.mock import patch

from proofrun.config import Invalid, Unavailable
from proofrun.runner import EMPTY, account
from tests.test_verify import Project


class Recorder(Project):
    def test_unavailable(self):
        with patch("proofrun.runner.docker", side_effect=Unavailable):
            self.call(op="run", code=3)
        self.call(code=3)

    def test_interrupt(self):
        self.record()
        with patch("proofrun.record.execute", side_effect=KeyboardInterrupt()):
            from proofrun.cli import main
            self.assertEqual(main(["run", "--profile", "release"]), 130)
        self.assertEqual(self.call(code=3)["codes"], ["PR_PARTIAL"])

    def test_mutation(self):
        def mutate(work, *args):
            (work / "code.py").write_text("tampered")
            return dict(EMPTY, status="PASS", exit_status=0, partial=False)
        with patch("proofrun.record.execute", mutate):
            self.call(op="run", code=4)
        self.call(code=4)

    def test_workspace_edit(self):
        def mutate(*args):
            self.source.write_text("new")
            return dict(EMPTY, status="PASS", exit_status=0, partial=False)
        with patch("proofrun.record.execute", mutate):
            self.assertEqual(self.call(op="run", code=3)["codes"], ["PR_STALE"])

    def test_account(self):
        report = dict(run_id="x", collected=["test"], filtered=False,
                      events=[["test", p, "passed"] for p in ("setup", "call", "teardown")])
        self.assertEqual(account(report, "x", ["test"], 0)["status"], "PASS")
        self.assertRaises(Invalid, account, report, "old", ["test"], 0)
        for altered in [dict(filtered=True), dict(events=[]), dict(events=[], collected=[])]:
            self.assertEqual(account(dict(report, **altered), "x", ["test"], 0)["status"], "INCOMPLETE")
        self.assertTrue(account(report, "x", ["test", "other"], 1)["partial"])

    def test_filters(self):
        self.policy["checks"]["build"].update(kind="pytest", tests=["a"],
                                              argv=["/bin/python", "-m", "pytest", "-k", "one"])
        self.save()
        self.call(op="run", code=2)


@unittest.skipUnless(os.getenv("PROOFRUN_TEST_IMAGE"), "requires staged Docker fixture")
class Docker(Project):
    def setUp(self):
        super().setUp()
        self.policy["image"] = os.environ["PROOFRUN_TEST_IMAGE"]
        self.check = self.policy["checks"]["build"]

    def test_exit(self):
        self.check.update(argv=["/usr/local/bin/python", "-c",
                                "import os; assert 'SECRET' not in os.environ; "
                                "assert os.listdir('/sys/class/net') == ['lo']; "
                                "assert not os.access('code.py', os.W_OK)"])
        self.save()
        self.call(op="run")
        self.call()
        self.check["argv"][-1] = "print('SECRET success');raise SystemExit(1)"
        self.save()
        self.assertNotIn("SECRET", str(self.call(op="run", code=1)))
        self.call(code=1)
        for path in self.state.rglob("*.json"):
            self.assertNotIn(b"SECRET", path.read_bytes())

    def test_edit_while_running(self):
        self.check.update(argv=["/bin/sleep", "2"])
        self.save()
        from proofrun.runner import docker
        threads = []

        def observe(folder, *args, **kwargs):
            if args[0] == "wait":
                edit = threading.Timer(0.2, self.source.write_bytes, args=(b"modified",))
                threads.append(edit)
                edit.start()
            return docker(folder, *args, **kwargs)

        with patch("proofrun.runner.docker", observe):
            result = self.call(op="run", code=3)
        for thread in threads:
            thread.join()
        self.assertEqual(result["codes"], ["PR_STALE"])

    def test_faults(self):
        for argv, code in [(["/missing"], 3), (["/bin/sleep", "8"], 3),
                           (["/usr/local/bin/python", "-c", "import os;os.kill(os.getpid(),9)"], 1)]:
            self.check.update(argv=argv, timeout=2)
            self.save()
            self.call(op="run", code=code)
            records = [json.loads(p.read_bytes()) for p in self.state.rglob("result.json")]
            latest = max(records, key=lambda row: row["start_ns"])
            self.assertEqual(latest["timed_out"], argv[0] == "/bin/sleep")
            if code == 1:
                self.assertEqual(latest["exit_status"], 137)

    def test_pytest(self):
        self.check.update(kind="pytest", argv=["/usr/local/bin/python", "-m", "pytest"],
                          tests=["test_one.py::test_a"])
        self.save()
        for body, code in [("pass", 0), ("assert False", 1), ("import pytest; pytest.skip()", 3)]:
            (self.root / "test_one.py").write_text("def test_a(): " + body)
            self.call(op="run", code=code)
            self.call(code=code)
        (self.root / "test_one.py").write_text("def test_b(): pass")
        self.call(op="run", code=3)
        (self.root / "test_one.py").write_text("")
        self.call(op="run", code=3)
