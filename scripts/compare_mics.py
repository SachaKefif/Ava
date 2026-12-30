"""Compare simultaneous live streams. Print signal statistics, never save audio or run commands."""

import argparse
import re
from threading import Event

import numpy as np

from ava.audio import wasapi
from ava.audio.devices import choose_mic, endpoints
from ava.audio.input import FRAME
from ava.audio.speech import Speech, resample
from ava.config import Settings
from ava.permissions import normal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(3, 31), default=8)
    parser.add_argument("--phrase", help="Phrase attendue, facultative")
    args = parser.parse_args()
    cfg = Settings.load()
    devices = endpoints(True)
    mic = choose_mic(cfg, devices)
    if cfg.muted or not mic.integrated or mic.bluetooth or sum(d.name == mic.name for d in devices) != 1:
        raise RuntimeError("Test réservé à un micro intégré actif, identifiable sans ambiguïté.")
    import sounddevice as sd

    matches = [
        d
        for d in sd.query_devices()
        if d["name"] == mic.name
        and d["max_input_channels"]
        and sd.query_hostapis(d["hostapi"])["name"] == "Windows WASAPI"
    ]
    if len(matches) != 1:
        raise RuntimeError("Correspondance SoundDevice incertaine.")
    ref = matches[0]
    hz = int(ref["default_samplerate"])
    inputs = []
    errors = []

    def receive(x, count, timing, status):
        if status:
            errors.append(str(status))
        inputs.append(x.copy())

    stop = Event()
    n = args.seconds * 16000
    base = []
    filtered = []
    with (
        wasapi.microphone(mic, stop, True) as (a, raw),
        wasapi.microphone(mic, stop, False) as (b, _),
        sd.InputStream(
            device=ref["index"],
            channels=ref["max_input_channels"],
            samplerate=hz,
            dtype="float32",
            callback=receive,
        ),
    ):
        if not raw:
            raise RuntimeError("Signal brut indisponible sur ce pilote.")
        one = wasapi.frames(a, stop, FRAME, raw=True)
        two = wasapi.frames(b, stop, FRAME)
        # Discard startup packets before comparing the three independent clocks.
        for _ in range(10):
            next(one)
            next(two)
        inputs.clear()
        print(mic.name, "· parlez maintenant", flush=True)
        while len(base) * FRAME < n:
            filtered.append(next(one))
            base.append(next(two))
    print("Capture terminée.", errors, flush=True)
    native = np.concatenate(inputs)[: args.seconds * hz]

    def levels(x):
        return f"{len(x)} échantillons, pic {np.max(abs(x)) * 32768:.2f}, RMS {np.sqrt(np.mean(x * x)) * 32768:.2f}"

    for i, channel in enumerate(native.T):
        print(f"SoundDevice {hz} Hz canal {i + 1}", levels(channel))
    stats = {}
    speech = Speech(cfg, lambda key, val: stats.update(vad=val) if key == "vad" else None)
    for name, x in [
        ("WASAPI standard", np.concatenate(base)),
        ("SoundDevice", resample(native.mean(1), hz)),
        ("WASAPI brut filtré", np.concatenate(filtered)),
    ]:
        clip = x[:n]
        result = speech.transcribe(clip, Event())
        print(name, levels(clip), f"VAD {stats['vad']:.2f} s, {len(result.split())} mots", flush=True)
        if args.phrase:
            print(
                "Phrase exacte",
                re.findall(r"\w+", normal(result)) == re.findall(r"\w+", normal(args.phrase)),
            )


if __name__ == "__main__":
    main()
