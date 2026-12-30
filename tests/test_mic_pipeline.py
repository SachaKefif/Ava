import ctypes
from contextlib import contextmanager
from threading import Event
from unittest.mock import Mock

import numpy as np
import pytest

from ava.audio.devices import Endpoint
from ava.audio.input import FRAME, Listener, transcript
from ava.audio.speech import prepare
from ava.config import Settings
from ava.registry import Failure


def test_manual_preempts_calibration_without_verifier():
    received = []
    events = []
    listener = Listener(
        Settings(), lambda k, v: events.append((k, v)), lambda x, w: received.append((x, w)), Event()
    )
    listener.active_mic = Endpoint("a", "mic", True, integrated=True)
    listener.detector = Mock()
    listener.detector.feed.side_effect = AssertionError("wake must not run")
    listener.trigger.set()
    listener.calibration.set()
    listener.process([np.full(FRAME, 0.06, dtype="f")] * 6 + [np.zeros(FRAME, "f")] * 12)
    assert ("state", "listening") in events
    assert len(received) == 1 and not received[0][1]
    assert received[0][0].shape == (FRAME * 18,)
    assert transcript("OK Ava et la suite", False) == "OK Ava et la suite"


def test_manual_with_wake_model_unavailable(monkeypatch):
    listener = Listener(Settings(), Mock(), Mock(), Event())
    listener.trigger.set()
    constructor = Mock(side_effect=AssertionError("wake init"))
    monkeypatch.setattr("ava.audio.input.Wake", constructor)
    listener.capture = listener.close
    listener.listen()
    constructor.assert_not_called()


def test_probe_never_submits_and_keeps_quiet_frames():
    events = []
    execute = Mock()
    listener = Listener(Settings(wake=False), lambda k, v: events.append((k, v)), execute, Event())
    listener.test.set()
    listener.process([np.zeros(FRAME, "f")] * 80)
    execute.assert_not_called()
    clips = [v for k, v in events if k == "probe"]
    assert len(clips) == 1 and clips[0].shape == (96000,)
    assert listener.meter[-1] == 6


def test_raw_noise_floor_does_not_hold_recording_open():
    from ava.audio.input import Recorder

    recorder = Recorder(Settings(noise=50), raw=True)
    background = np.full(FRAME, 140 / 32768, dtype="f")
    for _ in range(32):
        recorder.feed(background)
    recorder.begin(False)
    for _ in range(6):
        assert recorder.feed(background * 6) is None
    for _ in range(12):
        clip = recorder.feed(background)
    assert len(clip) == (3 + 6 + 12) * FRAME
    assert recorder.voiced == 6


def test_whisper_levels_and_invalid_input():
    for value in [
        np.array([np.nan]),
        np.zeros((2, 2)),
        np.zeros(10, "i2"),
        np.asarray([45.0]),
        np.array([]),
    ]:
        with pytest.raises(Failure):
            prepare(value)
    for peak in (0, 1, 10, 1600, 32767):
        x = np.array([-peak, peak], dtype="f") / 32768
        y, (n, original_peak, rms, gain) = prepare(x)
        assert n == 2 and rms == original_peak == peak
        assert y.dtype == np.float32 and y.flags.c_contiguous
        assert 1 <= gain <= 16 and np.max(np.abs(y)) <= 1
        assert (gain == 1) == (peak in (0, 1, 32767))


def test_pcm16_partial_and_silent_packets():
    from ava.audio import wasapi

    a = np.array([-32768, 32767, 16384], dtype="<i2")
    service = Mock()
    service.GetNextPacketSize.side_effect = [3, 1]
    service.GetBuffer.side_effect = [(a.ctypes.data, 3, 0), (None, 1, wasapi.SILENT)]
    data = next(wasapi.frames(service, Event(), 4))
    np.testing.assert_array_equal(data, [-1.0, 32767 / 32768, 0.5, 0.0])
    assert service.ReleaseBuffer.call_count == 2


def test_raw_setup_fallback_only_and_never_switches_target(monkeypatch):
    from ava.audio import wasapi

    mic = Endpoint("realtek", "micro", True, integrated=True)
    opened = []

    @contextmanager
    def stream(endpoint, rate, interface, stop, *, raw=False):
        opened.append((endpoint, raw))
        if raw:
            raise OSError("raw unsupported")
        yield None, 42

    monkeypatch.setattr(wasapi, "stream", stream)
    with pytest.raises(OSError, match="unplug"):
        with wasapi.microphone(mic, Event(), True) as pair:
            assert pair == (42, False)
            raise OSError("unplug")
    assert opened == [("realtek", True), ("realtek", False)]


def test_highpass_preserves_voice_band_across_packets():
    from ava.audio import wasapi

    t = np.arange(16000) / 16000
    tone = np.sin(2 * np.pi * 1000 * t)
    signal = (5000 * (tone + np.sin(2 * np.pi * 16 * t))).astype("<i2")
    service = Mock()
    service.GetNextPacketSize.return_value = 16000
    service.GetBuffer.return_value = (ctypes.addressof(ctypes.c_int16.from_buffer(signal)), 16000, 0)
    frames = wasapi.frames(service, Event(), 800, raw=True)
    y = np.concatenate([next(frames) for _ in range(20)])
    assert y.dtype == np.float32
    spectrum = abs(np.fft.rfft(y))
    assert spectrum[1000] > 1000 and spectrum[16] < spectrum[1000] * 0.05


def test_quiet_ptt_can_extend_beyond_initial_silence_timeout():
    from ava.audio.input import Recorder

    recorder = Recorder(Settings(noise=50), raw=True)
    recorder.begin(False)
    for i in range(80):
        sample = np.full(FRAME, (4 if i % 2 else 1) / 32768, dtype="f")
        assert recorder.feed(sample) is None
    for _ in range(12):
        clip = recorder.feed(np.zeros(FRAME, "f"))
    assert len(clip) == 92 * FRAME
