import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QSharedMemory, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from ..config import DATA, Settings
from .controller import Controller
from .visual import STYLE, icon


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("Ava")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon())
    app.setQuitOnLastWindowClosed(False)
    if "--preview" in sys.argv:
        from .presence import Presence

        try:
            cfg = Settings.load()
        except ValueError:
            cfg = Settings()
        presence = Presence(cfg)
        presence.preview(cfg.orb_size, cfg.orb_screen)
        QTimer.singleShot(4350, app.quit)
        app.exec()
        return
    if "--check-mic" in sys.argv:
        from ..diagnostics import check_mic

        check_mic(app)
        return
    if "--check" in sys.argv:
        from ..diagnostics import check

        check(app)
        return
    lock = QSharedMemory("AvaLocalDesktop")
    if not lock.create(1):
        if "--tray" not in sys.argv and lock.attach():
            lock.lock()
            lock.data()[0] = 1
            lock.unlock()
        return
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.WARNING,
        handlers=[RotatingFileHandler(DATA / "ava.log", maxBytes=200000, backupCount=2, encoding="utf-8")],
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.getLogger("ava.audio.input").setLevel(logging.INFO)
    for package in ("httpx", "httpcore", "ollama", "huggingface_hub", "faster_whisper", "piper_tts"):
        logging.getLogger(package).disabled = True
    try:
        cfg = Settings.load()
    except Exception:
        cfg = Settings(muted=True, roots=[], startup=False)
        QMessageBox.warning(
            None, "Ava", "Configuration illisible. Micro coupé, accès aux dossiers désactivé."
        )
    c = Controller(cfg)
    if cfg.startup:
        from .startup import configure

        try:
            configure(True)
        except OSError:
            c.emit("notice", "Impossible d’activer le lancement à la connexion Windows.")

    def show_existing():
        lock.lock()
        requested = lock.data()[0]
        lock.data()[0] = 0
        lock.unlock()
        if requested:
            c.panel.reveal()

    tick = QTimer()
    tick.timeout.connect(show_existing)
    tick.start(800)
    c.start(tray="--text" not in sys.argv)
    app.exec()
    lock.detach()
