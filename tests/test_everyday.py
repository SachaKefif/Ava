from threading import Event
from unittest.mock import Mock

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy, confirmation_text
from ava.registry import Call, Registry
from ava.tools import accessibility, media, windows


@pytest.mark.parametrize(
    "name",
    [
        "volume",
        "luminosite",
        "media",
        "creer_onglet",
        "ouvrir_application",
        "fenetre",
        "rappel",
        "creer_dossier",
        "systeme",
    ],
)
def test_local_operations_are_quiet(name):
    confirm = Mock(return_value=False)
    policy = Policy(Settings(), confirm)
    policy.authorize(name, {}, "Demande locale")
    policy.authorize(name, {}, "Ma routine", routine=True)
    confirm.assert_not_called()


def test_sensitive_steps_remain_protected():
    confirm = Mock(return_value=False)
    policy = Policy(Settings(), confirm)
    for name in (
        "fermer",
        "capture",
        "presse_papiers",
        "alimentation",
        "deplacer",
        "agir_controle",
        "web",
        "extension",
    ):
        with pytest.raises(PermissionError):
            policy.authorize(name, {}, "Demande sensible")
    assert confirm.call_count == 8
    preview = confirmation_text("fermer", dict(titre="Document", hwnd=768, pid=11))
    assert "Document" in preview and "768" not in preview and "{" not in preview
    assert "Redémarrer" in confirmation_text("alimentation", dict(action="redemarrer"))


def test_native_tool_finishes_without_ui_or_followup():
    class Brain:
        def select(self, text, catalog):
            return dict(mode="direct", familles=["interface", "ordinateur"])

        def chat(self, messages, tools):
            names = {t["function"]["name"] for t in tools}
            assert "systeme" in names and "inspecter_interface" not in names and "decouvrir" not in names
            return {"tool_calls": [dict(function=dict(name="systeme", arguments={"info": "heure"}))]}

    brain = Brain()
    brain.chat = Mock(wraps=brain.chat)
    reg = Registry(Policy(Settings(), Mock(return_value=False)))
    windows.install(reg)
    accessibility.install(reg)
    assert " à " in Agent(reg, brain).ask("Consulte l’horloge")
    brain.chat.assert_called_once()
    reg.policy.confirm.assert_not_called()


def test_multiple_local_actions_without_approval(monkeypatch):
    calls = []

    async def transport(action, lecteur, resolve_only=False):
        if resolve_only:
            return "Lecteur"
        calls.append((action, lecteur))
        return "état relu"

    monkeypatch.setattr(media, "session_action", transport)
    confirm = Mock(return_value=False)
    reg = Registry(Policy(Settings(), confirm))
    media.install(reg)
    steps = [Call(name="media", arguments={"action": a, "lecteur": None}) for a in ["pause", "play"]]
    result = Agent(reg, None).ask("Ma routine", Event(), steps=steps)
    assert result.count("état relu") == 2
    assert calls == [("pause", "Lecteur"), ("play", "Lecteur")]
    confirm.assert_not_called()


def test_early_partial_does_not_consume_the_only_verification():
    from ava.audio.wake import Wake

    d = Wake.__new__(Wake)
    d.cfg = Settings(threshold=0.3)
    d.decoder = Mock()
    d.decoder.AcceptWaveform.return_value = False
    d.decoder.PartialResult.return_value = '{"partial":"ok ava"}'
    d.verifier = Mock()
    d.verifier.score.return_value = (0.8, 3000)
    d.reset()
    assert not d.feed(bytes(2560))
    assert not d.feed(bytes(2560))
    d.verifier.score.assert_not_called()
    assert d.feed(bytes(2560))
    assert not d.feed(bytes(2560))
    d.verifier.score.assert_called_once()


def test_conversation_fragment_does_not_wake():
    from ava.audio.wake import Wake

    d = Wake.__new__(Wake)
    d.cfg = Settings(threshold=0.3)
    d.decoder = Mock()
    d.decoder.AcceptWaveform.return_value = False
    d.decoder.PartialResult.return_value = '{"partial":"[unk] ça va ok ava"}'
    d.verifier = Mock()
    d.reset()
    assert not any(d.feed(bytes(2560)) for _ in range(45))
    d.verifier.score.assert_not_called()


def test_rumble_is_filtered_only_for_acoustic_verification(monkeypatch):
    import numpy as np

    from ava.audio import verification

    verifier = verification.Verifier.__new__(verification.Verifier)
    verifier.bank = {}
    t = np.arange(32000) / 16000
    signal = np.sin(2 * np.pi * 580 * t) * 0.02
    signal[:4800] = 0
    recording = signal + np.sin(2 * np.pi * 130 * t) * 0.08
    original = recording.copy()
    features = Mock()
    monkeypatch.setattr(verification, "features", features)
    verifier.score(recording)
    assert features.call_args.kwargs["live"]
    # The abrupt onset has energy outside the two carrier frequencies.
    spectrum = np.abs(np.fft.rfft(features.call_args.args[0]))
    assert spectrum[130 * 2] < 1e-6
    assert spectrum[580 * 2] == pytest.approx(abs(np.fft.rfft(signal)[580 * 2]))
    np.testing.assert_array_equal(recording, original)
