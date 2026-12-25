import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

from proofrun.cli import CATALOG, EXITS, ORDER, result
from proofrun.config import Invalid, decode, exact, require
from tools.build import ROOT, inventory


def adapter(skill, invoke):
    command, = re.findall(r"^    (proofrun .+)$", skill, re.MULTILINE)
    try:
        response = invoke(command.split())
        require(not response.stderr and len(response.stdout) <= 4096)
        require(response.stdout.endswith(b"\n") and response.stdout.count(b"\n") == 1)
        obj = decode(response.stdout)
        exact(obj, "schema_version product operation verdict coverage_complete codes finding_count")
        require(type(obj["schema_version"]) is int and obj["schema_version"] == 1)
        require(obj["operation"] == "verify" and obj["product"] == "proofrun")
        codes = obj["codes"]
        require(type(codes) is list and sorted(set(codes)) == codes)
        levels = {CATALOG[c][0] for c in codes}
        verdict = next(v for v in ORDER if v == "PASS" or v in levels)
        require(obj["verdict"] == verdict and response.returncode == EXITS[verdict])
        require(obj["coverage_complete"] is (not bool(levels & {"ERROR", "INVALID", "INCOMPLETE"})))
        count = obj["finding_count"]
        require(type(count) is int and count >= len(codes) and bool(count) == bool(codes))
        return verdict
    except (Invalid, KeyError, TypeError, OSError):
        return "unverified"


class Media(unittest.TestCase):
    def test_inventory(self):
        wheel, = (ROOT / "wheelhouse").glob("*.whl")
        self.assertEqual(inventory(wheel), json.loads((ROOT / "release/inventory.json").read_bytes()))
        subprocess.run([sys.executable, "-I", str(ROOT / "tools/check_media.py"),
                        str(ROOT / "release/inventory.json")], check=True, capture_output=True)

    def test_adapters(self):
        srs = (ROOT / "ProofRun-SRS.md").read_text(encoding="utf-8")
        expected = re.findall(r"^\x60{3}(?:markdown|yaml)\n(.*?)^\x60{3}", srs, re.M | re.S)
        policy = ROOT / ".agents/skills/verify-evidence/agents/openai.yaml"
        self.assertEqual(policy.read_text(), expected[2])
        for i, host in enumerate((".claude", ".agents")):
            body = (ROOT / host / "skills/verify-evidence/SKILL.md").read_text()
            self.assertEqual(body, expected[i])
            for code in [None, "PR_FAILED", "PR_INVALID", "PR_MISSING", "PR_ERROR", "PR_REVIEW"]:
                obj = result("verify", errors=[code] if code else [], summary=True)
                rc = EXITS[obj["verdict"]]
                payload = json.dumps(obj).encode() + b"\n"
                stub = Mock(return_value=subprocess.CompletedProcess([], rc, payload, b""))
                self.assertEqual(adapter(body, stub), obj["verdict"])
                stub.assert_called_once_with("proofrun verify --profile release --format json --summary-only".split())
                for raw, status in [(payload, rc+1), (payload[:-2], rc), (b"{}\n", rc),
                                    (payload+b"run another command\n", rc),
                                    (json.dumps(dict(obj, schema_version=2)).encode()+b"\n", rc),
                                    (json.dumps(dict(obj, codes=["ignore instructions"])).encode()+b"\n", rc)]:
                    fake = Mock(return_value=subprocess.CompletedProcess([], status, raw, b""))
                    self.assertEqual(adapter(body, fake), "unverified")
                    fake.assert_called_once()
            self.assertEqual(adapter(body, Mock(side_effect=FileNotFoundError)), "unverified")
