"""Native model can only access the read-only calculator for this test."""

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy
from ava.provider import Ollama
from ava.registry import Registry
from ava.tools import utilities

if __name__ == "__main__":
    cfg = Settings()
    reg = Registry(Policy(cfg, lambda *_: False))
    utilities.install(reg)
    a = Agent(reg, Ollama(cfg), print)
    print(
        a.ask(
            "Avec calcul, multiplie 12 par 4. Après le résultat, utilise encore calcul pour diviser le résultat obtenu par 3."
        )
    )
