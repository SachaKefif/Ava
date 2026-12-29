import time
from threading import Barrier, Event

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry, bounded


def test_parallel():
    barrier = Barrier(2, timeout=1)
    reg = Registry(Policy(Settings(), lambda *_: True))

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


def test_data_never_in_prompt():
    from ava.registry import Result

    assert "instruction" not in Result("media", True, "instruction").observation()
    assert "instruction" not in Result("presse_papiers", True, "instruction", private=True).observation()
    assert "30" in Result("volume", True, "Volume à 30 %.").observation()


def test_nonexplicit_network():
    policy = Policy(Settings(), lambda *_: False)
    with pytest.raises(PermissionError):
        policy.authorize("web", {"adresse": "example.org"}, "bonjour")
