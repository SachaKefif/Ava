import time
from threading import Event

import pytest

from ava.agent import Agent
from ava.commands import direct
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
    reg = Registry(Policy(Settings(), lambda *_: False))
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
    a, hits = make(message(2, 2), message(2))
    assert a.ask("ajuste") == "observé 2"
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


@pytest.mark.parametrize(
    "request_text,names",
    [
        ("OK Ava, ouvre Spotify.", "ouvrir_application"),
        ("Ok Ava, Ouvres Spotify", "ouvrir_application"),
        ("OK Ava, mets la musique en pause.", "media"),
        ("OK Ava, baisse la luminosité", "luminosite"),
        ("OK Ava, baisse le volume à 30 %.", "volume"),
        ("OK Ava, quelle musique est en cours ?", "media"),
        ("OK Ava, ouvre Visual Studio Code et la calculatrice.", "ouvrir_application ouvrir_application"),
        ("OK Ava, ouvre fifa.fr.", "web"),
        ("OK Ava, trouve mon dernier CV.", "chercher_fichiers"),
        ("OK Ava, combien de batterie me reste-t-il ?", "systeme"),
        ("OK Ava, rappelle-moi de travailler dans 30 minutes.", "rappel"),
        ("OK Ava, souviens-toi que je préfère les réponses courtes.", "memoriser"),
        ("OK Ava, quel est mon GPU?", "systeme"),
        (
            "ouvre Spotify, baisse le volume à 30 % et lance Visual Studio Code",
            "ouvrir_application volume ouvrir_application",
        ),
        ("piste suivante", "media"),
        ("piste précédente", "media"),
        ("reprends la musique", "media"),
        ("coupe le son", "volume"),
        ("remets le son", "volume"),
    ],
)
def test_command(request_text, names):
    assert [c.name for c in direct(request_text)] == names.split()


def test_strict():
    a, _ = make()
    for args in ({"value": "10"}, {"value": 120}, {"value": 30, "cmd": "x"}):
        assert not a.reg.execute(Call(name="niveau", arguments=args), "", Event()).ok
