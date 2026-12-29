import ctypes
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ava.config import Settings
from ava.desktop.controller import Controller
from ava.desktop.settings import Preferences


def test_desktop(tmp_path):
    app = QApplication.instance() or QApplication([])
    c = Controller(Settings(muted=True, speech=False), tmp_path)
    c.panel.setAttribute(Qt.WA_DontShowOnScreen)
    c.panel.orb.setAttribute(Qt.WA_DontShowOnScreen)
    c.panel.show()
    app.processEvents()
    assert c.panel.mic.text() == "Micro coupé"
    prefs = Preferences(c)
    assert "Diagnostic" in [prefs.tabs.tabText(i) for i in range(prefs.tabs.count())]
    assert prefs.fields["model"].currentText() == "qwen2.5:7b"
    assert c.submit("quelle heure est-il ?")
    for i in range(120):
        app.processEvents()
        if not c.busy.is_set():
            break
        time.sleep(0.025)
    assert " à " in c.panel.answer.toPlainText()
    assert not c.panel.orb.timer.isActive() or c.panel.orb.state == "idle"
    prefs.update_status()
    log = prefs.trace.toPlainText()
    assert "systeme" in log and '"info": "heure"' in log
    assert c.panel.answer.toPlainText() in log
    events = []
    c.ptt = lambda: events.append(True)
    ctypes.windll.user32.PostMessageW(int(c.panel.winId()), 0x0312, 1, 0)
    for i in range(10):
        app.processEvents()
    assert events
    c.panel.close()
    assert not c.panel.isVisible()
    prefs.close()
    c.panel.orb.dispose()
    c.panel.tray.hide()
