"""Exercise the installed CLI against a fresh copy of the example project."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
cli = Path(sys.argv[1]).resolve()
image = os.environ["PROOFRUN_TEST_IMAGE"]
with tempfile.TemporaryDirectory() as temp:
    base = Path(temp).resolve()
    for folder in ["project", "profiles", "policies"]:
        shutil.copytree(root / "examples" / folder, base / folder)
    manifest = base / "policies/release-v1.json"
    policy = json.loads(manifest.read_bytes())
    policy["image"] = image
    manifest.write_text(json.dumps(policy))
    project = base / "project"
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    env = dict(os.environ, PROOFRUN_CONFIG=str(base), PROOFRUN_STATE=str(base / "state"))

    def check(op, expected):
        proc = subprocess.run([str(cli), op, "--profile", "release", "--format", "json",
                               "--summary-only"], cwd=project, env=env, capture_output=True,
                              timeout=180)
        print(proc.stdout.decode().strip())
        assert not proc.stderr and proc.returncode == expected
        return json.loads(proc.stdout)

    assert check("verify", 3)["codes"] == ["PR_MISSING"]
    check("run", 0)
    check("verify", 0)
    (project / "app.py").write_text("raise RuntimeError")
    assert check("verify", 3)["codes"] == ["PR_STALE"]
