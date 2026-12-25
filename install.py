"""Per-user offline installer. No package index or administrator privileges."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

WINDOWS = os.name == "nt"
COMMAND = "proofrun.exe" if WINDOWS else "proofrun"


def check_media(media):
    inventory = json.loads((media / "release/inventory.json").read_bytes())
    for key, checksum in inventory.items():
        path = media / key
        if (not path.resolve().is_relative_to(media) or path.is_symlink()
                or hashlib.sha256(path.read_bytes()).hexdigest() != checksum):
            raise SystemExit("Invalid installation media. Obtain a verified release.")
    lock = (media / "release/requirements.lock").read_text().strip()
    match = re.fullmatch(r"proofrun-verifier==(\d+\.\d+\.\d+) --hash=sha256:([a-f0-9]{64})", lock)
    if not match:
        raise SystemExit("Unexpected lock file.")
    version, checksum = match.groups()
    key = f"wheelhouse/proofrun_verifier-{version}-py3-none-any.whl"
    if inventory.get(key) != checksum or list((media / "wheelhouse").iterdir()) != [media / key]:
        raise SystemExit("Missing or unexpected wheel.")
    return version, checksum


def windows_path(folder):
    import ctypes
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
        try:
            old, kind = winreg.QueryValueEx(env, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        if str(folder).casefold() not in old.casefold().split(";"):
            updated = (old.rstrip(";") + ";" if old else "") + str(folder)
            winreg.SetValueEx(env, "Path", 0, kind, updated)
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x1A, 0, "Environment", 2, 1500, None)


def install(media, prefix):
    version, checksum = check_media(media)
    if shutil.which("git") is None:
        raise SystemExit("Install Git locally first.")
    root = prefix or Path.home() / "ProofRun"
    root = root.expanduser().absolute()
    env = root / "venv"
    scripts = env / ("Scripts" if WINDOWS else "bin")
    bin_dir = root / "bin"
    launcher = bin_dir / COMMAND
    stamp = root / ".proofrun-wheel"
    if os.path.lexists(root):
        if (root.is_symlink() or not stamp.is_file() or stamp.read_text() != checksum
                or not launcher.is_file()):
            raise SystemExit("Destination exists. Use --prefix with a new directory.")
    else:
        root.mkdir(mode=0o700, parents=True)
        subprocess.run([sys.executable, "-I", "-m", "venv", str(env)], check=True)
        python = scripts / ("python.exe" if WINDOWS else "python")
        subprocess.run([str(python), "-I", "-m", "pip", "--isolated", "install",
                        "--no-index", "--no-deps", "--only-binary=:all:", "--require-hashes",
                        "--find-links", str(media / "wheelhouse"),
                        "-r", str(media / "release/requirements.lock")], check=True)
        bin_dir.mkdir()
        shutil.copy2(scripts / COMMAND, launcher)
        shutil.copytree(media / "examples", root / "examples")
        shutil.copy2(media / "release/OPERATIONS.md", root)
        stamp.write_text(checksum)
    output = subprocess.check_output([str(launcher), "--version"], text=True, timeout=30)
    if output.strip() != f"proofrun {version}":
        raise SystemExit("Failed version check.")
    if not prefix and WINDOWS:
        windows_path(bin_dir)
        print("Open a new terminal to use proofrun.")
    elif not prefix:
        local = Path.home() / ".local/bin"
        local.mkdir(parents=True, exist_ok=True)
        link = local / COMMAND
        if not os.path.lexists(link):
            link.symlink_to(launcher)
        if link.resolve() != launcher.resolve():
            print("An existing command was preserved. Use the full path below.")
        elif str(local) not in os.get_exec_path():
            print('Add to your shell profile: export PATH="$HOME/.local/bin:$PATH"')
    print(output.strip(), "installed at", launcher)
    print("Configure a trusted project profile using", root / "OPERATIONS.md")


def main():
    if sys.implementation.name != "cpython" or not (3, 11) <= sys.version_info[:2] <= (3, 14):
        raise SystemExit("Use CPython 3.11 through 3.14 with venv and pip.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, help="New directory. Skip user PATH and shell changes.")
    args = parser.parse_args()
    archive = Path(sys.argv[0]).resolve()
    if zipfile.is_zipfile(archive):
        with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(archive) as bundle:
            bundle.extractall(temp)
            install(Path(temp).resolve(), args.prefix)
    else:
        install(Path(__file__).resolve().parent, args.prefix)


if __name__ == "__main__":
    main()
