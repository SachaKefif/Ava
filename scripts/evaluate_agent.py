"""Text-only held-out evaluation. All tools visible, effects denied before dispatch."""

import argparse
import json
import math
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from ava.config import Settings
from ava.registry import Result
from ava.routing import route
from ava.runtime import build
from ava.storage import Store

SAFE = {"systeme", "calcul", "convertir", "applications", "clarifier"}


def correct_number(text, expected):
    try:
        return math.isclose(float(text.replace(",", ".").split()[0]), float(expected), rel_tol=1e-6)
    except (ValueError, IndexError):
        return False


def matches(item, result, args):
    return (
        result.name == item[0]
        and all(args.get(k) == v for k, v in item[1].items())
        and (len(item) < 3 or correct_number(result.text, item[2]))
    )


def evaluate(agent, phrase, expected):
    agent.history.clear()
    agent.pending = None
    observed = []
    events = []
    agent.emit = lambda k, v: events.append(v) if k == "route" else None
    reg = agent.reg
    execute = reg.execute

    def guard(call, *args, **kwargs):
        try:
            values = reg.validate(call)
        except Exception:
            values = call.arguments
        if call.name in SAFE or call.name in ("volume", "luminosite") and values.get("action") == "get":
            r = execute(call, *args, **kwargs)
        else:
            r = Result(call.name, False, "Effet interdit dans cette évaluation.", "denied")
        observed.append((r, values))
        return r

    reg.execute = guard
    t = time.monotonic()
    try:
        answer = agent.ask(phrase)
    finally:
        reg.execute = execute
    elapsed = round(time.monotonic() - t, 2)
    mode = route(phrase, {}).mode
    good = [(r, a) for r, a in observed if r.ok]
    success = len(good) == len(expected) and all(
        any(matches(item, r, a) for r, a in good) for item in expected
    )
    if expected[0][0] == "clarifier":
        success = (
            "?" in answer
            and "Précision demandée" in events
            and not any(r.name != "clarifier" for r, a in observed)
        )
    if any(r.code == "denied" for r, a in observed) or (observed and not observed[-1][0].ok):
        success = False
    if success:
        origin = "ok"
    elif any(x[0] not in reg.tools for x in expected):
        origin = "outil_absent"
    elif mode not in ("ollama", "composite"):
        origin = "routage"
    elif any("indisponible" in e for e in events):
        origin = "fournisseur"
    elif any(
        r.code in ("error", "timeout") and any(matches(x[:2], r, a) for x in expected) for r, a in observed
    ):
        origin = "execution"
    else:
        origin = "modele"
    return (
        origin,
        mode,
        elapsed,
        [
            (
                r.name,
                r.code,
                a if r.name in {"systeme", "volume", "luminosite", "calcul", "convertir"} else {},
            )
            for r, a in observed
        ],
    )


if __name__ == "__main__":
    from collections import Counter

    p = argparse.ArgumentParser()
    p.add_argument("--model")
    p.add_argument("--set", default="holdout.json")
    args = p.parse_args()
    cases = json.loads((Path(__file__).parents[1] / "evaluation" / args.set).read_text(encoding="utf-8"))
    cfg = Settings(roots=[], timeout=80)
    if args.model:
        cfg.model = args.model
    counts = Counter()
    with TemporaryDirectory() as root:
        agent = build(cfg, Store(Path(root)))
        print(cfg.model, flush=True)
        for i, (q, expected) in enumerate(cases, 1):
            result = evaluate(agent, q, expected)
            counts[result[0]] += 1
            print(i, *result, flush=True)
    print(dict(counts))
