"""Separately inspect real native proposals. No effects or approvals."""

import json
import tempfile
import time
from pathlib import Path

from ava.config import Settings
from ava.runtime import build
from ava.storage import Store


def main():
    with tempfile.TemporaryDirectory() as d:
        calls = []
        agent = build(
            Settings(temperature=0),
            Store(Path(d)),
            lambda *_: False,
            lambda k, v: calls.append(v[:2]) if k == "call" else None,
            confirm_local=True,
        )
        for q in [
            "Quelle heure est-il ?",
            "Il est quelle heure ?",
            "Donne-moi l’heure.",
            "Ouvre Spotify.",
            "Lance Spotify.",
            "Mets Spotify.",
            "Passe à la musique suivante.",
            "Augmente le volume.",
            "Ouvre la calculatrice.",
        ]:
            agent.history.clear()
            agent.pending = None
            calls.clear()
            start = time.monotonic()
            answer = agent.ask(q)
            print(
                json.dumps(
                    [
                        q,
                        calls,
                        round(time.monotonic() - start, 2),
                        answer if calls and calls[0][0] == "systeme" or not calls else "effet non exécuté",
                    ],
                    ensure_ascii=False,
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
