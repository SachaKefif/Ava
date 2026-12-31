"""Live effects in an isolated Chromium window and a fresh Windows utility only."""

import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil
import win32con
import win32gui

from ava.config import Settings
from ava.runtime import build
from ava.storage import Store
from ava.tools import apps, windows
from ava.verification import wait_for


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        title = self.path.strip("/")
        other = {"Jade": "Indigo", "Indigo": "Cobalt", "Cobalt": "Jade"}.get(title)
        if not other:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            f'<title>AvaLab {title}</title><p>Nuance {title}</p><a href="/{other}">Vers {other}</a>'.encode()
        )

    def log_message(self, *args):
        pass


def main():
    chrome = Path(os.environ["ProgramFiles"]) / "Google/Chrome/Application/chrome.exe"
    charmap = Path(os.environ["SystemRoot"]) / "System32/charmap.exe"
    assert chrome.is_file() and Path(apps.resolve("Table des caractères").target) == charmap
    if any(
        p.info["name"] and p.info["name"].lower() == "charmap.exe" for p in psutil.process_iter(["name"])
    ):
        raise RuntimeError("Table des caractères déjà active, test ignoré.")
    with TemporaryDirectory() as d, ThreadingHTTPServer(("127.0.0.1", 0), Pages) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://ava.test:{server.server_port}"
        profile = Path(d) / "profile"
        proc = subprocess.Popen(
            [
                str(chrome),
                f"--user-data-dir={profile}",
                "--no-first-run",
                # Test only. Keep this isolated renderer active behind other windows.
                "--disable-backgrounding-occluded-windows",
                "--disable-features=CalculateNativeWinOcclusion",
                "--no-default-browser-check",
                "--disable-sync",
                "--disable-background-networking",
                "--no-proxy-server",
                "--host-resolver-rules=MAP ava.test 127.0.0.1",
                origin + "/Jade",
                origin + "/Cobalt",
            ]
        )
        own = set()

        def fresh():
            return [
                h
                for h, e, t in windows.windows()
                if e == "chrome" and apps.window_pid(h) == proc.pid and t.startswith("AvaLab")
            ]

        def utility():
            return [
                h
                for h, e, _ in windows.windows()
                if e == "charmap" and Path(psutil.Process(apps.window_pid(h)).exe()) == charmap
            ]

        def approve(name, args):
            if name == "ouvrir_application":
                return Path(args["cible"]) == charmap and not utility()
            if name in {"fenetre", "fermer"}:
                return args["hwnd"] in own and args["hwnd"] in utility()
            if name == "onglet":
                return args["cle"][0] in fresh() and (
                    args["action"] == "activer" or "Cobalt" in args["titre"]
                )
            if name == "suivre_lien":
                return args["destination"] == origin + "/Indigo" and args["binding"][0] in fresh()
            return name in {"page_web", "onglets"}

        calls = []

        def trace(k, v):
            if k == "tool":
                if not v.ok:
                    print(v.text)
                calls.append((v.name, v.code))

        a = build(Settings(temperature=0), Store(Path(d)), approve, trace, confirm_local=True)
        a.reg.policy.visible = lambda h: h in fresh() or h in own

        def ask(text, verify):
            calls.clear()
            a.history.clear()
            start = time.monotonic()
            answer = a.ask(text)
            ok = bool(verify(answer))
            print(ok, round(time.monotonic() - start, 2), text, calls, flush=True)
            return ok

        try:
            assert wait_for(fresh, lambda: None, 10)
            h = fresh()[0]
            tests = [
                ask(
                    "Affiche l’onglet Cobalt et donne-moi l’heure du PC.",
                    lambda s: " à " in s and "Cobalt" in win32gui.GetWindowText(h),
                )
            ]
            tests.append(
                ask(
                    "Bascule vers l’onglet Jade puis lis le texte de la page.",
                    lambda s: "Nuance Jade" in s and "Jade" in win32gui.GetWindowText(h),
                )
            )
            tests.append(
                ask(
                    "Suis le lien Vers Indigo de la page active.",
                    lambda s: "Indigo" in win32gui.GetWindowText(h),
                )
            )
            tests.append(
                ask(
                    "Ferme uniquement l’onglet Cobalt.",
                    lambda s: ("onglet", "ok") in calls and "fermé" in s and bool(fresh()),
                )
            )
            tests.append(
                ask(
                    "Démarre la Table des caractères et indique la mémoire utilisée.",
                    lambda s: bool(utility()) and "Mémoire" in s,
                )
            )
            own.update(utility())
            if own:
                tests.append(
                    ask(
                        "Réduis la fenêtre de la Table des caractères.",
                        lambda _: all(win32gui.IsIconic(w) for w in own),
                    )
                )
                tests.append(ask("Ferme la Table des caractères.", lambda _: not utility()))
            assert len(tests) == 7 and all(tests), tests
        finally:
            for w in fresh() + [x for x in utility() if x in own]:
                win32gui.PostMessage(w, win32con.WM_CLOSE, 0, 0)
            server.shutdown()
            proc.wait(timeout=12)
            time.sleep(1)


if __name__ == "__main__":
    main()
