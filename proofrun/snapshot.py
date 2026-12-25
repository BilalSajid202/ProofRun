"""Hash the actual files exposed to a check, including ignored local files."""

import hashlib
import os
import stat
import subprocess
import tempfile
from pathlib import Path

from .config import Unavailable, encode, linked, require

MAX_BYTES = 2 * 1024**3
MAX_FILES = 200000


def git(root, args, data=None):
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(
            ["git", "--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false",
             "-c", "core.hooksPath=" + os.devnull, "--git-dir=" + str(root / ".git"), *args],
            cwd=tempfile.gettempdir(), env=env, input=data if data is not None else b"",
            capture_output=True, check=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unavailable() from exc


def worktree(root, outputs, copied=False):
    index = b"" if copied else git(root, ["ls-files", "--stage", "-z"])
    modes = {}
    for row in index.split(b"\0")[:-1]:
        fields, path = row.split(b"\t", 1)
        mode, _, stage = fields.split()
        if mode == b"160000" or stage != b"0":
            raise Unavailable()
        modes[os.fsdecode(path)] = mode

    def walk(folder, prefix):
        with os.scandir(folder) as entries:
            for item in sorted(entries, key=lambda e: e.name):
                path = prefix + item.name
                if (path == ".git" and not copied) or path in outputs:
                    continue
                info = item.stat(follow_symlinks=False)
                require(item.name.lower() != ".git" and not linked(info))
                if stat.S_ISDIR(info.st_mode):
                    yield from walk(item.path, path + "/")
                else:
                    require(stat.S_ISREG(info.st_mode))
                    mode = stat.S_IMODE(info.st_mode)
                    if os.name == "nt" and modes.get(path) == b"100755":
                        mode |= 0o111
                    yield path, mode, Path(item.path), info.st_size
    yield from walk(root, "")


def revision(root, ref, outputs):
    if git(root, ["cat-file", "-t", ref]).strip() != b"commit":
        raise Unavailable()
    rows = git(root, ["ls-tree", "-rz", ref]).split(b"\0")[:-1]
    entries = []
    for row in rows:
        fields, raw = row.split(b"\t", 1)
        mode, kind, oid = fields.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise Unavailable()
        path = os.fsdecode(raw)
        parts = path.split("/")
        require(all(p.lower() not in ("", ".", "..", ".git") and "\\" not in p
                    and ":" not in p and not p.endswith((" ", ".")) for p in parts))
        if not any(path == o or path.startswith(o + "/") for o in outputs):
            entries.append((path, int(mode, 8) & 0o777, oid))
    for start in range(0, len(entries), 256):
        batch = entries[start:start + 256]
        payload = git(root, ["cat-file", "--batch"], b"".join(v[2] + b"\n" for v in batch))
        offset = 0
        for path, mode, oid in batch:
            end = payload.index(b"\n", offset)
            actual, kind, length = payload[offset:end].split()
            require(actual == oid and kind == b"blob")
            size = int(length)
            yield path, mode, payload[end + 1:end + 1 + size], size
            offset = end + size + 2


def snapshot(root, ref, outputs, target=None, copied=False):
    if not copied:
        repo = root / ".git"
        if not repo.is_dir() or linked(repo.lstat()):
            raise Unavailable()
    if copied:
        entries = worktree(root, set(), copied=True)
    elif ref == "WORKTREE":
        entries = worktree(root, set(outputs))
    else:
        entries = revision(root, ref, outputs)
    result = []
    total = 0
    for path, mode, source, size in entries:
        total += size
        if total > MAX_BYTES or len(result) >= MAX_FILES:
            raise Unavailable()
        raw = source if isinstance(source, bytes) else source.read_bytes()
        if len(raw) != size:
            raise Unavailable()
        result.append((path, mode, hashlib.sha256(raw).hexdigest()))
        if target:
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(raw)
            dest.chmod(mode & 0o777)
    return hashlib.sha256(encode(sorted(result))).hexdigest()


