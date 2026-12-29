"""Endpoint policy and stream lifecycle regression tests (no physical mic needed)."""

import sys
import time
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from ava.audio import devices
from ava.audio import input as capture
from ava.audio.devices import Endpoint, choose_mic, describe
from ava.config import Settings
from ava.registry import Failure


def cfg(**kwargs):
    return Settings(roots=[], **kwargs)


INTERNAL = Endpoint("internal-id", "Microphone Array", True, integrated=True, transport_known=True)
BT = Endpoint("bluetooth-id", "Headset", True, bluetooth=True, transport_known=True)
USB = Endpoint("usb-id", "USB microphone", True, transport_known=True)
UNKNOWN = Endpoint("opaque-id", "Headset microphone", True)
STEREO = Endpoint("a2dp-id", "Headphones (Stereo)", False, bluetooth=True)


def test_integrated_preferred_even_when_bluetooth_is_first():
    assert choose_mic(cfg(), [BT, USB, STEREO, UNKNOWN, INTERNAL]) == INTERNAL


@pytest.mark.parametrize("available", [[BT], [STEREO], [USB, UNKNOWN], []])
def test_auto_fails_closed_without_integrated(available):
    with pytest.raises(Failure):
        choose_mic(cfg(), available)


def test_selected_microphone_never_falls_back():
    settings = cfg(mic=USB.id)
    assert choose_mic(settings, [BT, INTERNAL, USB]) == USB
    with pytest.raises(Failure):
        choose_mic(settings, [BT, INTERNAL])
    with pytest.raises(Failure):
        choose_mic(cfg(), [Endpoint("other", "Other array", True, integrated=True)], INTERNAL.id)


@pytest.mark.parametrize("endpoint", [BT, UNKNOWN])
def test_bluetooth_and_unknown_require_specific_consent(endpoint):
    with pytest.raises(Failure):
        choose_mic(cfg(mic=endpoint.id), [endpoint])
    with pytest.raises(Failure):
        choose_mic(cfg(mic=endpoint.id, bluetooth_consent="old"), [endpoint])
    assert choose_mic(cfg(mic=endpoint.id, bluetooth_consent=endpoint.id), [endpoint]) == endpoint


def test_persistence_and_migration(tmp_path, monkeypatch):
    monkeypatch.setattr("ava.config.DATA", tmp_path)
    settings = cfg(mic=BT.id, speaker=STEREO.id, bluetooth_consent=BT.id, muted=True)
    settings.save()
    restored = Settings.load()
    assert restored.mic == BT.id and restored.speaker == STEREO.id
    assert restored.bluetooth_consent == BT.id and restored.muted
    assert choose_mic(restored, [BT, INTERNAL]) == BT
    legacy = cfg(mic=0, speaker=12)
    assert legacy.mic == "integrated" and legacy.speaker == "default"


@pytest.mark.parametrize(
    "name,bus,chain,expected",
    [
        (
            "Microphone Array (Realtek Audio)",
            "SWD",
            ["SWD\\MMDEVAPI\\x", "HDAUDIO\\FUNC_01"],
            (False, True),
        ),
        ("Réseau de microphones", "INTELAUDIO", [], (False, True)),
        ("Microphone Array", "SWD", ["BTHHFENUM\\DEV_ABC"], (True, False)),
        ("Microphone (Headset)", "SWD", ["BTHENUM\\ABC"], (True, False)),
        ("Microphone Array", "USB", [], (False, False)),
        ("Microphone Array", "SWD", [], (False, False)),
        ("Microphone mains-libres", "HDAUDIO", [], (True, False)),
    ],
)
def test_transport_detection(name, bus, chain, expected, monkeypatch):
    monkeypatch.setattr(devices, "pnp_ancestors", lambda _: chain)
    device = SimpleNamespace(id="endpoint", FriendlyName=name, properties={devices.BUS: bus})
    result = describe(device, True)
    assert (result.bluetooth, result.integrated) == expected
    if bus == "SWD" and not chain:
        assert result.needs_consent


def test_output_default_is_multimedia_not_microphone(monkeypatch):
    calls = []

    def endpoint(flow, role):
        calls.append((flow, role))
        return SimpleNamespace(GetId=lambda: STEREO.id)

    monkeypatch.setattr(
        devices,
        "audio_utilities",
        lambda: SimpleNamespace(
            GetDeviceEnumerator=lambda: SimpleNamespace(GetDefaultAudioEndpoint=endpoint)
        ),
    )
    settings = cfg(mic=INTERNAL.id)
    assert devices.speaker_id(settings) == STEREO.id
    assert calls == [(0, 1)]
    monkeypatch.setattr(devices, "endpoints", lambda direction: [STEREO] if not direction else [BT])
    assert devices.speaker_id(cfg(speaker=STEREO.id, mic=INTERNAL.id)) == STEREO.id
    with pytest.raises(Failure):
        devices.speaker_id(cfg(speaker=BT.id))


def fake_audio(monkeypatch, opened, closed, ready, available):
    @contextmanager
    def stream(endpoint_id, rate, interface, stop):
        opened.append(endpoint_id)
        ready.set()
        try:
            yield None, None
        finally:
            closed.append(endpoint_id)

    def frames(service, stop, size):
        while not stop.wait(0.01):
            yield np.zeros(size, dtype="float32")

    monkeypatch.setattr("ava.audio.input.endpoints", lambda _: list(available))
    monkeypatch.setattr("ava.audio.input.Wake", lambda _: SimpleNamespace(reset=lambda: None))
    fake = SimpleNamespace(stream=stream, frames=frames, IAudioCaptureClient=object())
    monkeypatch.setitem(sys.modules, "ava.audio.wasapi", fake)
    import ava.audio

    monkeypatch.setattr(ava.audio, "wasapi", fake, raising=False)
    monkeypatch.setitem(
        sys.modules, "pythoncom", SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None)
    )


