"""Blind first-step evaluation. No dispatch, no simulated observations or Windows changes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ava.agent import PROMPT
from ava.config import Settings
from ava.permissions import normal
from ava.routing import native_calls
from ava.runtime import build
from ava.storage import Store


def clean(value):
    return normal(value).removeprefix("https://").rstrip("/") if isinstance(value, str) else value


def score(expected, plan):
    remaining = list(plan)
    for name, args in expected:
        for i, (tool, values) in enumerate(remaining):
            if name == tool and all(clean(values.get(k)) == clean(v) for k, v in args.items()):
                remaining.pop(i)
                break
        else:
            return False
    return not remaining


def run():
    dataset = Path(__file__).parents[1] / "evaluation" / "actions.json"
    cases = json.loads(dataset.read_text(encoding="utf-8"))
    total = 0
    with TemporaryDirectory() as root:
        agent = build(Settings(roots=[]), Store(Path(root)))
        schemas = [t.spec() for t in agent.reg.tools.values()]
        for i, (text, expected) in enumerate(cases, 1):
            msg = agent.provider.chat(
                [dict(role="system", content=PROMPT), dict(role="user", content=text)], schemas
            )
            try:
                calls = native_calls(msg.get("tool_calls") or [])
                plan = [(call.name, agent.reg.validate(call)) for call in calls]
                hit = score(expected, plan)
                print(i, hit, plan, flush=True)
                total += int(hit)
            except Exception as error:
                print(i, "invalide", type(error).__name__, flush=True)
    print(total, "/", len(cases))


if __name__ == "__main__":
    run()
