from unittest.mock import Mock

import pytest

from ava.agent import Agent
from ava.commands import direct
from ava.config import Settings
from ava.desktop.trace import Trace
from ava.permissions import Policy
from ava.registry import Registry
from ava.routing import route
from ava.tools import apps
from scripts.intent_benchmark import dataset, registry

BENCH = registry()


@pytest.mark.parametrize("text,expected", list(dataset()))
def test_corpus(text, expected):
    decision = route(text, {})
    assert decision.mode == ("direct" if len(expected) == 1 else "composite")
    assert [(c.name, BENCH.validate(c)) for c in decision.calls] == [
        (c.name, BENCH.validate(c)) for c in expected
    ]


@pytest.mark.parametrize(
    "command",
    [
        "N’ouvre pas Spotify",
        "ne lance jamais Spotify",
        "Don't launch Spotify",
        "S'il te plaît, ne baisse pas le volume",
        "Do not turn up the volume",
        "Annule la commande",
    ],
)
def test_negative(command):
    provider = Mock()
    agent = Agent(BENCH, provider)
    assert "aucune action" in agent.ask(command)
    provider.chat.assert_not_called()


@pytest.mark.parametrize(
    "command",
    [
        "Si j'ai de la batterie, lance Spotify",
        "What time is it in Tokyo?",
        "Quelle heure est-il à Montréal ?",
        "What time is the train?",
        "How do I launch Spotify?",
        "Ouvre Spotify et vérifie si j'ai reçu un courriel",
        "Spotify",
        "OK Ava",
        "Can you describe Spotify?",
        "Mets du jazz sur Spotify",
        "Lance un film sur Spotify",
        "Open Spotify if it isn't already open",
    ],
)
def test_no_partial_or_invented_local_action(command):
    assert not direct(command)


def test_composite_proposal_cannot_inject_or_drop_actions():
    reg = Registry(Policy(Settings(), lambda *_: False))
    actions = []

    @reg.tool()
    def ouvrir_application(nom: str):
        """Ouvrir."""
        actions.append(nom)
        return nom

    provider = Mock()
    provider.chat.return_value = {
        "tool_calls": [{"function": {"name": "ouvrir_application", "arguments": {"nom": "Discord"}}}]
    }
    a = Agent(reg, provider)
    a.ask("Lance Spotify puis ouvre la calculatrice")
    provider.chat.assert_called_once()
    assert actions == ["spotify", "calculatrice"]
    actions.clear()
    provider.chat.side_effect = ConnectionError()
    a.ask("Ouvre Spotify et la calculatrice")
    assert actions == ["spotify", "calculatrice"]


def test_single_no_model_for_all_requested_actions():
    reg = registry()
    provider = Mock()
    from ava.registry import Result

    reg.execute = Mock(return_value=Result("example", True, "observé"))
    a = Agent(reg, provider)
    from scripts.voice_audit import CASES

    for text, tool, slot in CASES:
        assert a.ask(text) == "observé"
        call = reg.execute.call_args.args[0]
        assert call.name == tool and slot in call.arguments.values()
    provider.chat.assert_not_called()


def test_package_alias_and_refresh(monkeypatch):
    empty = []
    store = apps.App("Lecteur de musique", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")
    monkeypatch.setattr(apps, "_catalog", {})
    monkeypatch.setattr(apps, "installed", lambda: iter(empty))
    monkeypatch.setattr(apps, "app_path", lambda _: None)
    assert apps.catalog() == {}
    empty.append(store)
    assert apps.resolve("Spotify Music") == store
    empty.append(apps.App("Calculator", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"))
    assert apps.resolve("calculatrice").title == "Calculator"


def test_activate_existing_without_relaunch(monkeypatch):
    monkeypatch.setattr(apps, "resolve", lambda _: apps.App("Spotify", "fake!Spotify"))
    monkeypatch.setattr(apps, "running_window", lambda key: 616)
    show = Mock(return_value="visible")
    activate = Mock()
    monkeypatch.setattr(apps, "show_existing", show)
    monkeypatch.setattr(apps, "activate_package", activate)
    assert apps.launch("spotify", lambda: None) == "visible"
    show.assert_called_once_with(616, "Spotify")
    activate.assert_not_called()


def test_private_trace_and_raw_attempts():
    from ava.registry import Result

    t = Trace()
    t.event("asr", ("Ouvrez Spotify", "fr"))
    t.event("asr", ("Ouvre Spotify", "fr"))
    t.event("request", "copie ce texte confidentiel")
    t.event("call", ("presse_papiers", {"texte": "confidentiel"}, True))
    t.event("tool", Result("presse_papiers", True, "secret privé", private=True))
    t.event("asr", ("mon mot de passe est xyz", "fr"))
    assert "Ouvrez Spotify" in t.text() and "Ouvre Spotify" in t.text()
    assert all(v not in t.text() for v in ("xyz", "confidentiel", "secret privé"))