@pytest.mark.parametrize("mode", ["mute", "close", "wake_off"])
def test_disabling_listening_releases_stream(monkeypatch, mode):
    opened, closed, ready = [], [], Event()
    fake_audio(monkeypatch, opened, closed, ready, [BT, INTERNAL])
    settings = cfg()
    listener = capture.Listener(settings, lambda *_: None, lambda *_: None, Event())
    listener.start()
    try:
        assert ready.wait(2)
        assert opened == [INTERNAL.id]
        if mode == "mute":
            settings.muted = True
        elif mode == "wake_off":
            settings.wake = False
        else:
            assert listener.close()
        deadline = time.monotonic() + 2
        while not closed and time.monotonic() < deadline:
            time.sleep(0.01)
        assert closed == [INTERNAL.id]
        assert listener.active_mic is None
        time.sleep(0.12)
        assert len(opened) == 1
    finally:
        assert listener.close()


def test_no_capture_for_muted_or_ptt_idle(monkeypatch):
    for settings in [cfg(muted=True), cfg(wake=False)]:
        opened, closed, ready = [], [], Event()
        fake_audio(monkeypatch, opened, closed, ready, [BT, INTERNAL])
        listener = capture.Listener(settings, lambda *_: None, lambda *_: None, Event())
        listener.start()
        try:
            assert not ready.wait(0.2)
            assert not opened
        finally:
            assert listener.close()


def test_disconnection_never_reopens_bluetooth(monkeypatch):
    opened, closed, ready, errors = [], [], Event(), []
    available = [INTERNAL, BT]
    fake_audio(monkeypatch, opened, closed, ready, available)
    import ava.audio

    def disconnected(_, stop, size):
        available.remove(INTERNAL)
        raise OSError("device removed")
        yield

    monkeypatch.setattr(ava.audio.wasapi, "frames", disconnected)
    listener = capture.Listener(cfg(), lambda k, v: errors.append(k), lambda *_: None, Event())
    # Direct capture attempts let us check the actual endpoint without sleeping through retry delay.
    with pytest.raises(OSError):
        listener.capture()
    with pytest.raises(Failure):
        listener.capture()
    assert opened == closed == [INTERNAL.id]
    assert listener.active_mic is None


def test_push_to_talk_only_opens_selected_mic_until_end(monkeypatch):
    opened, closed, ready, submissions = [], [], Event(), []
    fake_audio(monkeypatch, opened, closed, ready, [BT, USB, INTERNAL])
    import ava.audio

    def utterance(_, stop, size):
        for i in range(40):
            if stop.is_set():
                break
            yield np.full(size, 0.1 if i < 10 else 0, dtype="float32")

    monkeypatch.setattr(ava.audio.wasapi, "frames", utterance)
    listener = capture.Listener(
        cfg(wake=False, mic=USB.id),
        lambda *_: None,
        lambda audio, woken: submissions.append((audio, woken)),
        Event(),
    )
    listener.trigger.set()
    listener.capture()
    assert opened == closed == [USB.id]
    assert len(submissions) == 1 and not submissions[0][1]
    assert listener.active_mic is None


@pytest.mark.skipif(sys.platform != "win32", reason="Native WASAPI interfaces are Windows-only")
def test_wasapi_stops_and_resets_after_exception(monkeypatch):
    from unittest.mock import Mock

    from ava.audio import wasapi

    client = Mock()
    service = Mock()
    client.GetService.return_value.QueryInterface.return_value = service
    device = Mock()
    device.GetState.return_value = 1
    device.GetId.return_value = INTERNAL.id
    device.QueryInterface.return_value.GetDataFlow.return_value = 1
    device.Activate.return_value.QueryInterface.return_value = client
    enumerator = Mock()
    enumerator.GetDevice.return_value = device
    monkeypatch.setattr(wasapi.AudioUtilities, "GetDeviceEnumerator", lambda: enumerator)
    with pytest.raises(RuntimeError):
        with wasapi.stream(INTERNAL.id, 16000, wasapi.IAudioCaptureClient):
            raise RuntimeError("processing failed")
    enumerator.GetDevice.assert_called_once_with(INTERNAL.id)
    client.Start.assert_called_once()
    client.Stop.assert_called_once()
    client.Reset.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="Native WASAPI interfaces are Windows-only")
def test_wasapi_wrong_direction_and_cancel_never_activate(monkeypatch):
    from unittest.mock import Mock

    from ava.audio import wasapi

    device = Mock()
    device.GetState.return_value = 1
    device.GetId.return_value = STEREO.id
    device.QueryInterface.return_value.GetDataFlow.return_value = 0
    enumerator = Mock()
    enumerator.GetDevice.return_value = device
    monkeypatch.setattr(wasapi.AudioUtilities, "GetDeviceEnumerator", lambda: enumerator)
    with pytest.raises(Failure):
        with wasapi.stream(STEREO.id, 16000, wasapi.IAudioCaptureClient):
            pass
    device.Activate.assert_not_called()
    stop = Event()
    stop.set()
    with pytest.raises(Failure):
        with wasapi.stream(STEREO.id, 16000, wasapi.IAudioRenderClient, stop):
            pass
    device.Activate.assert_not_called()
