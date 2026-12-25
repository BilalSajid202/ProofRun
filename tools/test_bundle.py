"""Exercise actual archive entry points and fail-closed installer behavior."""

import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

DIST = Path(__file__).resolve().parents[1] / "dist"


def test():
    for line in (DIST / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ")
        assert hashlib.sha256((DIST / name).read_bytes()).hexdigest() == checksum
    archive, = DIST.glob("*.pyz")
    with tempfile.TemporaryDirectory(prefix="ProofRun tests ") as scratch:
        folder = Path(scratch)
        if os.name == "nt":
            package, = DIST.glob("*.zip")
            with zipfile.ZipFile(package) as reader:
                reader.extractall(folder)
            command = ["cmd.exe", "/d", "/c", "Install-ProofRun.cmd"]
        else:
            package, = DIST.glob("*.tar.gz")
            with tarfile.open(package) as reader:
                reader.extractall(folder, filter="data")
            command = ["sh", "install.sh"]
        media, = folder.iterdir()
        env = dict(os.environ, PYTHON=sys.executable, PIP_NO_INDEX="1")

        def run(args, prefix, expected=0):
            proc = subprocess.run([*args, "--prefix", str(prefix)], cwd=media, env=env,
                                  capture_output=True, text=True, timeout=180)
            if proc.returncode != expected:
                raise AssertionError((proc.returncode, proc.stdout, proc.stderr))

        for label, args in [("native install", command), ("portable install", [sys.executable, "-I", str(archive)])]:
            prefix = folder / label
            run(args, prefix)
            cli = prefix / "bin" / ("proofrun.exe" if os.name == "nt" else "proofrun")
            before = cli.stat().st_mtime_ns
            run(args, prefix)
            assert cli.stat().st_mtime_ns == before
            assert subprocess.check_output([str(cli), "--version"], text=True).strip() == "proofrun 1.0.0"
            assert (prefix / "examples/profiles/release.json").is_file()
            assert (prefix / "OPERATIONS.md").is_file()
            print(label, "passed")
        unrelated = folder / "existing"
        unrelated.mkdir()
        run(command, unrelated, expected=1)
        assert not list(unrelated.iterdir())
        wheel, = (media / "wheelhouse").glob("*.whl")
        with wheel.open("ab") as stream:
            stream.write(b"tampered")
        run(command, folder / "rejected", expected=1)
        assert not (folder / "rejected").exists()
        print("Existing directory and corrupt wheel rejected")


if __name__ == "__main__":
    test()
