"""Live desktop test. Only fresh instances of two Store packages, never a user's session."""

import tempfile
import threading
import time
from pathlib import Path

import psutil
import win32gui

from ava.config import Settings
from ava.registry import Call
from ava.runtime import build
from ava.storage import Store
from ava.tools.apps import process_app_id, resolve, window_pid
from ava.tools.windows import windows


def main():
    for name, package, start, close in [
        (
            "calculatrice",
            "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App",
            "Ouvre la calculatrice.",
            "Ferme la calculatrice.",
        ),
        (
            "Solitaire",
            "Microsoft.MicrosoftSolitaireCollection_8wekyb3d8bbwe!App",
            "Lance le jeu Solitaire.",
            "Ferme le jeu Solitaire.",
        ),
    ]:
        if resolve(name).target != package:
            continue
        before = set(psutil.pids())
        if any(process_app_id(pid) == package for pid in before):
            print(name, "déjà actif, ignoré")
            continue

        def targets():
            return [
                h
                for h, _, _ in windows()
                if window_pid(h) not in before and process_app_id(window_pid(h)) == package
            ]

        def approve(n, args):
            if n == "ouvrir_application":
                return not closing and args["cible"] == package and not targets()
            return n == "fermer" and closing and args["hwnd"] == handle and handle in targets()

        with tempfile.TemporaryDirectory() as d:
            calls = []

            def trace(k, v):
                if k == "tool":
                    calls.append((v.name, v.code))

            a = build(Settings(temperature=0), Store(Path(d)), approve, trace, confirm_local=True)
            handle = None
            closing = False
            t = time.monotonic()
            a.ask(start)
            opened = targets()
            print(name, "ouverture", calls, len(opened), round(time.monotonic() - t, 2), flush=True)
            if not opened and not any(
                k == "ouvrir_application" and c in ("ok", "unverified") for k, c in calls
            ):
                r = a.reg.execute(
                    Call(name="ouvrir_application", arguments={"nom": name}), start, threading.Event()
                )
                print("diagnostic natif", r.code, flush=True)
            for _ in range(50):
                if targets():
                    break
                time.sleep(0.1)
            opened = targets()
            if len(opened) != 1:
                print(name, "cible non unique", len(opened))
                continue
            print(name, "fenêtre identifiée", round(time.monotonic() - t, 2), flush=True)
            handle = opened[0]
            closing = True
            time.sleep(2)
            if handle not in targets():
                continue
            calls.clear()
            t = time.monotonic()
            a.ask(close)
            print(
                name,
                "fermeture",
                calls,
                not win32gui.IsWindow(handle),
                round(time.monotonic() - t, 2),
                flush=True,
            )
            if handle in targets() and not any(
                k == "fermer" and c in ("ok", "unverified") for k, c in calls
            ):
                r = a.reg.execute(Call(name="fermer", arguments={"nom": name}), close, threading.Event())
                print("diagnostic natif", r.code, not win32gui.IsWindow(handle), flush=True)


if __name__ == "__main__":
    main()
