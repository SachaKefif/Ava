from threading import Event

import numpy as np

from ava.audio.input import FRAME, Listener, Recorder, transcript
from ava.config import Settings


def test_preroll_and_silence():
    r = Recorder(Settings())
    for i in range(10):
        r.feed(np.full(FRAME, 0.02))
    r.begin(True)
    for i in range(8):
        r.feed(np.full(FRAME, 0.1))
    for i in range(12):
        data = r.feed(np.zeros(FRAME))
    assert len(data) == 30 * FRAME
    assert data[0] == 0.02


def test_phrase_guard():
    assert transcript("Une commande inédite", True) == "Une commande inédite"
    assert transcript("OK, Ava, ouvre Spotify.", True) == "ouvre Spotify."
    assert transcript("ouvre Spotify", False) == "ouvre Spotify"


def test_invalid_microphone(monkeypatch):
    def fail(*args, **kw):
        raise RuntimeError("no device")

    monkeypatch.setattr("ava.audio.input.endpoints", fail)
    events = []

    def emit(k, v):
        events.append(k)
        listener.close()

    listener = Listener(Settings(wake=False), emit, fail, Event())
    listener.trigger.set()
    listener.run()
    assert "mic_error" in events


def test_no_listening_with_rejected_candidate():
    from types import SimpleNamespace
    from unittest.mock import Mock

    events = []
    listener = Listener(Settings(), lambda k, v: events.append((k, v)), Mock(), Event())
    listener.active_mic = SimpleNamespace(integrated=True, bluetooth=False)
    listener.detector = Mock(candidate=True, score=0.15, last=0.99)
    listener.detector.feed.return_value = False
    listener.process([np.ones(FRAME) * 0.01] * 40)
    assert ("state", "listening") not in events
    listener.submit.assert_not_called()
