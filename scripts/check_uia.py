"""Exercise UIA on a dedicated local test window only."""

import subprocess
import threading
import time
from pathlib import Path

import win32gui
import win32process

from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry
from ava.tools import accessibility


def run():
    child = subprocess.Popen(
        [str(Path(".cache/AvaFixture.exe").resolve())], creationflags=subprocess.CREATE_NO_WINDOW
    )
    try:
        for i in range(50):
            hwnd = win32gui.FindWindow(None, "AvaFixture")
            if hwnd:
                break
            time.sleep(0.1)
        assert hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == child.pid

        def approve(name, args):
            if name == "inspecter_interface":
                return args["application"] == "AvaFixture" and args.get("pid") == child.pid
            return (
                args.get("application") == "AvaFixture.exe"
                and args.get("pid") == child.pid
                and args.get("controle") in {"Apercu", "Gain"}
            )

        reg = Registry(Policy(Settings(), approve))
        accessibility.install(reg)
        scope = {}

        def call(name, **args):
            r = reg.execute(Call(name=name, arguments=args), "Test", threading.Event(), scope=scope)
            print(r)
            assert r.ok
            return r

        import sys

        if "--agent" in sys.argv:
            from ava.agent import Agent
            from ava.provider import Ollama

            cfg = Settings()
            agent = Agent(reg, Ollama(cfg), lambda k, v: print(k, v, flush=True))
            print(agent.ask("Dans la fenêtre AvaFixture, utilise le bouton intitulé Apercu."))
        else:
            result = call("inspecter_interface", application="AvaFixture")
            target = next(
                t
                for t in result.data["controles"]
                if t["nom"] == ("Gain" if "--keyboard" in sys.argv else "Apercu")
            )
            call(
                "agir_controle",
                reference=target["reference"],
                action="droite"
                if "--keyboard" in sys.argv
                else "cliquer"
                if "--pointer" in sys.argv
                else "activer",
            )
        for _ in range(20):
            if win32gui.GetWindowText(hwnd) == "Test termine":
                return
            time.sleep(0.1)
        raise AssertionError("Le bouton n’a pas réagi")
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait()


if __name__ == "__main__":
    run()
