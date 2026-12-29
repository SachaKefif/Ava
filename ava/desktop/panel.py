"""The tray owns the optional keyboard palette. Voice activation never opens it."""

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .presence import Presence
from .visual import STATES, button, icon, label


class Bridge(QObject):
    event = Signal(str, object)


class Panel(QWidget):
    def __init__(self, controller):
        super().__init__(
            None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.c = controller
        self.orb = Presence(controller.cfg)
        self.setWindowTitle("Ava")
        self.setWindowIcon(icon())
        self.setFixedWidth(492)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("console")
        outer.addWidget(box)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(20, 14, 20, 13)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(label("AVA", "brand"))
        self.state = label("", "status")
        head.addSpacing(5)
        head.addWidget(self.state)
        head.addStretch()
        head.addWidget(button("Réglages", controller.settings, "quiet"))
        hide = button("×", self.hide, "close")
        hide.setToolTip("Masquer · Échap")
        hide.setAccessibleName("Masquer")
        head.addWidget(hide)
        lay.addLayout(head)
        self.answer = QPlainTextEdit()
        self.answer.setObjectName("reply")
        self.answer.setReadOnly(True)
        self.answer.setFixedHeight(92)
        self.answer.hide()
        lay.addWidget(self.answer)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setObjectName("compose")
        self.entry.setPlaceholderText("Écrire à Ava…")
        self.entry.setMaxLength(2000)
        self.entry.returnPressed.connect(self.send)
        row.addWidget(self.entry)
        send = button("↑", self.send, "primary")
        send.setFixedSize(38, 36)
        send.setAccessibleName("Envoyer")
        send.setToolTip("Envoyer · Entrée")
        row.addWidget(send)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.mic = button("", controller.mute, "quiet")
        self.talk = button("Parler", controller.ptt, "quiet")
        self.cancel = button("Annuler", controller.cancel, "quiet")
        for w in (self.mic, self.talk, self.cancel):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(label("Ctrl + Alt + Espace", "hint"))
        lay.addLayout(row)
        self.escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.escape.activated.connect(self.hide)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu()
        self.menu.addAction("Écrire à Ava", self.reveal)
        self.speak_action = self.menu.addAction("Parler", controller.ptt)
        self.stop_action = self.menu.addAction("Annuler", controller.cancel)
        self.mute_action = self.menu.addAction("Couper le micro", controller.mute)
        self.menu.addSeparator()
        self.menu.addAction("Réglages", controller.settings)
        self.menu.addAction("Libérer les modèles", controller.release)
        self.menu.addSeparator()
        self.menu.addAction("Quitter", controller.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda why: self.reveal() if why == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        self.refresh()
        self.change("idle")

    def refresh(self):
        off = self.c.cfg.muted
        self.orb.cfg = self.c.cfg
        self.mic.setText("Micro coupé" if off else "Couper micro")
        self.mute_action.setText("Activer le micro" if off else "Couper le micro")
        self.mic.setObjectName("muted" if off else "quiet")
        self.mic.style().unpolish(self.mic)
        self.mic.style().polish(self.mic)
        self.talk.setEnabled(not off)
        self.speak_action.setEnabled(not off)
        if self.orb.state == "idle":
            self.change("idle")

    def change(self, state):
        self.orb.change(state)
        text = STATES[state]
        if state == "idle":
            if self.c.cfg.muted:
                text = "Micro coupé"
            elif not self.c.cfg.wake:
                text = "Activation manuelle"
            elif not self.c.ready:
                text = "Préparation du micro…"
            else:
                text = "En veille · OK Ava"
        self.state.setText(text)
        self.tray.setToolTip("Ava · " + text)
        self.cancel.setEnabled(state not in ("idle", "error"))
        self.stop_action.setEnabled(self.cancel.isEnabled())

    def send(self):
        if self.entry.text().strip() and self.c.submit(self.entry.text().strip()):
            self.entry.clear()

    def show_text(self, text):
        self.answer.setPlainText(text)
        self.answer.setVisible(bool(text))
        QTimer.singleShot(0, self.adjustSize)

    def reveal(self):
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.setFixedWidth(min(area.width() - 20, 492))
        self.adjustSize()
        self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()
        self.entry.setFocus()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def nativeEvent(self, kind, message):
        if kind in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            from ctypes.wintypes import MSG

            msg = MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == 1:
                if self.c.busy.is_set() or self.c.listener and self.c.listener.recording:
                    self.c.cancel()
                else:
                    self.c.ptt()
                return True, 0
        return super().nativeEvent(kind, message)
