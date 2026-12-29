"""Replay only generated speech. No Windows actions and no microphone."""

import time
from pathlib import Path
from threading import Event

import numpy as np

from ava.audio.input import FRAME, Recorder, transcript
from ava.audio.speech import Speech, resample
from ava.audio.wake import Wake
from ava.commands import direct
from ava.config import Settings

CASES = [
    ("Quelle heure est-il ?", "systeme", "heure"),
    ("Il est quelle heure ?", "systeme", "heure"),
    ("Donne-moi l'heure.", "systeme", "heure"),
    ("Ouvre Spotify.", "ouvrir_application", "spotify"),
    ("Lance Spotify.", "ouvrir_application", "spotify"),
    ("Mets Spotify.", "ouvrir_application", "spotify"),
    ("Passe à la musique suivante.", "media", "next"),
    ("Augmente le volume.", "volume", "up"),
    ("Ouvre la calculatrice.", "ouvrir_application", "calculatrice"),
]


def capture(x, wake):
    r = Recorder(Settings())
    if wake:
        wake.reset()
    else:
        r.begin(False)
    for i in range(0, len(x) + 64000, FRAME):
        chunk = np.pad(x[i : i + FRAME], (0, FRAME - len(x[i : i + FRAME])))
        audio = r.feed(chunk)
        if audio is not None:
            return audio
        if not r.recording and wake and wake.feed((np.clip(chunk, -1, 1) * 32767).astype("<i2").tobytes()):
            r.begin(True)


def run():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fresh", action="store_true", help="Synthesize another set at a slower speech rate"
    )
    parser.add_argument("--slower", action="store_true", help="Replay the cached slower clips")
    opts = parser.parse_args()
    fresh = opts.fresh
    slower = fresh or opts.slower
    cfg = Settings(rate=0.94 if slower else 1.05)
    s = Speech(cfg)
    w = Wake(cfg)
    root = Path(".cache/voice-fresh" if slower else ".cache/voice-test")
    root.mkdir(exist_ok=True, parents=True)
    for mode in ("ptt", "wake"):
        ok = 0
        for index, (text, tool, slot) in enumerate(CASES):
            prefix = "" if mode == "ptt" else "OK Ava, "
            clip = root / f"{mode}{index}.npy"
            if fresh or not clip.exists():
                parts = [resample(x, hz) for x, hz in s.chunks(prefix + text)]
                np.save(clip, np.concatenate([np.zeros(4800), *parts, np.zeros(24000)]).astype("float32"))
            audio = capture(np.load(clip), w if mode == "wake" else None)
            raw = ""
            t = time.perf_counter()
            if audio is not None:
                raw = s.transcribe(audio, Event(), mode == "wake")
            calls = direct(transcript(raw, mode == "wake"))
            slot_name = {
                "ouvrir_application": "nom",
                "systeme": "info",
                "media": "action",
                "volume": "action",
            }[tool]
            expected = {slot_name: slot}
            if tool == "volume":
                expected["valeur"] = 10
            hit = len(calls) == 1 and calls[0].name == tool and calls[0].arguments == expected
            ok += int(hit)
            print(
                mode,
                index,
                "ok" if hit else "MISS",
                repr(raw),
                round((time.perf_counter() - t) * 1000),
                flush=True,
            )
        print(mode, ok, len(CASES), flush=True)


if __name__ == "__main__":
    run()
