"""Run read-only tools with real Ollama, then exercise direct routes without Ollama."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ava.config import Settings
from ava.runtime import build
from ava.storage import Store

if __name__ == "__main__":
    with TemporaryDirectory() as d:
        a = build(Settings(), Store(Path(d)), emit=lambda k, v: print(k, v, flush=True))
        a.reg.tools = {n: t for n, t in a.reg.tools.items() if n in ("systeme", "calcul")}
        for text in (
            "Quelle heure est-il et combien de batterie me reste-t-il ?",
            "Calcule le produit de 12 et 9, puis divise le résultat par trois.",
        ):
            print(text, flush=True)
            t = perf_counter()
            print(a.ask(text), round(perf_counter() - t, 3), flush=True)
        a = build(Settings(endpoint="http://127.0.0.1:1"), Store(Path(d)))
        for text in (
            "Il est quelle heure ?",
            "Donne-moi l'heure.",
            "Tu as l’heure ?",
            "Quelle heure est-il et combien de batterie me reste-t-il ?",
        ):
            print(text, a.ask(text), flush=True)
