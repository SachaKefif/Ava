"""WASAPI partagé. Ouverture par identifiant IMMDevice, sans routage automatique."""

import ctypes as ct
import time
from contextlib import contextmanager

import numpy as np
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, IUnknown
from pycaw.api.audioclient import WAVEFORMATEX, IAudioClient
from pycaw.api.mmdeviceapi import IMMEndpoint
from pycaw.pycaw import AudioUtilities

from ..registry import Failure

UINT = ct.c_uint32
PTR = ct.POINTER
AUTOCONVERT_PCM = 0x80000000
SRC_DEFAULT_QUALITY = 0x08000000
SILENT = 2


class IAudioCaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")
    _methods_ = (
        COMMETHOD(
            [],
            ct.HRESULT,
            "GetBuffer",
            (["out"], PTR(ct.c_void_p), "data"),
            (["out"], PTR(UINT), "frames"),
            (["out"], PTR(UINT), "flags"),
            (["in"], PTR(ct.c_uint64), "position"),
            (["in"], PTR(ct.c_uint64), "timestamp"),
        ),
        COMMETHOD([], ct.HRESULT, "ReleaseBuffer", (["in"], UINT, "frames")),
        COMMETHOD([], ct.HRESULT, "GetNextPacketSize", (["out"], PTR(UINT), "frames")),
    )


class IAudioRenderClient(IUnknown):
    _iid_ = GUID("{F294ACFC-3146-4483-A7BF-ADDCA7C260E2}")
    _methods_ = (
        COMMETHOD(
            [], ct.HRESULT, "GetBuffer", (["in"], UINT, "frames"), (["out"], PTR(ct.c_void_p), "data")
        ),
        COMMETHOD([], ct.HRESULT, "ReleaseBuffer", (["in"], UINT, "frames"), (["in"], UINT, "flags")),
    )


@contextmanager
def stream(endpoint_id, rate, interface, stop=None):
    if stop is not None and stop.is_set():
        raise Failure("Flux audio annulé.")
    enumerator = AudioUtilities.GetDeviceEnumerator()
    device = enumerator.GetDevice(endpoint_id)
    if device.GetState() != 1 or device.GetId() != endpoint_id:
        raise Failure("Périphérique audio déconnecté.")
    capture = interface is IAudioCaptureClient
    if device.QueryInterface(IMMEndpoint).GetDataFlow() != int(capture):
        raise Failure("Le périphérique ne correspond pas au sens du flux audio.")
    if stop is not None and stop.is_set():
        raise Failure("Flux audio annulé.")
    client = device.Activate(IAudioClient._iid_, CLSCTX_ALL, None).QueryInterface(IAudioClient)
    # PCM mono côté application. Windows conserve le format natif de l'appareil en mode partagé.
    fmt = WAVEFORMATEX(1, 1, rate, rate * 2, 2, 16, 0)
    client.Initialize(0, AUTOCONVERT_PCM | SRC_DEFAULT_QUALITY, 2_000_000, 0, ct.byref(fmt), None)
    service = client.GetService(interface._iid_).QueryInterface(interface)
    if stop is not None and stop.is_set():
        raise Failure("Flux audio annulé.")
    client.Start()
    try:
        yield client, service
    finally:
        # Stop and Reset even if capture processing or playback raises; disconnect
        # invalidation can make either call fail, but COM references are released.
        try:
            client.Stop()
        finally:
            client.Reset()


def frames(service, stop, size):
    pending = bytearray()
    last_packet = time.monotonic()
    while not stop.is_set():
        if not service.GetNextPacketSize():
            if time.monotonic() - last_packet > 4:
                raise Failure("Flux du micro interrompu.")
            stop.wait(0.02)
            continue
        address, count, flags = service.GetBuffer(None, None)
        try:
            pending.extend(bytes(count * 2) if flags & SILENT else ct.string_at(address, count * 2))
        finally:
            service.ReleaseBuffer(count)
        last_packet = time.monotonic()
        while len(pending) >= size * 2 and not stop.is_set():
            yield np.frombuffer(pending[: size * 2], dtype="<i2").astype("float32") / 32768
            del pending[: size * 2]


def play(endpoint_id, samples, rate, cancel, emit):
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with stream(endpoint_id, rate, IAudioRenderClient, cancel) as (client, service):
        capacity = client.GetBufferSize()
        offset = 0
        while not cancel.is_set():
            queued = client.GetCurrentPadding()
            if offset == len(pcm) and not queued:
                break
            count = min(capacity - queued, len(pcm) - offset)
            if count > 0:
                dst = service.GetBuffer(count)
                ct.memmove(dst, pcm.ctypes.data + offset * 2, count * 2)
                service.ReleaseBuffer(count, 0)
                offset += count
            pos = max(0, offset - queued - count)
            window = samples[pos : pos + rate // 25]
            if len(window):
                emit("level", min(1.0, float(np.sqrt(np.mean(window * window))) * 6.5))
            cancel.wait(0.025)
