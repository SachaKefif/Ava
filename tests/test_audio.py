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
    assert not transcript("Okay, have a good day.", True)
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


def test_joined_wake_and_near_misses():
    from ava.commands import direct

    assert direct(transcript("Okéva, quelle aurait-il ?", True))[0].arguments == {"info": "heure"}
    for negative in (
        "Ok, merci beaucoup",
        "Okay have a good day",
        "Comment ça va ?",
        "Ava ouvre Spotify",
        "ouvre Spotify",
    ):
        assert not transcript(negative, True)
