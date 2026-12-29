"""Grammar-constrained French offline spotting, no Whisper while idle."""

import json
import re

WAKE = re.compile(
    r"^\s*(?:(?:ok(?:ay|ey)?|o[ .-]?k)[\s,.:!-]*(?:ava|a va|ah va)|oké(?:ha)?va)\b[\s,.:!?-]*", re.I
)


class Wake:
    def __init__(self, cfg):
        import vosk

        vosk.SetLogLevel(-1)
        self.cfg = cfg
        model = vosk.Model(str(cfg.models / "vosk-model-small-fr-0.22"))
        phrases = ["ok ava", "ok merci", "ça va", "[unk]"]
        self.decoder = vosk.KaldiRecognizer(model, 16000, json.dumps(phrases, ensure_ascii=False))
        self.decoder.SetWords(True)
        self.reset()

    def reset(self):
        self.decoder.Reset()
        self.streak = 0
        self.last = 0

    def feed(self, pcm):
        rec = self.decoder
        done = rec.AcceptWaveform(pcm)
        data = json.loads(rec.Result() if done else rec.PartialResult())
        text = data.get("text", data.get("partial", "")).strip()
        self.last = 0
        if re.search(r"\bok ava\b", text):
            self.streak += 1
            conf = [w["conf"] for w in data.get("result", []) if w["word"] in ("ok", "ava")]
            # Attendre plusieurs hypothèses consécutives avant de valider un résultat partiel.
            self.last = min(conf) if done and len(conf) >= 2 else min(0.85, 0.24 + 0.14 * self.streak)
        else:
            self.streak = 0
        if done:
            self.streak = 0
        return self.last >= self.cfg.threshold
