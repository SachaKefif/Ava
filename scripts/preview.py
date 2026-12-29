from PySide6.QtWidgets import QApplication

from ava.config import Settings
from ava.desktop.visual import STYLE, icon

if __name__ == "__main__":
    app = QApplication([])
    app.setStyleSheet(STYLE)
    px = icon().pixmap(128, 128)
    px.save(".cache/Ava.ico", "ICO")
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from ava.desktop.controller import Controller

    with TemporaryDirectory() as d:
        c = Controller(Settings(muted=True), Path(d))
        from PySide6.QtCore import Qt

        c.panel.setAttribute(Qt.WA_DontShowOnScreen)
        c.panel.show()
        app.processEvents()
        c.panel.grab().save(".cache/preview.png")
        from ava.desktop.settings import Preferences

        prefs = Preferences(c)
        prefs.setAttribute(Qt.WA_DontShowOnScreen)
        prefs.show()
        app.processEvents()
        prefs.grab().save(".cache/prefs.png")
        for i in range(prefs.tabs.count()):
            prefs.tabs.setCurrentIndex(i)
            app.processEvents()
            prefs.grab().save(f".cache/prefs-{i}.png")
        c.panel.tray.hide()
