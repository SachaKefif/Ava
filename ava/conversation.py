import json
from collections import deque

from .permissions import sensitive


class Conversation:
    def __init__(self, store):
        self.store = store
        self.turns = deque(maxlen=4)

    def context(self):
        facts = self.store.facts()[:6] if self.store else []
        return json.dumps(
            {
                "historique": list(self.turns)[-2:],
                "memoire": [x[:110] for _, x in facts if not sensitive(x)],
            },
            ensure_ascii=False,
        )

    def record(self, text, results, reply):
        if any(
            r.name
            in {
                "page_web",
                "suivre_lien",
                "onglets",
                "onglet",
                "presse_papiers",
                "souvenirs",
                "memoriser",
                "oublier",
                "rappel",
                "rappels",
                "capture",
            }
            for r in results
        ):
            return
        evidence = [
            (
                r.name,
                r.code,
                (
                    r.text[:90]
                    if (not r.private or r.name == "agir_controle") and not sensitive(r.text)
                    else ""
                ),
            )
            for r in results[-4:]
        ]
        self.turns.append((text[:280], evidence or reply[:140]))
