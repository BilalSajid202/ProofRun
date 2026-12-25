"""Run from the installed interpreter with -I, never import the source package."""

import sys
import unittest
from importlib import metadata
from pathlib import Path

import proofrun

root = Path(__file__).resolve().parents[1]
installed = Path(proofrun.__file__).resolve()
distribution = metadata.distribution("proofrun-verifier")
if installed.is_relative_to(root) or installed != Path(
        distribution.locate_file("proofrun/__init__.py")).resolve():
    raise SystemExit("Run with the installed interpreter outside the repository.")
if distribution.version != proofrun.VERSION:
    raise SystemExit("Inconsistent distribution metadata")
print(f"Testing installed proofrun-verifier {proofrun.VERSION}", flush=True)
sys.path.append(str(root))
suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
if suite.countTestCases() == 0:
    raise SystemExit("No tests found")
raise SystemExit(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())
