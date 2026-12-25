"""Compare the local media to an independently trusted inventory."""

import hashlib
import json
import sys
from pathlib import Path, PurePosixPath

root = Path(__file__).resolve().parents[1]
if len(sys.argv) != 2:
    raise SystemExit("Pass the path to a trusted copy of inventory.json")
files = json.loads(Path(sys.argv[1]).read_bytes())
if not files or not isinstance(files, dict):
    raise SystemExit("Missing inventory")
for key, expected in files.items():
    parts = PurePosixPath(key).parts
    if not parts or ".." in parts or "\\" in key or ":" in key or key.startswith("/"):
        raise SystemExit("Invalid inventory")
    item = root.joinpath(*parts)
    if (not item.resolve().is_relative_to(root) or item.is_symlink()
            or hashlib.sha256(item.read_bytes()).hexdigest() != expected):
        raise SystemExit("Media mismatch")
print(f"Verified {len(files)} files")
