from .agent import Agent
from .permissions import Policy
from .provider import Ollama
from .registry import Registry
from .tools import files, media, utilities, windows


def build(cfg, store, confirm=lambda *_: False, emit=lambda *_: None):
    registry = Registry(Policy(cfg, confirm))
    for module in (windows, media, files, utilities, store):
        module.install(registry)
    return Agent(registry, Ollama(cfg), emit, store)
