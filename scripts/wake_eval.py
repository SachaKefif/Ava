"""Evaluate WAV files in positive/negative subfolders, or generate a synthetic smoke set."""

import argparse
import time
import wave
from pathlib import Path

import numpy as np

from ava.audio.speech import Speech, resample
from ava.audio.wake import Wake
from ava.config import Settings

from .speech_eval import sample


def trials(s, folder):
    if folder:
        for cls in ("positive", "negative"):
            for f in (folder / cls).glob("*.wav"):
                with wave.open(str(f)) as w:
                    assert w.getsampwidth() == 2 and w.getnchannels() == 1
                    x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768
                    yield f.name, resample(x, w.getframerate()), cls == "positive"
    else:
        for text, positive in [
            ("OK Ava, ouvre Spotify.", True),
            ("OK Ava, baisse le volume à trente pour cent.", True),
            ("OK Ava.", True),
            ("Bonjour, comment ça va ?", False),
            ("OK, merci beaucoup.", False),
        ]:
            yield text, sample(s, text), positive


def detect(detector, x):
    detector.reset()
    peak = 0
    start = time.perf_counter()
    for i in range(0, len(x), 1280):
        pcm = (np.clip(x[i : i + 1280], -1, 1) * 32767).astype("<i2").tobytes()
        hit = detector.feed(pcm)
        peak = max(peak, detector.last)
        if hit:
            return True, round((i + 1280) / 16), peak, round((time.perf_counter() - start) * 1000)
    return False, None, peak, round((time.perf_counter() - start) * 1000)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path)
    p.add_argument("--threshold", type=float, default=0.6)
    args = p.parse_args()
    cfg = Settings(threshold=args.threshold)
    s = Speech(cfg)
    d = Wake(cfg)
    count = good = 0
    for name, x, expected in trials(s, args.folder):
        hit, when, score, processing = detect(d, x)
        count += 1
        good += int(hit == expected)
        print(name, expected, hit, when, score, processing, flush=True)
    print(good, "/", count)
