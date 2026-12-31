"""Volatile per-session diagnostics. Never persist transcripts or log clipboard data."""

import json
import re
from collections import deque
from datetime import datetime

from ..permissions import normal, sensitive


def safe(text):
    return not sensitive(text) and not re.search(
        r"@|courriel|e-?mail|agenda|rendez-vous|clipboard|presse[ -]?papier|copie|copy", normal(text)
    )


class Trace:
    def __init__(self):
        self.items = deque(maxlen=35)

    def start(self, source):
        self.items.append([datetime.now().strftime("%H:%M:%S") + "   ·   " + source])

    def add(self, label, value):
        if not self.items:
            self.start("Ava")
        self.items[-1].append(f"{label}    {str(value)[:1800]}")

    def text(self):
        return "\n\n".join("\n".join(lines) for lines in reversed(self.items))

    def event(self, key, value):
        if key == "begin":
            self.start(value)
        elif key == "activation":
            a, b, hit = value
            self.start("Réveil vérifié" if hit else "Candidat rejeté")
            self.add("Vosk / acoustique", f"{a:.3f} / {b:.3f}")
        elif key == "metric":
            self.add("Durée · " + value[0], f"{value[1]:.1f} ms")
        elif key == "verification":
            name, code, fields = value
            self.add("Vérification · " + name, code + " · " + ", ".join(fields))
        elif key == "outcome":
            status, n, ok = value
            self.add("Fin", f"{status} · retours positifs {ok}/{n}")
        elif key == "audio_stats":
            count, peak, rms, gain = value
            self.add(
                "Signal · mono 16 kHz",
                f"{count} échantillons · {count / 16000:.2f} s · pic {peak:.1f} · RMS {rms:.1f} PCM · gain Whisper ×{gain:.1f}",
            )
        elif key == "vad":
            self.add("VAD Whisper", f"{value:.2f} s conservées" if value else "Aucune parole détectée")
        elif key == "capture_info":
            self.add("Capture", value)
        elif key == "asr":
            text, lang = value
            self.add(f"Whisper ({lang})", (text or "∅") if safe(text) else "Masqué")
        elif key in ("request", "normalized"):
            label = "Demande" if key == "request" else "Normalisation"
            self.add(label, value if safe(value) else "Masqué")
        elif key == "route":
            self.add("Routage", value)
        elif key == "call":
            name, args, private = value
            raw = json.dumps(args, ensure_ascii=False)
            self.add("Outil", name)
            if name == "agir_controle":
                self.add(
                    "Cible", str(args.get("reference", ""))[:8] + " · " + str(args.get("action", ""))[:14]
                )
            self.add("Arguments", raw if not private and safe(raw) else "Masqués")
        elif key == "tool":
            result = value
            if result.data and "controles" in result.data:
                self.add(
                    "Observation",
                    [
                        (r["reference"], r["type"], r["etat"], r["actions"])
                        for r in result.data["controles"]
                    ],
                )
            if result.data and "fenetres" in result.data:
                self.add("Fenêtres visibles", len(result.data["fenetres"]))
            self.add(
                f"Retour · {result.name} · {result.code} · {result.ms:.1f} ms",
                result.text if not result.private and safe(result.text) else "Résultat privé",
            )
        elif key in ("error", "mic_error", "notice"):
            self.add("État", value if safe(value) else "Masqué")
