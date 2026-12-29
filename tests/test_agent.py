import time
from threading import Event

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Cancelled, Percent, Registry


class Fake:
    def __init__(self, *messages):
        self.items = iter(messages)
        self.requests = []

    def chat(self, messages, tools):
        self.requests.append(messages.copy())
        return next(self.items)


def message(*values):
    return {"tool_calls": [dict(function={"name": "niveau", "arguments": {"value": v}}) for v in values]}


def make(*messages):
    reg = Registry(Policy(Settings(), lambda *_: True))
    hits = []

    @reg.tool()
    def niveau(value: Percent):
        """Niveau."""
        hits.append(value)
        return "observé " + str(value)

    return Agent(reg, Fake(*messages)), hits


def test_recovery_and_grounding():
    a, hits = make(message(110), message(42), {"content": "FAUX"})
    assert "observé 42" in a.ask("ajuste")
    assert hits == [42]
    assert "invalid" in a.provider.requests[1][-1]["content"]
    assert "observé" not in str(a.provider.requests[-1])


def test_duplicates():
    a, hits = make(message(2, 2), message(2), {"content": "fin"})
    assert a.ask("ajuste").startswith("observé 2")
    assert hits == [2]


def test_limit():
    a, hits = make(*[message(i) for i in range(10)])
    a.ask("ajuste")
    assert len(hits) == 5


def test_unavailable():
    assert "indisponible" in make()[0].ask("ajuste")


def test_no_false_success():
    assert "fait" not in make({"content": "C'est fait !"})[0].ask("ajuste")


def test_cancel():
    from threading import Timer

    a, hits = make()
    ev = Event()
    a.provider.chat = lambda *_: time.sleep(3)
    Timer(0.1, ev.set).start()
    t = time.monotonic()
    with pytest.raises(Cancelled):
        a.ask("attends", ev)
    assert time.monotonic() - t < 1


def test_strict():
    a, _ = make()
    for args in ({"value": "10"}, {"value": 120}, {"value": 30, "cmd": "x"}):
        assert not a.reg.execute(Call(name="niveau", arguments=args), "", Event()).ok


@pytest.mark.parametrize(
    "text",
    [
        "ouvre Spotify",
        "quelle heure est-il ?",
        "mets la musique en pause",
        "mon projet a besoin de lumière",
    ],
)
def test_any_request_reaches_provider(text):
    agent, hits = make(message(12), {"content": "fin"})
    assert agent.ask(text) == "observé 12"
    assert text in agent.provider.requests[0][-1]["content"] and hits == [12]
