"""Trusted local configuration and shared input boundaries."""

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path


class Invalid(ValueError):
    pass


class Unavailable(Exception):
    pass


class Corrupt(Exception):
    pass


def require(condition):
    if not condition:
        raise Invalid()


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs))
        return result

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=lambda _: require(False))
    except (ValueError, RecursionError) as exc:
        raise Invalid() from exc


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def exact(obj, keys, optional=""):
    required = set(keys.split())
    require(type(obj) is dict and required <= obj.keys() <= required.union(optional.split()))


def matches(value, pattern):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def name(value):
    require(matches(value, r"[a-z][a-z0-9_-]{0,62}"))
    require(value.upper() not in {"AUX", "NUL", "PRN", "CON", *(
        f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10))})
    return value


def relative(value):
    require(matches(value, r"[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*"))
    require(not any(p.lower() in (".", "..", ".git") or p.endswith(".")
                    for p in value.split("/")))
    return value


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 1024)


def executable(command):
    """Never let Windows search the candidate directory for a host helper."""
    project = Path.cwd()
    filename = command + (".exe" if os.name == "nt" else "")
    for directory in os.get_exec_path():
        path = Path(directory) / filename
        if not path.is_absolute() or str(path).startswith(("//", "\\\\")):
            continue
        if not path.resolve().is_relative_to(project) and path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise Unavailable()


def local(path, project):
    require(path.is_absolute() and not str(path).startswith(("//", "\\\\")))
    require(".." not in path.parts and not path.is_relative_to(project))
    for part in [*reversed(path.parents), path]:
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        require(not linked(info))
    return path


def locations(root):
    require(not str(root).startswith(("//", "\\\\")))
    home = Path.home()
    base = (Path(os.environ.get("APPDATA", home / "AppData/Roaming")) if os.name == "nt"
            else home / "Library/Application Support" if sys.platform == "darwin"
            else Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")))
    config = local(Path(os.environ.get("PROOFRUN_CONFIG", base / "proofrun")), root)
    state = local(Path(os.environ.get("PROOFRUN_STATE", home / ".proofrun")), root)
    return config, state


def read(path, limit=65536):
    info = path.lstat()
    require(not linked(info) and stat.S_ISREG(info.st_mode) and info.st_size <= limit)
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit)
    return decode(raw)


def distinct(items, allow_empty=False):
    require(type(items) is list and (allow_empty or items))
    require(all(type(x) is str and x and x.isprintable() for x in items))
    require(len(items) == len(set(items)))
    return items


def validate_check(check):
    exact(check, "kind argv cwd environment", "timeout tests tool_version profile_digest")
    args = check["argv"]
    require(type(args) is list and args and all(
        type(x) is str and x and x.isprintable() for x in args))
    require(args[0].startswith("/"))
    relative(args[0][1:])
    name(check["environment"])
    if check["cwd"] != ".":
        relative(check["cwd"])
    timeout = check.setdefault("timeout", 600)
    require(type(timeout) is int and 1 <= timeout <= 86400)
    if check["kind"] in ("assertguard", "deployproof"):
        require("tests" not in check)
        require(matches(check.get("profile_digest"), "[a-f0-9]{64}"))
        require(matches(check.get("tool_version"), r"[0-9][a-zA-Z0-9.+_-]{0,62}"))
        return
    require("tool_version" not in check and "profile_digest" not in check)
    if check["kind"] == "pytest":
        require(len(args) >= 3 and args[1:3] == ["-m", "pytest"])
        for arg in args[3:]:
            relative(arg)
            require(not arg.startswith("-"))
        distinct(check["tests"])
    else:
        require(check["kind"] == "exit" and "tests" not in check)


def load(root, profile):
    config, state = locations(root)

    def get(folder, key):
        path = local(config / folder / (name(key) + ".json"), root)
        try:
            return read(path)
        except FileNotFoundError as exc:
            raise Invalid() from exc

    spec = get("profiles", profile)
    exact(spec, "ref required max_age_seconds policy")
    require(spec["ref"] == "WORKTREE" or matches(spec["ref"], r"[a-f0-9]{40}([a-f0-9]{24})?"))
    age = spec["max_age_seconds"]
    require(type(age) is int and 1 <= age <= 604800)
    requested = distinct(spec["required"])
    policy = get("policies", spec["policy"])
    exact(policy, "version image inventory required checks outputs")
    name(policy["version"])
    require(matches(policy["image"], r"sha256:[0-9a-f]{64}"))
    distinct(policy["inventory"])
    checks = policy["checks"]
    require(type(checks) is dict and set(distinct(policy["required"])) <= set(requested) <= checks.keys())
    for key, check in checks.items():
        name(key)
        validate_check(check)
    for path in distinct(policy["outputs"], True):
        relative(path)
    return spec, policy, state


def identity(spec, policy, key, snapshot):
    check = policy["checks"][key]
    return {
        "check_id": key, "snapshot_digest": snapshot,
        "policy_digest": digest([spec, policy]), "policy_version": policy["version"],
        "command_digest": digest([check["argv"], check["cwd"]]),
        "runtime_digest": digest([policy["image"], policy["inventory"], check["argv"][0]]),
        "environment": check["environment"],
        "tool_version": check.get("tool_version"),
        "profile_digest": check.get("profile_digest"),
        "scope_digest": digest([check["kind"], check.get("tests", [])]),
    }
