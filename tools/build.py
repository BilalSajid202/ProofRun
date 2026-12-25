"""Build the dependency-free wheel and inventory without downloading build tools."""

import base64
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wheel():
    src = ROOT / "proofrun"
    version = (src / "__init__.py").read_text().split('VERSION = "')[1].split('"')[0]
    info = f"proofrun_verifier-{version}.dist-info"
    files = {f"proofrun/{p.name}": p.read_bytes().replace(b"\r\n", b"\n")
             for p in sorted(src.glob("*.py"))}
    files[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.1\nName: proofrun-verifier\nVersion: {version}\n"
        "Summary: Verify local test evidence against a Git snapshot\n"
        "Requires-Python: >=3.11,<3.15\n"
        "Project-URL: Source, https://github.com/BilalSajid202/ProofRun\n"
        "Project-URL: Issues, https://github.com/BilalSajid202/ProofRun/issues\n"
        "Description-Content-Type: text/markdown\n\n"
        + (ROOT / "release/PYPI.md").read_text(encoding="utf-8")
    ).encode()
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[f"{info}/entry_points.txt"] = b"[console_scripts]\nproofrun = proofrun.cli:main\n"
    files[f"{info}/NOTICE"] = (ROOT / "release/NOTICE.md").read_bytes()
    rows = []
    for name, raw in files.items():
        value = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        rows.append(f"{name},sha256={value},{len(raw)}\n")
    files[f"{info}/RECORD"] = ("".join(rows) + f"{info}/RECORD,,\n").encode()
    out = ROOT / "wheelhouse" / f"proofrun_verifier-{version}-py3-none-any.whl"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w") as archive:
        for name, raw in files.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, raw)
    checksum = hashlib.sha256(out.read_bytes()).hexdigest()
    (ROOT / "release/requirements.lock").write_bytes(
        f"proofrun-verifier=={version} --hash=sha256:{checksum}\n".encode())
    return out


def inventory(product):
    paths = [product, ROOT / "README.md", ROOT / "ProofRun-SRS.md", ROOT / "tools/check_media.py"]
    paths.extend(ROOT / name for name in ("install.py", "Install-ProofRun.cmd", "install.sh"))
    for folder in ["examples", ".agents/skills/verify-evidence", ".claude/skills/verify-evidence",
                   "release"]:
        paths.extend(p for p in (ROOT / folder).rglob("*") if p.is_file() and p.name != "inventory.json")
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


if __name__ == "__main__":
    data = inventory(wheel())
    (ROOT / "release/inventory.json").write_bytes((json.dumps(data, indent=2, sort_keys=True) + "\n").encode())
