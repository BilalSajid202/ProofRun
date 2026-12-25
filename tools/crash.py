"""Run with an installed wheel. Simulate process loss during result publication."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from proofrun.config import identity, load
from proofrun.evidence import review
from proofrun.record import begin, finish
from proofrun.runner import EMPTY
from proofrun.snapshot import snapshot


def inputs():
    spec, policy, state = load(Path.cwd(), "release")
    current = snapshot(Path.cwd(), spec["ref"], policy["outputs"])
    return spec, policy, state, current


if sys.argv[1:] == ["child"]:
    spec, policy, state, current = inputs()
    folder, header = begin(state, identity(spec, policy, "unit", current))
    with (folder / "result.tmp").open("xb") as stream:
        stream.write(b'{"status":"PASS",')
        stream.flush()
        os.fsync(stream.fileno())
        os._exit(86)


script = Path(__file__).resolve()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    os.environ["PROOFRUN_CONFIG"] = str(script.parents[1] / "examples")
    os.environ["PROOFRUN_STATE"] = str(root / "state")
    previous = Path.cwd()
    try:
        (root / "project").mkdir()
        os.chdir(root / "project")
        subprocess.run(["git", "init", "-q"], check=True)
        spec, policy, state, current = inputs()
        folder, header = begin(state, identity(spec, policy, "unit", current))
        finish(folder, header, dict(EMPTY, status="PASS", partial=False, exit_status=0,
                                    collected=1, executed=1, report_digest="a" * 64), time.monotonic_ns())
        assert review(*inputs())["unit"] == "PASS"
        child = subprocess.run([sys.executable, "-I", str(script), "child"], timeout=30)
        assert child.returncode == 86
        assert review(*inputs())["unit"] == "INCOMPLETE"
        assert (folder / "result.json").exists()
        assert len(list(state.rglob("result.tmp"))) == 1
        print("Abrupt exit preserved the earlier record and blocked its reuse.")
    finally:
        os.chdir(previous)
