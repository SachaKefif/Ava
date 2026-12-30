"""Paired French voice proposal test. All effects are denied. No microphone or playback."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from ava.audio.input import transcript
from ava.audio.speech import Speech
from ava.config import Settings
from ava.permissions import normal
from ava.runtime import build
from ava.storage import Store

from .compare_speech import generate

# These labels are used only for scoring, never sent to the agent.
CASES = {
    "Ouvre Spotify.": ("ouvrir_application", "spotify"),
    "Lance la calculatrice.": ("ouvrir_application", "calculatrice"),
    "Ferme la calculatrice.": ("fermer", "calculatrice"),
    "Lance le jeu Solitaire.": ("ouvrir_application", "solitaire"),
    "Ferme le jeu Solitaire.": ("fermer", "solitaire"),
    "Passe à la musique suivante.": ("media", "next"),
    "Mets la musique en pause.": ("media", "pause"),
    "Remets la musique.": ("media", "play"),
    "Quelle heure est-il ?": ("systeme", "heure"),
    "Ouvre Discord.": ("ouvrir_application", "discord"),
    "Passe au titre précédent.": ("media", "previous"),
    "Lance Minecraft.": ("ouvrir_application", "minecraft"),
    "Je voudrais écouter autre chose.": ("media", "next"),
    "Monte un peu le son.": ("volume", "up"),
    "Tu peux couper la musique ?": ("media", "pause"),
    "Quel morceau est en cours ?": ("media", "info"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", default=["base", "small"])
    args = parser.parse_args()
    c = Settings.load().model_copy(update={"muted": False, "wake": True, "device": "cpu", "temperature": 0})
    corpus = generate(c, CASES)
    print("activation", len(corpus), "/", len(CASES), flush=True)
    for model in args.models:
        cfg = Settings.model_validate({**c.model_dump(), "whisper": model})
        speech = Speech(cfg)
        matched = 0
        with TemporaryDirectory() as root:
            events = []

            def trace(k, v):
                if k == "call":
                    name, params, private = v
                    if name in {"applications", "observer_bureau", "decouvrir"}:
                        return
                    value = params.get("action") or params.get("nom") or params.get("info")
                    events.append((name, normal(value) if value and not private else ""))

            agent = build(cfg, Store(Path(root)), lambda *_: False, trace, confirm_local=True)
            for text, clip in corpus:
                events.clear()
                raw = speech.transcribe(clip, Event(), True)
                agent.history.clear()
                agent.pending = None
                agent.ask(transcript(raw, True), spoken=True)
                ok = bool(events) and events[0] == CASES[text]
                matched += ok
                print(model, ok, text, repr(raw), events, flush=True)
        speech.release()
        print(model, "première proposition", matched, "/", len(CASES), flush=True)


if __name__ == "__main__":
    main()
