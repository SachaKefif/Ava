from threading import Event

import numpy as np

from ava.audio.input import FRAME, Recorder, transcript
from ava.audio.speech import Speech
from ava.audio.wake import Wake
from ava.config import Settings

from .speech_eval import sample


def replay(c, s, w, text):
    x = sample(s, text)
    r = Recorder(c)
    w.reset()
    for i in range(0, len(x) + 64000, FRAME):
        chunk = np.pad(x[i : i + FRAME], (0, FRAME - len(x[i : i + FRAME])))
        audio = r.feed(chunk)
        if audio is not None:
            result = s.transcribe(audio, Event(), True)
            cmd = transcript(result, True)
            print("transcript", result, "commande", cmd, flush=True)
            return cmd
        if not r.recording and w.feed((chunk * 32767).astype("int16").tobytes()):
            print("trigger ms", round((i + FRAME) / 16))
            r.begin(True)
            r.frames = [np.concatenate(r.frames)[-w.tail :]]
    return ""


if __name__ == "__main__":
    cfg = Settings()
    s = Speech(cfg, print)
    w = Wake(cfg)
    for phrase in [
        "OK Ava, ouvre Spotify.",
        "OK Ava, baisse le volume à trente pour cent.",
    ]:
        print(phrase, repr(replay(cfg, s, w, phrase)))
