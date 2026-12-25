"""Run inside the isolated image using its approved Python and pytest."""

import json
import os
import sys


class Events:
    def __init__(self):
        self.collected = []
        self.events = []
        self.filtered = False

    def pytest_collection_finish(self, session):
        self.collected = [item.nodeid for item in session.items]

    def pytest_deselected(self, items):
        self.filtered = True

    def pytest_runtest_logreport(self, report):
        self.events.append([report.nodeid, report.when, report.outcome])


def run():
    import pytest

    nonce, *paths = sys.argv[1:]
    observer = Events()
    sys.path.append(os.getcwd())
    status = pytest.main(["-p", "no:cacheprovider", "-o", "addopts=", *paths], plugins=[observer])
    with open("/report/result.json", "x", encoding="utf-8") as stream:
        json.dump(dict(run_id=nonce, collected=observer.collected,
                       events=observer.events, filtered=observer.filtered), stream)
    return int(status)


if __name__ == "__main__":
    raise SystemExit(run())
