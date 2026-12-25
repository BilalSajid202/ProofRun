"""Preview completed, expired attempts. Delete only explicitly selected IDs."""

import time
import uuid

from .config import Invalid, linked, matches, read, require
from .evidence import check_store, directory, validate

RETENTION_NS = 30 * 86400 * 10**9


def eligible(folder, key, cutoff):
    try:
        directory(folder)
        files = {p.name for p in folder.iterdir()}
        if files not in ({"result.json"}, {"started.json", "result.json"}):
            return False
        for filename in files:
            info = (folder / filename).lstat()
            if linked(info) or info.st_nlink != 1:
                return False
        record = read(folder / "result.json")
        validate(record, key, folder.name)
        if "started.json" in files:
            header = read(folder / "started.json")
            validate(header, key, folder.name, complete=False)
            require(all(record[field] == value for field, value in header.items()))
        return record["end_ns"] < cutoff
    except (OSError, Invalid):
        return False


def purge(state, keys, selected):
    check_store(state)
    cutoff = time.time_ns() - RETENTION_NS
    expired = {}
    try:
        directory(state / "v1")
    except FileNotFoundError:
        require(not selected)
        return []
    for key in keys:
        parent = state / "v1" / key
        try:
            directory(parent)
        except FileNotFoundError:
            continue
        for folder in parent.iterdir():
            if matches(folder.name, "[0-9a-f]{32}") and eligible(folder, key, cutoff):
                require(folder.name not in expired)
                expired[folder.name] = folder
    if not selected:
        return sorted(expired)
    require(len(selected) == len(set(selected)) and set(selected) <= expired.keys())
    for run_id in selected:
        folder = expired[run_id]
        directory(folder.parent)
        require(eligible(folder, folder.parent.name, cutoff))
        trash = folder.with_name(".purging-" + uuid.uuid4().hex)
        folder.rename(trash)
        (trash / "result.json").unlink()
        (trash / "started.json").unlink(missing_ok=True)
        trash.rmdir()
    return sorted(selected)
