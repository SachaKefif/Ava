"""Grammar-constrained French offline spotting, no Whisper while idle."""

import json
import re
from collections import deque

import numpy as np

from .verification import Verifier

WAKE = re.compile(
    r"^\s*(?:(?:ok(?:ay|ey)?|o[ .-]?k)[\s,.:!-]*(?:ava|a va|ah va)|oké(?:ha)?va)\b[\s,.:!?-]*", re.I
)


class Wake:
    def __init__(self, cfg):
        import vosk

        vosk.SetLogLevel(-1)
        self.cfg = cfg
        self.verifier = Verifier(cfg)
        model = vosk.Model(str(cfg.models / "vosk-model-small-fr-0.22"))
        phrases = [
            "ok ava",
            "ok merci",
            "ça va",
            "avant",
            "à",
            "voir",
            "avec",
            "demain",
            "au revoir",
            "alors",
            "à bientôt",
            "[unk]",
        ]
        self.decoder = vosk.KaldiRecognizer(model, 16000, json.dumps(phrases, ensure_ascii=False))
        self.decoder.SetWords(True)
        self.reset()

    def reset(self):
        self.decoder.Reset()
        self.buffer = deque(maxlen=32)
        self.checked = False
        self.score = self.tail = 0
        self.streak = 0
        self.last = 0

    def feed(self, pcm):
        self.buffer.append(pcm)
        self.candidate = False
        rec = self.decoder
        done = rec.AcceptWaveform(pcm)
        data = json.loads(rec.Result() if done else rec.PartialResult())
        text = data.get("text", data.get("partial", "")).strip()
        self.last = 0
        # On the short pre-roll Vosk can prefix a fragment to the first word.
        # Avoid fishing for a keyword inside an ongoing conversation.
        match = re.search(r"\bok ava\b", text)
        if match and (
            match.start() == 0 or len(self.buffer) <= 24 and text[: match.start()].strip() in {"va", "ava"}
        ):
            self.streak += 1
            conf = [w["conf"] for w in data.get("result", []) if w["word"] in ("ok", "ava")]
            # Attendre plusieurs hypothèses consécutives avant de valider un résultat partiel.
            self.last = min(conf) if done and len(conf) >= 2 else min(0.85, 0.24 + 0.14 * self.streak)
        else:
            self.streak = 0
        if done:
            self.streak = 0
        if not self.last:
            self.checked = False
        if self.checked or self.last < self.cfg.threshold or (not done and self.streak < 3):
            return False
        self.checked = self.candidate = True
        x = np.frombuffer(b"".join(self.buffer), "<i2").astype("f") / 32768
        self.score, end = self.verifier.score(x)
        self.tail = max(0, len(x) - end) + 960
        return self.score >= self.cfg.verify_threshold
