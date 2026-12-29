"""Volatile per-session diagnostics. Never persist transcripts or log clipboard data."""

import json
import re
from collections import deque
from datetime import datetime

from ..permissions import normal, sensitive


def safe(text):
    return not sensitive(text) and not re.search(r"clipboard|presse[ -]?papier|copie|copy", normal(text))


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
            self.add("Arguments", raw if not private and safe(raw) else "Masqués")
        elif key == "tool":
            result = value
            self.add(
                f"Retour · {result.name} · {result.code} · {result.ms:.1f} ms",
                result.text if not result.private and safe(result.text) else "Résultat privé",
            )
        elif key in ("error", "mic_error", "notice"):
            self.add("État", value if safe(value) else "Masqué")
