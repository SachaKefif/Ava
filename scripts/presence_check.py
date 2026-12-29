"""Live rendering and Win32 window checks. No mic, audio, LLM or desktop captures."""

import json
import time
from pathlib import Path

import win32con as wc
import win32gui
from PySide6.QtWidgets import QApplication

from ava.config import Settings
from ava.desktop.presence import Presence, placement


def check():
    app = QApplication.instance() or QApplication([])
    cfg = Settings(muted=True)
    view = Presence(cfg)
    before = win32gui.GetForegroundWindow()
    report = {"initial_idle": not view.isVisible() and not view.timer.isActive()}

    def wait(seconds):
        start = time.perf_counter()
        while time.perf_counter() - start < seconds:
            app.processEvents()
            time.sleep(0.002)

    try:
        view.change("listening")
        wait(0.72)
        hwnd = int(view.winId())
        ex = win32gui.GetWindowLong(hwnd, wc.GWL_EXSTYLE)
        report.update(
            renderer=view.backend.device if view.backend else "vector",
            noactivate=bool(ex & 0x08000000),
            tool=bool(ex & wc.WS_EX_TOOLWINDOW),
            topmost=bool(ex & wc.WS_EX_TOPMOST),
            clickthrough=bool(ex & wc.WS_EX_TRANSPARENT),
            layered=bool(ex & wc.WS_EX_LAYERED),
            focus_before=before,
            focus_after=win32gui.GetForegroundWindow(),
            position=list(view.geometry().getRect()),
            screen=list(view.screen().availableGeometry().getRect()),
            dpr=view.devicePixelRatioF(),
            placed=view.geometry() == placement(view.screen().availableGeometry(), cfg.orb_size),
        )
        t = time.perf_counter()
        ticks = []
        view.timer.timeout.connect(lambda: ticks.append(time.perf_counter()))
        for state in ("listening", "transcribing", "thinking", "executing", "speaking", "error"):
            view.change(state)
            view.level(0.68)
            wait(0.36)
            im = view.grab().toImage()
            im.save(".cache/" + state + ".png")
            report[state] = [
                im.pixelColor(0, 0).alpha(),
                im.pixelColor(im.width() // 2, im.height() // 2).alpha(),
            ]
        report["frame_rate"] = round(len(ticks) / (time.perf_counter() - t), 1)
        view.change("idle")
        wait(1.45)
        report["hidden"] = not view.isVisible() and not view.timer.isActive()
        report["focus_unchanged"] = before == report["focus_after"] == win32gui.GetForegroundWindow()
    finally:
        view.dispose()
    print(json.dumps(report, indent=2))
    Path(".cache/check_presence.json").write_text(json.dumps(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    check()
