from dataclasses import replace
from threading import Event
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from ava.agent import Agent
from ava.audio.input import FRAME, Listener
from ava.audio.wake import Wake
from ava.capabilities import Capability, Discovery
from ava.config import Settings
from ava.perception import ui_message
from ava.permissions import Policy
from ava.registry import Call, Registry, Result, Unverified
from ava.tools import accessibility, utilities, windows
from ava.tools.accessibility import Target, resolve
from ava.verification import expect


def registry(approve=False):
    r = Registry(Policy(Settings(roots=[]), Mock(return_value=approve)))
    for module in (windows, utilities, accessibility):
        module.install(r)
    return r


def test_observation_before_activation_and_deduplication():
    d = Wake.__new__(Wake)
    d.cfg = Settings()
    d.decoder = Mock()
    d.decoder.AcceptWaveform.return_value = False
    d.decoder.PartialResult.return_value = '{"partial":"ok ava"}'
    d.verifier = Mock()
    d.verifier.score.return_value = (0.2, 100)
    d.reset()
    assert not any(d.feed(bytes(2560)) for _ in range(25))
    d.verifier.score.assert_called_once()
    d.reset()
    d.verifier.score.return_value = (0.9, 100)
    assert sum(d.feed(bytes(2560)) for _ in range(18)) == 1


def test_audio_inhibited_during_output():
    busy = Event()
    busy.set()
    listener = Listener(Settings(), Mock(), Mock(), busy)
    listener.active_mic = SimpleNamespace(integrated=True, bluetooth=False)
    listener.detector = Mock()
    listener.process([np.ones(FRAME)] * 36)
    listener.detector.feed.assert_not_called()
    listener.submit.assert_not_called()


def test_discovery_limits_native_tools_and_allows_expansion():
    class Brain:
        def select(self, text, catalog):
            assert "mathematiques" in catalog and "ordinateur" in catalog
            return dict(mode="agir", familles=["mathematiques"])

        def chat(self, messages, tools):
            names = {t["function"]["name"] for t in tools}
            if "systeme" not in names:
                assert "calcul" in names and "fermer" not in names
                return dict(
                    tool_calls=[dict(function=dict(name="decouvrir", arguments={"famille": "ordinateur"}))]
                )
            if messages[-1]["role"] == "tool":
                return {"content": "fin"}
            return dict(tool_calls=[dict(function=dict(name="systeme", arguments={"info": "heure"}))])

    a = Agent(registry(), Brain())
    assert " à " in a.ask("Consulte l’horloge.")


def test_extension_exposes_capability_without_command_rules():
    r = registry()
    meta = Capability("mesure", "capteur", "value", "lecture seule", "lecture")

    @r.tool(meta=meta)
    def mesure() -> str:
        """Observe."""
        return "17"

    d = Discovery(r)
    assert list(d.select(["mesure"])) == ["mesure"]
    assert "capteur" in r.tools["mesure"].spec()["function"]["description"]


def test_no_stale_confirmation(monkeypatch):
    reg = registry(True)
    monkeypatch.setattr("ava.verification.window_target", Mock(side_effect=[{"hwnd": 45}, {"hwnd": 46}]))
    effect = Mock()
    monkeypatch.setattr(windows.win32gui, "PostMessage", effect)
    r = reg.execute(Call(name="fermer", arguments={"nom": "Doc"}), "But", Event())
    assert r.code == "denied"
    effect.assert_not_called()
    preview = reg.policy.confirm.call_args.args[1]
    assert preview["objectif"] == "But" and preview["hwnd"] == 45


def test_expiring_approval(monkeypatch):
    from time import monotonic as now

    t = now()
    p = registry(True).policy
    with monkeypatch.context() as m:
        m.setattr("time.monotonic", Mock(side_effect=[t, t + 65]))
        with pytest.raises(PermissionError):
            p.authorize("capture", {}, "Image")


def test_request_scope_isolation():
    reg = registry(True)
    for scope in ({"closed": True}, {"objective": "ancien"}):
        assert (
            reg.execute(
                Call(name="calcul", arguments={"expression": "3"}), "nouveau", Event(), scope=scope
            ).code
            == "denied"
        )


def target(n):
    return Target(
        12,
        1,
        1,
        "form",
        "win",
        (n,),
        "case",
        str(n),
        ("basculer", "cliquer"),
        monotonic() + 120,
        (n, 1, n + 1, 2),
        "décoché",
    )


def test_plan_invalidated_on_unexpected_change():
    class Brain:
        calls = 0

        def effects(self, objective, payload, keys):
            self.calls += 1
            return keys[:2] if self.calls == 1 else ["terminer"]

    b = Brain()
    controls = {"aaaaaaaa": target(1), "bbbbbbbb": target(2)}
    scope = dict(controls=controls)
    reg = registry()
    first = ui_message(b, "objectif", scope, reg.tools)
    assert first["tool_calls"][0]["function"]["arguments"]["reference"] == "aaaaaaaa"
    controls["aaaaaaaa"] = replace(target(1), state="coché")
    controls["bbbbbbbb"] = replace(target(2), label="nouveau")
    assert ui_message(b, "objectif", scope, reg.tools)["content"] == "fin"
    assert b.calls == 2


@pytest.mark.parametrize("action", ["cliquer", "basculer", "taper", "executer"])
def test_no_replay_by_changing_interaction(action):
    with pytest.raises(PermissionError):
        resolve(
            {"used": {"12345678"}, "controls": {"12345678": target(1)}},
            {"action": action, "reference": "12345678"},
        )


def test_dispatch_is_not_confirmation():
    assert "inconnu" in Result("web", True, "", "submitted").observation()
    with pytest.raises(Unverified):
        expect(10, 20, "niveau")


def test_unknown_capability_cannot_execute():
    class Brain:
        def select(self, *a):
            return dict(mode="agir", familles=["mathematiques"])

        def chat(self, *a):
            return dict(tool_calls=[dict(function=dict(name="fermer", arguments={"nom": "Doc"}))])

    reg = registry(True)
    reg.execute = Mock()
    a = Agent(reg, Brain())
    assert "Limite" in a.ask("Calcul")
    reg.execute.assert_not_called()


def test_model_reconsiders_contradictory_discovery():
    class Brain:
        def select(self, *a):
            return dict(mode="indisponible", familles=["mathematiques"])

        def chat(self, messages, tools):
            if messages[-1]["role"] == "tool":
                return {"content": "fin"}
            return dict(tool_calls=[dict(function=dict(name="calcul", arguments={"expression": "87+33"}))])

    assert Agent(registry(), Brain()).ask("total", spoken=True) == "120"
