"""Measure routing including registry argument validation. No effects or model calls."""

import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from ava.commands import direct
from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry
from ava.tools import files, media, windows


def dataset():
    rows = json.loads(
        (Path(__file__).resolve().parents[1] / "tests/intents.json").read_text(encoding="utf-8")
    )
    for row in rows:
        expected = [Call(name=n, arguments=a) for n, a in row["calls"]]
        for phrase in row["fr"]:
            yield phrase, expected


def registry():
    reg = Registry(Policy(Settings(), lambda *_: False))
    for module in (windows, media, files):
        module.install(reg)
    return reg


def run(rounds=30):
    reg = registry()
    rows = list(dataset())
    assert len({q for q, _ in rows}) == len(rows) >= 100
    failed = []
    times = []
    for i in range(rounds + 1):
        for q, c in rows:
            t = perf_counter_ns()
            got = direct(q)
            actual = [(x.name, reg.validate(x)) for x in got]
            if i:
                times.append((perf_counter_ns() - t) / 1000)
            elif actual != [(x.name, reg.validate(x)) for x in c]:
                failed.append((q, actual))
    print(
        "fr",
        len(rows) - len(failed),
        "/",
        len(rows),
        "median us",
        round(median(times), 2),
        "p95 us",
        round(quantiles(times, n=100)[94], 2),
    )
    for q, a in failed:
        print("MISS", q, "=>", a)


if __name__ == "__main__":
    run()
