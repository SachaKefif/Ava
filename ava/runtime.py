from . import integrations
from .agent import Agent
from .permissions import Policy
from .provider import Ollama
from .registry import Registry
from .tools import accessibility, browser, editing, files, media, utilities, windows


def build(cfg, store, confirm=lambda *_: False, emit=lambda *_: None, vision=None, *, confirm_local=False):
    registry = Registry(Policy(cfg, confirm, confirm_local=confirm_local))
    for module in (windows, media, files, utilities, accessibility, browser, editing, store, integrations):
        module.install(registry)
    if vision is not None:
        from .perception import install_vision

        install_vision(registry, vision)
    from .registry import Failure, Text

    @registry.tool()
    def clarifier(question: Text):
        """Si cible, quantité ou intention ambiguë, poser une seule question en français avant toute action. Terminer par ?"""
        if not question.endswith("?") or len(question) > 240:
            raise Failure("Formulez une question courte.")
        return question

    return Agent(registry, Ollama(cfg), emit, store)
