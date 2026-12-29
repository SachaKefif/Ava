"""Offline frames, no capture or playback. Run as python -m scripts.wake_study."""

import sys
import threading
import time
from pathlib import Path

import numpy as np
from faster_whisper.audio import decode_audio

from ava.audio.speech import Speech, resample
from ava.audio.wake import Wake
from ava.config import Settings


def main():
    args = sys.argv[1:]
    cfg = Settings.load() if "--configured" in args else Settings()
    args = [v for v in args if v != "--configured"]
    print("Seuils", cfg.threshold, cfg.verify_threshold, cfg.noise, flush=True)
    d = Wake(cfg)
    rng = np.random.default_rng(349)

    def trial(x):
        d.reset()
        active = hits = candidates = skip = 0
        noise = cfg.noise / 3
        delays = []
        for i in range(0, len(x) - 1279, 1280):
            if i < skip:
                continue
            chunk = x[i : i + 1280]
            noise = 0.98 * noise + 0.02 * min(
                np.sqrt(np.mean(chunk**2)) * 32768, max(cfg.noise, min(2400, noise * 2.7))
            )
            if np.max(abs(chunk)) * 32768 > max(cfg.noise, noise * 3):
                active = 18
            if not active:
                continue
            active -= 1
            start = time.perf_counter()
            hit = d.feed((np.clip(chunk, -1, 1) * 32767).astype("<i2").tobytes())
            if d.candidate:
                candidates += 1
                delays.append((time.perf_counter() - start) * 1000)
            if hit:
                hits += 1
                skip = i + 16000
            if hit or not active:
                d.reset()
        return np.array([len(x) / 16000, candidates, hits, sum(delays)])

    def report(name, clips):
        t = time.time()
        rows = [trial(x) for x in clips]
        sec, c, h, ms = np.sum(rows, axis=0)
        print(
            name,
            len(rows),
            round(sec, 2),
            int(c),
            int(h),
            sum(row[2] > 0 for row in rows),
            round(ms / max(1, c), 2),
            round(time.time() - t, 1),
            flush=True,
        )

    if args and "--blind" not in args:
        for path in args:
            x = decode_audio(path)
            report(path, [x])
            x += rng.normal(0, 0.009, len(x)).astype("f")
            report(path + " + bruit", [x])
        return

    def spoken(phrases):
        for rate in [0.87, 1.08, 1.18]:
            s = Speech(cfg.model_copy(update={"rate": rate}))
            for phrase in phrases:
                x = np.concatenate([resample(a, hz) for a, hz in s.audio_chunks(phrase, threading.Event())])
                x = np.pad(x, (3200, 24000))
                yield x + rng.normal(0, 0.002, len(x)).astype("f")

    if "--blind" in sys.argv:
        report(
            "nouveaux positifs",
            spoken(
                [
                    "OK Ava, regarde ici.",
                    "OK Ava, affiche le calendrier.",
                    "OK Ava, ajoute du lait.",
                    "OK Ava, quel jour sommes-nous ?",
                    "OK Ava, combien ça coûte ?",
                    "OK Ava, fais une pause.",
                    "OK Ava, peux-tu répéter ?",
                    "OK Ava, quelle bonne idée !",
                    "OK Ava, les lumières.",
                    "OK Ava, cherche une fleur.",
                ]
            ),
        )
        report(
            "nouveaux proches",
            spoken(
                [
                    "OK, à vendredi !",
                    "OK madame.",
                    "Ok, appelle-moi.",
                    "Okay, ça va alors.",
                    "Le hockey à Laval.",
                    "Quel bel aval.",
                    "Ok, à vrai dire.",
                    "Au quai numéro deux.",
                    "OK, va vite.",
                    "Oh, quel vacarme.",
                ]
            ),
        )
        report(
            "nouveau dialogue",
            spoken(
                [
                    "On se retrouve à la gare ?",
                    "J’ai reçu ton courrier.",
                    "C’est quoi le programme ?",
                    "On verra ça la semaine prochaine.",
                    "Je te remercie, au revoir.",
                ]
            ),
        )
        return
    report(
        "positifs",
        spoken(
            [
                "OK Ava, comment tu vas ?",
                "OK Ava, lis le titre.",
                "OK Ava !",
                "OK Ava, relève la température.",
                "OK Ava, ça commence quand ?",
                "OK Ava, est-ce le bon jour ?",
                "OK Ava, ma fenêtre est ouverte ?",
                "OK Ava, prends ton temps.",
            ]
        ),
    )
    report(
        "dialogue",
        spoken(
            [
                "Tu as fini ton café ?",
                "Pas encore, tu peux y aller.",
                "Ça va mieux ce matin ?",
                "D’accord on se voit demain.",
                "Je vais prendre le train de neuf heures.",
            ]
        ),
    )
    report(
        "proches",
        spoken(
            [
                "OK, on y va !",
                "Au quai là-bas",
                "Okay, ça va bien ?",
                "Hockey à Vannes.",
                "OK, à vingt heures.",
                "Allez Ava !",
                "Oh quelle avalanche !",
                "OK, elle va venir.",
            ]
        ),
    )
    report("silence", [np.zeros(16000 * 60, dtype="f")])
    report("sons Windows", (decode_audio(str(p)) for p in Path("C:/Windows/Media").glob("*.wav")))
    report("bruit simulé", [rng.normal(0, 0.018, 16000 * 90).astype("f")])


if __name__ == "__main__":
    main()
