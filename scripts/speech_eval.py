from threading import Event
from time import perf_counter

import numpy as np

from ava.audio.speech import Speech, resample
from ava.config import Settings


def sample(speech, phrase):
    t = perf_counter()
    parts = [resample(x, hz) for x, hz in speech.chunks(phrase)]
    print("tts ms", round(1000 * (perf_counter() - t)), flush=True)
    return np.concatenate([np.zeros(4800), *parts, np.zeros(24000)]).astype("float32")


if __name__ == "__main__":
    s = Speech(Settings(), print)
    for phrase in [
        "OK Ava, ouvre Spotify.",
        "OK Ava, baisse le volume à trente pour cent.",
    ]:
        x = sample(s, phrase)
        print(phrase, s.transcribe(x, Event()), flush=True)
