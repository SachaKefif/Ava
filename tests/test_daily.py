from threading import Event
from unittest.mock import Mock

import pytest

from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Failure, Registry
from ava.tools import apps, media


def test_registered_game_title_and_short_name(monkeypatch):
    item = apps.App("Dune & Flotte", "Fournisseur!Jeu")
    catalog = {"dune & flotte": item}
    monkeypatch.setattr(apps, "catalog", lambda **kw: catalog)
    assert apps.resolve("Dune") == item
    assert apps.resolve("Dune & Flotte") == item
    catalog["dune terres"] = apps.App("Dune Terres", "Fournisseur!Autre")
    with pytest.raises(Failure):
        apps.resolve("Dune")
    with pytest.raises(Failure):
        apps.resolve("Dune & cmd.exe")


def test_media_session_pinned_after_pause(monkeypatch):
    calls = []

    async def player(action, lecteur="", resolve_only=False):
        if resolve_only:
            return lecteur or ("Session2" if calls else "Session1")
        calls.append((action, lecteur))
        return "ok"

    monkeypatch.setattr(media, "session_action", player)
    approve = Mock(return_value=True)
    r = Registry(Policy(Settings(), approve))
    media.install(r)
    for action in ("pause", "play"):
        assert r.execute(Call(name="media", arguments={"action": action}), "musique", Event()).ok
    assert calls == [("pause", "Session1"), ("play", "Session1")]
    assert approve.call_args.args[1]["lecteur"] == "Session1"
    assert approve.call_count == 2


def test_player_authorization_denied_no_effect(monkeypatch):
    async def player(action, lecteur="", resolve_only=False):
        assert resolve_only
        return "Lecteur"

    monkeypatch.setattr(media, "session_action", player)
    r = Registry(Policy(Settings(), lambda *_: False))
    media.install(r)
    assert r.execute(Call(name="media", arguments={"action": "next"}), "musique", Event()).code == "denied"
