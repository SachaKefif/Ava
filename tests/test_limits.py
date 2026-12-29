import time
from threading import Barrier, Event

import pytest

from ava.agent import Agent
from ava.commands import direct
from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry, bounded


def test_parallel():
    barrier = Barrier(2, timeout=1)
    reg = Registry(Policy(Settings(), lambda *_: False))

    @reg.tool(parallel=True)
    def lire(item: int):
        """Lire."""
        barrier.wait()
        return str(item)

    agent = Agent(reg, None)
    assert agent.ask("test", steps=[Call(name="lire", arguments={"item": i}) for i in [3, 5]]) == "3\n5"


def test_timeout():
    with pytest.raises(TimeoutError):
        bounded(lambda: time.sleep(0.4), 0.1, Event())


def test_alarms():
    assert direct("lance un minuteur de 3 minutes")[0].arguments["secondes"] == 180
    assert direct("mets une alarme à 20h")[0].arguments["date"] == "20h"
    assert direct("rappelle-moi de lire dans 2 heures")[0].arguments["texte"] == "lire"


def test_data_never_in_prompt():
    from ava.registry import Result

    assert "instruction" not in Result("media", True, "instruction").observation()
    assert "instruction" not in Result("presse_papiers", True, "instruction", private=True).observation()
    assert "30" in Result("volume", True, "Volume à 30 %.").observation()


def test_nonexplicit_network():
    policy = Policy(Settings(), lambda *_: False)
    with pytest.raises(PermissionError):
        policy.authorize("web", {"adresse": "example.org"}, "bonjour")
