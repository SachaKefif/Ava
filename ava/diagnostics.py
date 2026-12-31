"""Packaged checks. Live microphone input requires --check-mic. PCM stays in memory."""

import json
import threading
import time
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import DATA, Settings


def check(app):
    report = {}
    with TemporaryDirectory() as d:
        path = DATA / "check.json"
        path.parent.mkdir(parents=True, exist_ok=True)

        def record(key, value):
            report[key] = value
            path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        try:
            import numpy as np
            from PySide6.QtCore import Qt

            from .audio.speech import resample
            from .audio.wake import Wake
            from .desktop.controller import Controller
            from .desktop.settings import Preferences
            from .registry import Call

            c = Controller(Settings(muted=True, speech=False), Path(d))
            c.panel.orb.setAttribute(Qt.WA_DontShowOnScreen)
            record("idle_hidden", not c.panel.orb.isVisible() and not c.panel.orb.timer.isActive())
            c.panel.setAttribute(Qt.WA_DontShowOnScreen)
            c.panel.show()
            c.start(tray=True)
            prefs = Preferences(c)
            app.processEvents()
            record("ui", not c.panel.grab().isNull())
            orb = c.panel.orb
            orb.change("listening")
            orb.advance()
            record("renderer", str(orb.backend.device) if orb.backend else "vector")
            first = orb.frame.copy()
            orb.phase += 0.9
            orb.advance()
            record(
                "animated_alpha",
                not first.isNull()
                and first != orb.frame
                and first.pixelColor(0, 0).alpha() == 0
                and first.pixelColor(first.width() // 2, first.height() // 2).alpha() > 0,
            )
            orb.change("idle")
            from .audio.devices import endpoints

            inputs, outputs = endpoints(True), endpoints(False)
            record("devices", len(inputs) + len(outputs))
            record("integrated_mic_available", any(d.integrated for d in inputs))
            record("bluetooth_inputs", sum(d.bluetooth for d in inputs))
            from .tools.accessibility import automation

            with automation() as (_, api):
                record("uia", bool(api.GetRootElement()))
            record("registry", len(c.agent.reg.tools))
            record("browser", {"onglet", "onglets", "page_web", "suivre_lien"} <= c.agent.reg.tools.keys())
            record("service_settings", len(prefs.service_buttons) == 2)
            from .integrations.google import day

            record("calendar_dates", day("demain") > day("aujourd'hui"))
            for tool, args in [
                ("volume", {}),
                ("luminosite", {}),
                ("media", {"action": "info"}),
                ("applications", {"installees": True}),
                ("convertir", dict(valeur=1.0, source="km", cible="m")),
                ("systeme", {"info": "batterie"}),
            ]:
                r = c.agent.reg.execute(
                    Call(name=tool, arguments=args), "Diagnostic local", threading.Event()
                )
                record(tool, r.code if r.ok or r.code == "failed" else r.text)
            c.agent.reg.policy.confirm_local = True
            c.agent.reg.policy.confirm = lambda *_: False
            c.submit("quelle heure est-il ?")
            for _ in range(2400):
                app.processEvents()
                if not c.busy.is_set():
                    break
                time.sleep(0.025)
            record("text", not c.busy.is_set() and " à " in c.panel.answer.toPlainText())
            if not report["text"]:
                record("text_detail", c.trace.text()[:1000])
            prefs.update_status()
            record(
                "trace",
                "systeme" in prefs.trace.toPlainText() and '"info": "heure"' in prefs.trace.toPlainText(),
            )
            from .tools import apps

            record(
                "store_catalog",
                {
                    k: ("!" in v.target)
                    for k, v in apps.catalog().items()
                    if k in ("spotify", "calculatrice")
                },
            )
            wake = Wake(c.cfg)
            for key, text in (
                ("spotify", "OK Ava, ouvre Spotify."),
                ("heure", "OK Ava, quelle heure est-il ?"),
            ):
                t = time.perf_counter()
                parts = [resample(x, hz) for x, hz in c.speech.chunks(text)]
                record(key + "_tts_ms", round((time.perf_counter() - t) * 1000))
                x = np.concatenate([np.zeros(4800), *parts, np.zeros(24000)]).astype("float32")
                from types import SimpleNamespace

                from .audio.input import FRAME, Listener

                clips = []
                scores = []
                listener = Listener(
                    c.cfg.model_copy(update={"muted": False}),
                    lambda k, v: scores.append(v[1]) if k == "activation" else None,
                    lambda samples, verified: clips.append(samples) if verified else None,
                    threading.Event(),
                )
                listener.detector = wake
                listener.active_mic = SimpleNamespace(integrated=False, bluetooth=False, synthetic=True)
                x = np.pad(x, (0, 64000))
                listener.process(x[i : i + FRAME] for i in range(0, len(x) - FRAME, FRAME))
                record(key + "_wake", bool(clips))
                record(key + "_score", max(scores, default=0))
                out = c.speech.transcribe(clips[0], threading.Event(), True) if clips else ""
                record(key + "_transcript", out)
            orb.dispose()
            prefs.close()
            c.panel.tray.hide()
            record("finished", True)
        except Exception:
            record("error", traceback.format_exc())
            sys_exit = 1
            raise SystemExit(sys_exit)


def check_mic(app):
    """Run the real hotkey path once, with dictation only. Report numbers, never words."""
    import ctypes

    from PySide6.QtCore import Qt

    from .desktop.controller import Controller

    path = DATA / "mic-check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = {"finished": False}

    def write():
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def observe(k, v):
        if k == "listener":
            _, k, v = v
        if k == "state" and v == "listening":
            mic = c.listener.active_mic
            report.update(
                listening=True, raw=c.listener.raw, integrated=bool(mic and mic.integrated), rate=16000
            )
            write()
        elif k == "audio_stats":
            report.update(samples=v[0], peak=round(v[1], 2), rms=round(v[2], 2), gain=round(v[3], 2))
        elif k == "vad":
            report["vad_seconds"] = v
        elif k == "asr":
            report["words"] = len(v[0].split())
        elif k == "metric":
            report[v[0] + "_ms"] = round(v[1])
        elif k in ("mic_error", "error"):
            report["error"] = v
        elif k == "finish":
            report["finished"] = True

    write()
    with TemporaryDirectory() as root:
        c = None
        try:
            cfg = Settings.load()
            if cfg.muted:
                report["error"] = "Micro coupé dans Ava."
                return
            c = Controller(
                cfg.model_copy(update={"wake": False, "speech": False}), Path(root), dictation_only=True
            )
            c.panel.setAttribute(Qt.WA_DontShowOnScreen)
            c.panel.orb.setAttribute(Qt.WA_DontShowOnScreen)
            c.bridge.event.connect(observe)
            c.start()
            c.tick.stop()
            # Deliver WM_HOTKEY only to our private test window. No global input injection.
            if not ctypes.windll.user32.PostMessageW(c.hwnd, 0x0312, 1, 0):
                raise ctypes.WinError()
            end = time.monotonic() + 60
            while not report["finished"] and "error" not in report and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.02)
            if not report["finished"]:
                report.setdefault("error", "Délai du test dépassé.")
        except Exception as exc:
            report["error"] = type(exc).__name__
        finally:
            if c:
                c.quit()
                report["closed"] = not c.listener or not c.listener.is_alive()
            write()
