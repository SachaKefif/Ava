"""Repeatable, read-only latency measurements for this PC."""

from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

import numpy as np

from ava.audio.input import FRAME, Recorder, transcript
from ava.audio.speech import Speech
from ava.audio.wake import Wake
from ava.config import Settings
from ava.runtime import build
from ava.storage import Store

from .speech_eval import sample

if __name__ == "__main__":
    cfg = Settings()
    metrics = {}

    def emit(key, value):
        if key == "metric":
            metrics[value[0]] = round(value[1], 1)
        if key == "tool":
            metrics["tool"] = round(value.ms, 1)

    with TemporaryDirectory() as d:
        a = build(cfg, Store(Path(d)), emit=emit, confirm_local=True)
        for text in ("combien de batterie me reste-t-il ?", "quel est mon GPU ?", "quel est le volume ?"):
            times = []
            for _ in range(5):
                t = perf_counter()
                a.ask(text)
                times.append(round((perf_counter() - t) * 1000, 1))
            print(text, "ms", times, "median", median(times), flush=True)
        s = Speech(cfg, emit)
        w = Wake(cfg)
        x = sample(s, "OK Ava, quelle heure est-il ?")
        for _ in range(3):
            r = Recorder(cfg)
            w.reset()
            for i in range(0, len(x) + 64000, FRAME):
                chunk = np.pad(x[i : i + FRAME], (0, FRAME - len(x[i : i + FRAME])))
                audio = r.feed(chunk)
                if audio is not None:
                    start = perf_counter()
                    raw = s.transcribe(audio, Event(), True)
                    text = transcript(raw, True)
                    print("cmd", repr(text), flush=True)
                    a.reg.tools = {"systeme": a.reg.tools["systeme"]}

                    if text:
                        reply = a.ask(text)
                        t = perf_counter()
                        list(s.chunks(reply))
                        metrics["tts"] = round((perf_counter() - t) * 1000, 1)
                        metrics["post_capture_to_pcm"] = round((perf_counter() - start) * 1000, 1)
                        print(metrics, flush=True)
                    break
                if not r.recording:
                    t = perf_counter()
                    hit = w.feed((chunk * 32767).astype("<i2").tobytes())
                    if hit:
                        metrics["trigger_from_start"] = round((i + FRAME) / 16)
                        metrics["wake_frame"] = round((perf_counter() - t) * 1000, 1)
                        r.begin(True)
                        r.frames = [np.concatenate(r.frames)[-w.tail :]]
