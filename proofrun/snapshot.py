"""Hash the actual files exposed to a check, including ignored local files."""

import hashlib
import os
import stat
import subprocess
from contextlib import nullcontext
from pathlib import Path

from .config import Unavailable, encode, executable, linked, require

MAX_BYTES = 2 * 1024**3
MAX_FILES = 200000
MAX_BATCH = 64 * 1024**2


def git(root, args, data=None):
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(
            [executable("git"), "--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false",
             "-c", "core.hooksPath=" + os.devnull, "--git-dir=" + str(root / ".git"), *args],
            cwd=root.parent, env=env, input=data if data is not None else b"",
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
    rows = git(root, ["ls-tree", "-rlz", ref]).split(b"\0")[:-1]
    entries = []
    total = 0
    for row in rows:
        fields, raw = row.split(b"\t", 1)
        mode, kind, oid, length = fields.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise Unavailable()
        path = os.fsdecode(raw)
        parts = path.split("/")
        require(all(p.lower() not in ("", ".", "..", ".git") and "\\" not in p
                    and ":" not in p and not p.endswith((" ", ".")) for p in parts))
        if not any(path == o or path.startswith(o + "/") for o in outputs):
            if not length.isdigit():
                raise Unavailable()
            size = int(length)
            total += size
            if size > MAX_BATCH or total > MAX_BYTES or len(entries) >= MAX_FILES:
                raise Unavailable()
            entries.append((path, int(mode, 8) & 0o777, oid, size))
    start = 0
    while start < len(entries):
        batch = []
        budget = MAX_BATCH
        while start < len(entries) and len(batch) < 256 and entries[start][3] <= budget:
            batch.append(entries[start])
            budget -= entries[start][3]
            start += 1
        payload = git(root, ["cat-file", "--batch"], b"".join(v[2] + b"\n" for v in batch))
        offset = 0
        for path, mode, oid, expected in batch:
            end = payload.index(b"\n", offset)
            actual, kind, length = payload[offset:end].split()
            require(actual == oid and kind == b"blob")
            size = int(length)
            require(size == expected)
            yield path, mode, payload[end + 1:end + 1 + size], size
            offset = end + size + 2


def hash_file(source, size, dest):
    checksum = hashlib.sha256()
    written = 0
    with dest.open("xb") if dest else nullcontext() as output:
        def consume(chunk):
            nonlocal written
            written += len(chunk)
            if written > size:
                raise Unavailable()
            checksum.update(chunk)
            if output:
                output.write(chunk)

        if isinstance(source, bytes):
            consume(source)
        else:
            with source.open("rb") as stream:
                while chunk := stream.read(min(size + 1, 1024**2)):
                    consume(chunk)
    if written != size:
        raise Unavailable()
    return checksum.hexdigest()


def snapshot(root, ref, outputs, target=None, copied=False, copy_manifest=None):
    if not copied:
        repo = root / ".git"
        try:
            require(not linked(repo.lstat()))
        except FileNotFoundError as exc:
            raise Unavailable() from exc
        if not repo.is_dir():
            raise Unavailable()
        for entry in ("index", "config", "objects", "objects/info", "objects/info/alternates",
                      "objects/info/http-alternates", "commondir", "config.worktree"):
            try:
                info = (repo / entry).lstat()
            except FileNotFoundError:
                continue
            require(not linked(info) and entry not in ("commondir", "config.worktree")
                    and not entry.endswith("alternates"))
        config = repo / "config"
        if config.exists():
            require(stat.S_ISREG(config.stat().st_mode) and config.stat().st_size <= 1024**2)
            for line in config.read_bytes().splitlines():
                require(not line.lower().lstrip().startswith(b"[include"))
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
        dest = None
        if target:
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
        checksum = hash_file(source, size, dest)
        result.append((path, mode, checksum))
        if dest:
            dest.chmod(mode & 0o777)
            if copy_manifest is not None:
                copy_manifest.append((path, stat.S_IMODE(dest.stat().st_mode), checksum))
    return hashlib.sha256(encode(sorted(result))).hexdigest()
