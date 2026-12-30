"""Independent acoustic template verifier, run only after a Vosk candidate.
Reference features are synthesized locally. No user audio or voiceprint is saved.
"""

import threading

import numpy as np


def features(audio, *, live=False):
    x = np.asarray(audio, dtype=np.float32)
    if len(x) < 400:
        return np.empty((0, 24))
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160]
    spec = np.abs(np.fft.rfft(frames * np.hanning(400), 512)) ** 2
    bands = np.geomspace(3, 230, 25).astype(int)
    energy = np.add.reduceat(spec[:, :230], bands[:-1], axis=1)
    if live:
        # Keep low-energy speech above the observed noise in each frequency band.
        floor = np.percentile(energy, 20, axis=0)
        energy = np.maximum(energy - 2 * floor, 0)
    log = np.log(energy + max(1e-7, float(energy.max()) * 1e-5))
    log -= log.mean(axis=1, keepdims=True)
    return log / np.maximum(np.linalg.norm(log, axis=1, keepdims=True), 1e-7)


def template(audio):
    idx = np.flatnonzero(abs(audio) > np.max(abs(audio)) * 0.06)
    return features(audio[max(0, idx[0] - 160) : idx[-1] + 320])


def train(cfg):
    from .speech import Speech, resample

    examples = {}
    for voice in ["fr_FR-siwis-medium", "SAPI"]:
        s = Speech(cfg.model_copy(update={"french": voice, "rate": 1.0, "volume": 0.85}))
        for i, phrase in enumerate(
            [
                "OK Ava.",
                "Ok, Ava !",
                "OK, ça va ?",
                "OK avant.",
                "Oh, ça va.",
                "OK, merci.",
                "Ça va ?",
                "OK, à demain.",
                "Coucou Ava.",
                "OK, Eva.",
                "OK, allons-y.",
                "Un bouquet à la main.",
                "Ok, à voir.",
                "Au Québec là-bas.",
                "Hockey à Valence.",
                "Oh quelle aventure !",
                "OK, la balle.",
            ]
        ):
            try:
                chunks = s.audio_chunks(phrase, threading.Event())
                x = np.concatenate([resample(a, hz) for a, hz in chunks])
                examples[("p" if i < 2 else "n") + voice + str(i)] = template(x)
            except Exception:
                if i == 0:
                    break
    if not any(k.startswith("p") for k in examples) or not any(k.startswith("n") for k in examples):
        raise RuntimeError("Références acoustiques indisponibles")
    path = cfg.models / "activation-v2.npz"
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as file:
        np.savez_compressed(file, **examples)
    tmp.replace(path)


class Verifier:
    def __init__(self, cfg):
        path = cfg.models / "activation-v2.npz"
        if not path.exists():
            train(cfg)
        self.bank = {}
        with np.load(path, allow_pickle=False) as data:
            for k, ref in data.items():
                for scale in (0.72, 0.84, 0.94, 1.0, 1.09, 1.21, 1.36):
                    n = round(len(ref) * scale)
                    if n >= 32:
                        row = ref[np.linspace(0, len(ref) - 1, n).round().astype(int)]
                        self.bank.setdefault(n, []).append((k.startswith("p"), row))

    def score(self, audio):
        # Compensate for mic noise near a fresh onset only. During continuous
        # speech require the original, stricter separation from counterexamples.
        # Low rumble can mask the onset even when Vosk hears both words.
        # Filter only the verifier's copy when bass dominates the pre-roll.
        # Require persistent low-frequency noise across the first 300 ms.
        rumble = False
        if len(audio) >= 4800:
            power = np.abs(np.fft.rfft(audio[:4800].reshape(3, 1600))) ** 2
            rumble = np.all(power[:, :19].sum(axis=1) > 0.35 * power.sum(axis=1))
        if rumble:
            spectrum = np.fft.rfft(audio)
            spectrum[: round(190 * len(audio) / 16000)] = 0
            audio = np.fft.irfft(spectrum, n=len(audio))
        onset = len(audio) <= 24 * 1280 or np.std(audio[:4800]) * (1.55 if rumble else 2) < np.std(
            audio[4800:]
        )
        x = features(audio, live=onset)
        pos = neg = end = 0
        for n, rows in self.bank.items():
            if n > len(x):
                continue
            windows = np.lib.stride_tricks.sliding_window_view(x, n, axis=0)[-76:]
            for positive, ref in rows:
                scores = np.einsum("ijk,kj->i", windows, ref) / n
                peak = float(scores.max())
                if positive and peak > pos:
                    pos = peak
                    end = (len(x) - len(scores) + int(scores.argmax()) + 1) * 160 + 200
                elif not positive:
                    neg = max(neg, peak)
        score = min(pos, 0.54 + 2.5 * (pos - neg))
        if onset:
            score = min(1.0, pos + 0.15, 0.65 + 1.5 * (pos - neg))
        return round(max(0.0, score), 4), end


if __name__ == "__main__":
    from ..config import Settings

    train(Settings.load())
