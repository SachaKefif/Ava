"""Read-only packaged checks. Synthetic PCM stays in memory."""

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
            for tool, args in [
                ("volume", {}),
                ("luminosite", {}),
                ("media", {"action": "info"}),
                ("applications", {"installees": True}),
                ("convertir", dict(valeur=1.0, source="km", cible="m")),
                ("systeme", {"info": "batterie"}),
            ]:
                r = c.agent.reg.execute(Call(name=tool, arguments=args), "", threading.Event())
                record(tool, r.code if r.ok or r.code == "failed" else r.text)
            c.submit("quelle heure est-il ?")
            for _ in range(100):
                app.processEvents()
                if not c.busy.is_set():
                    break
                time.sleep(0.025)
            record("text", not c.busy.is_set() and " à " in c.panel.answer.toPlainText())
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
                wake.reset()
                hit = any(
                    wake.feed((x[i : i + 1280] * 32767).astype("<i2").tobytes())
                    for i in range(0, len(x), 1280)
                )
                record(key + "_wake", hit)
                out = c.speech.transcribe(x, threading.Event(), True)
                record(key + "_transcript", out)
                from .audio.input import transcript
                from .commands import direct

                record(key + "_intent", [a.name for a in direct(transcript(out, True))])
            orb.dispose()
            prefs.close()
            c.panel.tray.hide()
            record("finished", True)
        except Exception:
            record("error", traceback.format_exc())
            sys_exit = 1
            raise SystemExit(sys_exit)
