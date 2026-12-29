"""Compare offline ASR on exactly the same synthetic PCM. No capture, playback or agent execution."""

import re
import time
from statistics import median
from threading import Event
from types import SimpleNamespace

import numpy as np

from ava.audio.input import FRAME, Listener, transcript
from ava.audio.speech import Speech, resample
from ava.audio.wake import Wake
from ava.config import Settings
from ava.permissions import normal


def tokens(text):
    return re.findall(r"\w+", normal(text))


def generate(c, queries):
    synth = Speech(c)
    detector = Wake(c)
    corpus = []
    for text in queries:
        clips = []
        listener = Listener(
            c,
            lambda *_: None,
            lambda samples, verified: clips.append(samples) if verified else None,
            Event(),
        )
        listener.detector = detector
        listener.active_mic = SimpleNamespace(integrated=False, bluetooth=False, synthetic=True)
        data = np.concatenate(
            [
                np.zeros(4800),
                *[resample(a, hz) for a, hz in synth.chunks("OK Ava, " + text)],
                np.zeros(80000),
            ]
        ).astype("float32")
        listener.process(data[i : i + FRAME] for i in range(0, len(data) - FRAME, FRAME))
        if clips:
            corpus.append((text, clips[0]))
        else:
            print("rejet", text, flush=True)
    return corpus


def main():
    from .daily_voice import CASES

    c = Settings.load().model_copy(update={"muted": False, "wake": True, "device": "cpu"})
    corpus = generate(c, CASES)
    for model in ["base", "small"]:
        speech = Speech(c.model_copy(update={"whisper": model}))
        ok = 0
        times = []
        for text, clip in corpus:
            t = time.perf_counter()
            out = transcript(speech.transcribe(clip, Event(), True), True)
            times.append(round(1000 * (time.perf_counter() - t)))
            match = tokens(out) == tokens(text)
            print(model, match, text, repr(out), times[-1], flush=True)
            ok += match
        if len(times) > 1:
            print(
                model,
                "exact",
                ok,
                len(times),
                "premier",
                times[0],
                "mediane",
                median(times[1:]),
                flush=True,
            )
        speech.release()


if __name__ == "__main__":
    main()
