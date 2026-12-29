from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import numpy as np
import pytest

from ava.agent import Agent
from ava.audio.input import FRAME, Listener, Recorder
from ava.audio.speech import Speech
from ava.commands import direct
from ava.config import Settings
from ava.desktop import startup
from ava.permissions import Policy
from ava.registry import Registry


def test_migration_preserves_user_choices():
    old = Settings.model_validate(
        dict(
            language="en",
            english="ancienne",
            whisper="tiny.en",
            french="en_US-lessac-medium",
            mic=4,
            muted=True,
            startup=False,
            threshold=0.72,
        )
    )
    assert "language" not in old.model_dump() and "english" not in old.model_dump()
    assert old.french.startswith("fr_") and old.whisper == "base"
    assert old.muted and old.mic == "integrated" and old.threshold == 0.72 and not old.startup
    assert Settings().startup and Settings().wake and not Settings().muted


@pytest.mark.parametrize(
    "text",
    [
        "What time is it?",
        "Launch Spotify",
        "OK Ava, open Spotify",
        "Next song",
        "Mute",
        "Tell me the time",
        "Remind me to exercise in 30 minutes",
        "Set volume to thirty percent",
        "Remember that my name is Bob",
        "Please play music",
    ],
)
def test_removed_commands_cannot_fall_back_to_ollama(text):
    assert not direct(text)
    provider = Mock()
    agent = Agent(Registry(Policy(Settings(), Mock())), provider)
    assert "français" in agent.ask(text)
    provider.chat.assert_not_called()


def test_french_asr_for_all_attempts():
    s = Speech(Settings())
    s.stt = Mock()
    s.stt.transcribe.side_effect = [
        ([SimpleNamespace(text=t)], None) for t in ("Bruit", "OK Ava, donne-moi l’heure")
    ]
    assert "heure" in s.decode(np.zeros(16000), Event(), True)
    assert s.stt.transcribe.call_count == 2
    for attempt in s.stt.transcribe.call_args_list:
        assert attempt.kwargs["language"] == "fr"
        assert attempt.kwargs["task"] == "transcribe"


def test_recovery_after_missing_wake_model(monkeypatch):
    cfg = Settings()
    events = []
    listener = Listener(cfg, lambda k, v: events.append(k), Mock(), Event())
    detector = Mock(side_effect=[OSError(), object()])
    monkeypatch.setattr("ava.audio.input.Wake", detector)
    monkeypatch.setattr("ava.audio.input.time", SimpleNamespace(monotonic=Mock(side_effect=[0, 0, 11])))
    listener.capture = listener.close
    listener.run()
    assert events == ["mic_error"] and cfg.wake and detector.call_count == 2


def test_recovery_after_missing_mic(monkeypatch):
    events = []
    listener = Listener(Settings(), lambda k, v: events.append(k), Mock(), Event())
    monkeypatch.setattr("ava.audio.input.Wake", Mock())
    listener.stop_event.wait = Mock()

    def capture():
        if not events:
            raise OSError()
        listener.close()

    listener.capture = capture
    listener.run()
    listener.stop_event.wait.assert_called_once_with(5)
    assert events == ["mic_error"] and listener.cfg.wake


def test_wait_after_wake():
    r = Recorder(Settings())
    r.begin(True)
    for i in range(24):
        assert r.feed(np.full(FRAME, 0.1 if i < 3 else 0)) is None
    for i in range(22):
        result = r.feed(np.full(FRAME, 0.1 if i < 10 else 0))
    assert result is not None


def test_startup_quiet_and_idempotent(monkeypatch):
    reg = MagicMock()
    reg.QueryValueEx.side_effect = FileNotFoundError
    monkeypatch.setattr(startup, "winreg", reg)
    monkeypatch.setattr(startup, "sys", SimpleNamespace(frozen=True, executable=r"D:\Mon Ava\Ava.exe"))
    startup.configure(True)
    cmd = reg.SetValueEx.call_args.args[-1]
    assert cmd == r'"D:\Mon Ava\Ava.exe" --tray'
    reg.QueryValueEx.side_effect = None
    reg.QueryValueEx.return_value = (cmd, reg.REG_SZ)
    startup.configure(True)
    reg.SetValueEx.assert_called_once()
    startup.configure(False)
    reg.DeleteValue.assert_called_once()
