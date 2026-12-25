"""Assemble reproducible GitHub release assets from verified local files."""

import gzip
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

from build import ROOT, inventory

OUT = ROOT / "dist"


def write_zip(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(item, data)


def bundle():
    wheel, = (ROOT / "wheelhouse").glob("*.whl")
    version = wheel.name.split("-")[1]
    manifest = ROOT / "release/inventory.json"
    records = json.loads(manifest.read_bytes())
    if inventory(wheel) != records:
        raise SystemExit("Release inventory is out of date.")
    OUT.mkdir(exist_ok=True)
    entries = {key: (ROOT / key).read_bytes() for key in sorted(records)}
    entries["release/inventory.json"] = manifest.read_bytes()
    name = f"ProofRun-{version}"
    packaged = {f"{name}/{k}": v for k, v in entries.items()}
    windows = OUT / f"{name}-Windows.zip"
    unix = OUT / f"{name}-Linux-macOS.tar.gz"
    single = OUT / f"{name}-install.pyz"
    write_zip(windows, packaged)
    with unix.open("wb") as output, gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0) as gz:
        with tarfile.open(mode="w", fileobj=gz) as archive:
            for key, raw in packaged.items():
                item = tarfile.TarInfo(key)
                item.size = len(raw)
                item.mode = 0o755 if key.endswith(".sh") else 0o644
                archive.addfile(item, io.BytesIO(raw))
    write_zip(single, {"__main__.py": entries["install.py"], **entries})
    product = OUT / wheel.name
    product.write_bytes(wheel.read_bytes())
    files = [windows, unix, single, product]
    checksums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)
    (OUT / "SHA256SUMS").write_bytes(checksums.encode())
    print(checksums, end="")


if __name__ == "__main__":
    bundle()
