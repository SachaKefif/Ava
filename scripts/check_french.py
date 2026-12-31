"""Contrôles réels sur une fenêtre d'essai et un profil Chrome temporaire, sans données personnelles."""

import ctypes
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import win32con as wc
import win32gui

from ava.config import Settings
from ava.runtime import build
from ava.storage import Store
from ava.tools import apps, browser, windows
from ava.verification import wait_for


def main():
    with TemporaryDirectory() as d:
        current = None
        pid = None
        actions = []

        def visible(h):
            return h == current and win32gui.IsWindow(h) and apps.window_pid(h) == pid

        def approve(name, args):
            if name == "creer_onglet":
                return visible(current) and windows.apps.window_pid(current) == chrome.pid
            if name == "saisir" and args.get("texte") != "Horizon":
                return False
            if name == "agir_controle" and args.get("controle") not in {"Apercu", "Notes"}:
                return False
            return (
                name in {"saisir", "raccourci", "inspecter_interface", "agir_controle"}
                and fixture is not None
                and (args.get("pid") == pid == fixture.pid and visible(current))
            )

        def trace(k, v):
            if k == "tool":
                actions.append((v.name, v.code))

        a = build(Settings(temperature=0), Store(Path(d)), approve, trace, confirm_local=True)
        a.reg.policy.visible = visible
        scores = []

        def ask(text, check, reset=True):
            actions.clear()
            if reset:
                a.history.clear()
                a.pending = None
            start = time.monotonic()
            answer = a.ask(text)
            passed = (
                bool(check(answer))
                and bool(actions)
                and actions[-1][1] == "ok"
                and sum(
                    name in {"agir_controle", "creer_onglet", "saisir", "raccourci"} and code == "ok"
                    for name, code in actions
                )
                == 1
            )
            scores.append(passed)
            print(passed, round(time.monotonic() - start, 2), text, actions, answer[:120], flush=True)

        def find():
            return next((h for h, _, _ in windows.windows() if apps.window_pid(h) == pid), None)

        chrome = subprocess.Popen(
            [
                str(Path(os.environ["ProgramFiles"]) / "Google/Chrome/Application/chrome.exe"),
                f"--user-data-dir={d}/chrome",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-sync",
                "about:blank",
            ]
        )
        fixture = None
        try:
            pid = chrome.pid
            assert wait_for(find, lambda: None, 8)
            current = find()

            def count():
                with browser.automation() as (u, api):
                    return len(browser.tabs(a.reg, u, api, lambda: None, current))

            for q in ["Ouvre un onglet.", "Crée un onglet.", "Rajoute un onglet."]:
                n = count()
                ask(q, lambda s: count() == n + 1)
            n = count()
            ask("Encore un, s’il te plaît.", lambda s: count() == n + 1, False)
            n = count()
            ask(
                "Je voudrais une page de plus dans un nouvel onglet et l’heure du PC.",
                lambda s: count() == n + 1 and " à " in s,
            )
        finally:
            if current and visible(current):
                win32gui.PostMessage(current, wc.WM_CLOSE, 0, 0)
            chrome.wait(timeout=10)

        fixture = subprocess.Popen([str(Path(".cache/AvaFixture.exe").resolve())])
        pid = fixture.pid
        current = None
        try:
            assert wait_for(find, lambda: None, 6)
            current = find()
            fields = []

            def collect(h, _):
                if win32gui.GetClassName(h).casefold().startswith("windowsforms10.edit."):
                    fields.append(h)
                return True

            win32gui.EnumChildWindows(current, collect, None)
            (field,) = fields

            def value():
                buf = ctypes.create_unicode_buffer(256)
                ctypes.windll.user32.SendMessageW(ctypes.c_void_p(field), wc.WM_GETTEXT, 256, buf)
                return buf.value

            ask("Dans AvaFixture, écris Horizon dans le champ Notes.", lambda _: value() == "Horizon")

            def prepare_selection(start, end):
                if value() != "Horizon":
                    win32gui.SendMessage(field, wc.WM_SETTEXT, 0, "Horizon")
                win32gui.SendMessage(field, wc.EM_SETSEL, start, end)
                assert win32gui.SendMessage(field, wc.EM_GETSEL, 0, 0) == (end << 16) | start

            prepare_selection(7, 7)
            ask(
                "Dans la fenêtre AvaFixture sélectionne tout le texte du champ Notes.",
                lambda _: (
                    value() == "Horizon" and win32gui.SendMessage(field, wc.EM_GETSEL, 0, 0) == 7 << 16
                ),
            )
            prepare_selection(0, 7)
            ask(
                "Dans AvaFixture, mets le curseur au début du champ Notes.",
                lambda _: value() == "Horizon" and win32gui.SendMessage(field, wc.EM_GETSEL, 0, 0) == 0,
            )
            ask(
                "Actionne le bouton Apercu dans la fenêtre AvaFixture.",
                lambda _: win32gui.GetWindowText(current) == "Test termine",
            )
        finally:
            if current and visible(current):
                win32gui.PostMessage(current, wc.WM_CLOSE, 0, 0)
            fixture.wait(timeout=6)
        print(sum(scores), "/", len(scores))
        assert all(scores)


if __name__ == "__main__":
    main()
