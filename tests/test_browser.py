from threading import Event
from time import monotonic
from unittest.mock import Mock

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy, confirmation_text
from ava.registry import Call, Evidence, Failure, Registry
from ava.tools import apps, browser


def test_only_registered_local_programs(tmp_path, monkeypatch):
    exe = tmp_path / "Inventaire.exe"
    exe.touch()
    assert apps.local_exe(str(exe)) == str(exe)
    for value in (
        str(exe) + " /q",
        str(exe) + ":stream",
        r"\\host\share\x.exe",
        r"C:\Windows\System32\cmd.exe",
    ):
        assert not apps.local_exe(value)
    item = apps.App("Éditions Inventaire Pro", str(exe), "Windows", str(exe))
    catalog = {"editions inventaire pro": item}
    monkeypatch.setattr(apps, "catalog", lambda **kw: catalog)
    assert apps.resolve("inventaire") == item
    with pytest.raises(Failure):
        apps.resolve(str(exe))
    catalog["inventaire test"] = apps.App("Inventaire Test", "Other")
    with pytest.raises(Failure):
        apps.resolve("inventaire")


def test_tab_ambiguity():
    rows = [({"titre": x}, None) for x in ("Rapport", "Rapport final", "Compte-rendu")]
    assert browser.unique(rows, "rapport") == rows[0]
    with pytest.raises(Failure):
        browser.unique(rows, "rapp")
    with pytest.raises(Failure):
        browser.unique(rows, "inconnu")


def test_tab_close_needs_permission():
    confirm = Mock(return_value=False)
    policy = Policy(Settings(), confirm)
    args = dict(action="activer", titre="Document", navigateur="chrome")
    policy.authorize("onglet", args, "objectif")
    confirm.assert_not_called()
    args["action"] = "fermer"
    with pytest.raises(PermissionError):
        policy.authorize("onglet", args, "objectif")
    assert "Document" in confirmation_text(*confirm.call_args.args)


def test_no_forged_or_stale_link():
    args = {"titre": "Détails"}
    url = "https://example.org"
    target = ("Détails", url + "/article", (10,))
    scope = dict(links=(100, url, (4,), [target], monotonic() + 10))
    assert browser.link_preview(scope, args)["destination"] == target[1]
    for choices, expiry in [([], 10), ([target, target], 10), ([target], -2)]:
        with pytest.raises(Failure):
            browser.link_preview(dict(links=(100, url, (4,), choices, monotonic() + expiry)), args)


def test_link_needs_live_target_and_permission():
    confirm = Mock(return_value=False)
    r = Registry(Policy(Settings(), confirm))
    browser.install(r)
    call = Call(name="suivre_lien", arguments={"titre": "A"})
    assert not r.execute(call, "test", Event()).ok
    confirm.assert_not_called()
    scope = dict(
        links=(1, "https://example.org", (2,), [("A", "https://example.org/news", (3,))], monotonic() + 10)
    )
    assert r.execute(call, "test", Event(), scope=scope).code == "denied"
    assert "https://example.org/news" in confirmation_text(*confirm.call_args.args)


def test_new_page_can_be_read_after_navigation():
    reg = Registry(Policy(Settings(), lambda *_: True))

    @reg.tool()
    def onglets():
        """Lire les onglets."""
        return Evidence("lecture", {"onglets": []})

    @reg.tool()
    def onglet():
        """Changer d’onglet."""
        return "activé"

    a = Agent(reg, None)
    scope, seen = {}, set()

    def call(name):
        return a.batch([Call(name=name)], "test", Event(), seen, False, scope)

    assert call("onglets") and not call("onglets")
    assert call("onglet") and call("onglets")
