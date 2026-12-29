from unittest.mock import Mock

from ava.desktop.trace import Trace
from ava.tools import apps


def test_package_alias_and_refresh(monkeypatch):
    empty = []
    store = apps.App("Lecteur de musique", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")
    monkeypatch.setattr(apps, "_catalog", {})
    monkeypatch.setattr(apps, "installed", lambda: iter(empty))
    monkeypatch.setattr(apps, "app_path", lambda _: None)
    assert apps.catalog() == {}
    empty.append(store)
    assert apps.resolve("Spotify") == store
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
