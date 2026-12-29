from datetime import datetime

from ava.agent import Agent
from ava.capabilities import Capability
from ava.config import Settings
from ava.permissions import Policy
from ava.provider import Ollama
from ava.registry import Registry

cfg = Settings()
reg = Registry(Policy(cfg, lambda *_: False))


@reg.tool(parallel=True, meta=Capability("calendrier", "horloge", "date", "locale", "lecture"))
def calendrier():
    """Lire le jour actuel du calendrier local."""
    return datetime.now().date().isoformat()


if __name__ == "__main__":
    a = Agent(reg, Ollama(cfg), print)
    output = a.ask("Lis le jour actuel avec l'outil calendrier.")
    print(output)
    assert output == calendrier()
