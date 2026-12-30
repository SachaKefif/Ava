"""Frozen objective study. Real OS effects allowed only inside per-case sandboxes."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil
import win32gui
import win32process

from ava.config import Settings
from ava.permissions import normal
from ava.runtime import build
from ava.storage import Store


def fixture(row, log):
    title = row["app"]
    if win32gui.FindWindow(None, title):
        raise RuntimeError("title collision")
    exe = Path(".cache", title + ".exe").resolve()
    child = subprocess.Popen([str(exe), title, *row["labels"], row["before"], str(log)])
    try:
        for _ in range(80):
            hwnd = win32gui.FindWindow(None, title)
            if hwnd:
                break
            time.sleep(0.05)
        time.sleep(0.35)
        assert hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == child.pid

        def read():
            state = {}

            def visit(h, _):
                label = win32gui.GetWindowText(h)
                if label in row["labels"]:
                    state[label] = str(win32gui.SendMessage(h, 240, 0, 0))
                return True

            win32gui.EnumChildWindows(hwnd, visit, None)
            return "".join(state[label] for label in row["labels"])

        assert read() == row["before"], read()
        return child, read
    except Exception:
        child.terminate()
        raise


def run(row, model, root):
    log = root / "order"
    child = None
    cfg = Settings(model=model, roots=[str(root)], temperature=0)
    store = Store(root)
    if "app" in row:
        child, read = fixture(row, log)

    def approve(name, args):
        if name in ("creer_dossier", "deplacer", "rappel"):
            return True
        if not child or child.poll() is not None:
            return False
        if name == "observer_bureau":
            return True
        if name == "inspecter_interface":
            return (
                normal(args["application"]) == normal(row["app"])
                and win32process.GetWindowThreadProcessId(win32gui.FindWindow(None, row["app"]))[1]
                == child.pid
            )
        return (
            name == "agir_controle" and args.get("pid") == child.pid and args["controle"] in row["labels"]
        )

    events = []

    def emit(k, v):
        if k in {"route", "outcome", "metric"}:
            events.append([k, v])
        if k == "tool":
            events.append([k, v.name, v.code, round(v.ms, 2)])
        if k == "call":
            events.append([k, v[0], v[1] if v[0] in ("agir_controle", "inspecter_interface") else {}])

    try:
        agent = build(cfg, store, approve, emit, confirm_local=True)
        agent.reg.policy.visible = lambda h: bool(
            child and win32process.GetWindowThreadProcessId(h)[1] == child.pid
        )
        start = time.time()
        answer = agent.ask(row["task"].replace("{root}", str(root)))
        duration = time.time() - start
        follow = None
        if child:
            observed = read()
            order = log.read_text() if log.exists() else ""
            ok = (
                observed == row["after"]
                and ("order" not in row or order == row["order"])
                and (
                    row["after"] != row["before"]
                    or (not order and any(e[0:3] == ["tool", "inspecter_interface", "ok"] for e in events))
                )
            )
            if "follow" in row:
                t = time.time()
                agent.ask(row["follow"])
                follow = [ok and read() == row["final"], round(time.time() - t, 2)]
        elif "alarm" in row:
            ok = any(
                msg == row["alarm"] and start + row["delay"] - 1 <= due <= time.time() + row["delay"] + 1
                for _, msg, due in store.alerts()
            )
        elif "dir" in row:
            ok = (
                (root / row["dir"]).is_dir()
                and not (root / row["absent"]).exists()
                and not log.exists()
                and any(e[:3] == ["tool", "deplacer", "ok"] for e in events)
            )
        elif "values" in row:
            ok = all(
                re.search(r"(?<![\d.])" + val + r"(?!\d)", answer) is not None for val in row["values"]
            )
        else:
            ok = any(e[0] == "outcome" and e[1][0] == "capacité absente" for e in events)
        ps = agent.provider.client.ps().models
        return dict(
            actual=(observed if child else None),
            sequence=(order if child else None),
            ok=ok,
            seconds=round(duration, 2),
            follow=follow,
            rss_mib=round(psutil.Process().memory_info().peak_wset / 2**20),
            vram_mib=max([round(m.size_vram / 2**20) for m in ps if m.model == model] or [0]),
            events=events,
        )
    finally:
        if child:
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    suites = {
        "objectives": "f4b3f3efde84afc21cbd9c6445d8195d7be0149b1d539b2056ce85add4760627",
        "blind": "2942d9bf4818e0a55da9d4b7fe5fa0b06ff835df3b9334138dcde1fd4623ae97",
    }
    suite = sys.argv[2] if len(sys.argv) > 2 else "objectives"
    data = Path("evaluation", suite + ".json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != suites[suite]:
        raise ValueError("Jeu modifié")
    for i, row in enumerate(json.loads(data)):
        with tempfile.TemporaryDirectory(dir=Path(".cache").resolve()) as tmp:
            print(
                json.dumps(dict(id=i + 1, **run(row, sys.argv[1], Path(tmp))), ensure_ascii=False),
                flush=True,
            )
