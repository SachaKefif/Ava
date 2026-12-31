"""Mesure des propositions de Qwen, sans effet réel."""

import json
import os
import time
from pathlib import Path
from statistics import median

import pytest

from ava.config import Settings
from ava.registry import Result
from ava.runtime import build
from ava.storage import Store


@pytest.mark.skipif(os.environ.get("AVA_PROBE") != "1", reason="évaluation du modèle local")
@pytest.mark.parametrize("corpus", ["natural", "validation_fr"])
def test_proposals(monkeypatch, tmp_path, corpus):
    cases = json.loads(Path(f"evaluation/{corpus}.json").read_text("utf8"))
    store = Store(tmp_path)
    a = build(Settings(temperature=0), store)
    store.save_routine("atelier de dessin", '[{"name":"calcul","arguments":{"expression":"3+4"}}]', a.reg)
    steps = []
    routes = []
    a.emit = lambda k, v: routes.append(str(v)) if k in {"route", "outcome"} else None

    def record(call, *args, **kwargs):
        try:
            values = a.reg.validate(call)
        except Exception:
            return Result(call.name, False, "", "invalid")
        action = values.get("action", values.get("info", values.get("nom", "")))
        if call.name in {"raccourci", "saisir"}:
            action = ""
        key = call.name + (":" + action.casefold() if action else "")
        if call.name == "volume" and action in {"up", "down", "set"}:
            key += ":" + str(values["valeur"])
        steps.append(key)
        if call.name == "observer_bureau":
            return Result(call.name, True, "", data={"fenetres": []})
        return Result(call.name, True, "")

    monkeypatch.setattr(a.reg, "execute", record)
    times = []
    n = 0
    for i, (query, *expected) in enumerate(cases, 1):
        if os.getenv("AVA_CASES") and str(i) not in os.environ["AVA_CASES"].split(","):
            continue
        steps.clear()
        routes.clear()
        a.history.clear()
        a.pending = None
        start = time.monotonic()
        result = a.ask(query)
        times.append(time.monotonic() - start)
        actual = [x for x in steps if x not in ("inspecter_interface", "observer_bureau")]
        ok = len(actual) == len(expected) and all(
            x == y or x.startswith(y + ":") for x, y in zip(actual, expected)
        )
        n += int(ok)
        print(i, ok, steps, round(times[-1], 2), "" if ok else (routes, result), flush=True)
    print(n, len(times), "median", round(median(times), 2))
    assert len(times) == len(cases) or os.getenv("AVA_CASES")
