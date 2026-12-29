"""Non-activating desktop surface. All geometry is in Qt desktop coordinates."""

import logging
import math
import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from .glass import Glass
from .visual import draw_pearl

# Flow speed, spectral shift, rose tint, displacement
MOODS = {
    "idle": (0.44, 0.0, 0.0, 0.68),
    "listening": (0.87, -0.9, 0.0, 0.90),
    "transcribing": (1.19, 0.28, 0.0, 0.76),
    "observing": (1.05, 1.31, 0.12, 0.74),
    "thinking": (1.46, 1.63, 0.02, 0.96),
    "executing": (1.78, -1.43, 0.0, 1.07),
    "speaking": (0.92, 0.56, 0.05, 0.92),
    "error": (0.53, 0.7, 0.84, 0.79),
}


def placement(work, diameter):
    """Allow room for the shader silhouette, including on screens left of the primary."""
    side = min(round(diameter * 1.275), work.width(), work.height())
    inset = max(0, min(8, work.width() - side, work.height() - side))
    return QRect(work.right() + 1 - side - inset, work.bottom() + 1 - side - inset, side, side)


def screen_for(preference):
    app = QApplication.instance()
    if preference == "cursor":
        return app.screenAt(QCursor.pos()) or app.primaryScreen()
    return next((s for s in app.screens() if s.name() == preference), app.primaryScreen())


class Presence(QWidget):
    def __init__(self, cfg):
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowTransparentForInput
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowTitle("Ava · Présence")
        self.cfg = cfg
        self.backend = None
        self.failed = False
        self.frame = QImage()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.reclaim = QTimer(self)
        self.reclaim.setSingleShot(True)
        self.reclaim.timeout.connect(self.free_gpu)
        self.state = "idle"
        self.mood = MOODS["idle"]
        self.phase = 0.62
        self.envelope = self.activity = self.target = 0.0
        self.last = self.last_level = self.until = 0.0
        self.screen_name = ""
        self.previewing = False
        app = QApplication.instance()
        for screen in app.screens():
            self.watch(screen)
        app.screenAdded.connect(self.watch)
        app.screenRemoved.connect(self.reposition)
        app.primaryScreenChanged.connect(self.reposition)
        app.aboutToQuit.connect(self.dispose)

    def watch(self, screen):
        screen.availableGeometryChanged.connect(self.reposition)
        screen.geometryChanged.connect(self.reposition)
        screen.logicalDotsPerInchChanged.connect(self.reposition)

    def reposition(self, *_):
        if not self.timer.isActive():
            return
        screens = QApplication.screens()
        if not screens:
            return
        screen = next((s for s in screens if s.name() == self.screen_name), None) or screen_for(
            self.preferred
        )
        self.screen_name = screen.name()
        geo = placement(screen.availableGeometry(), self.diameter)
        if self.screen() != screen:
            self.setScreen(screen)
        self.setFixedSize(geo.size())
        self.move(geo.topLeft())

    def preview(self, diameter, screen):
        if self.timer.isActive() and not self.previewing and self.state != "idle":
            return
        self.change("listening", (diameter, screen))

    def change(self, state, preview=None):
        now = time.monotonic()
        if state == "idle":
            if self.state == "error":
                self.until = max(self.until, now + 0.65)
            self.state = "idle"
            self.target = 0.0
            self.previewing = False
            return
        start = not self.timer.isActive()
        position = start or preview is not None or self.previewing
        self.previewing = preview is not None
        self.state = state
        self.until = now + (3.6 if self.previewing else 0.72 if state == "error" else 0.32)
        if start:
            self.reclaim.stop()
            self.last = now
            self.timer.start(33 if self.cfg.profile == "Économie" or self.failed else 16)
        if position:
            self.diameter, self.preferred = preview or (self.cfg.orb_size, self.cfg.orb_screen)
            self.screen_name = screen_for(self.preferred).name()
            self.reposition()
        if start:
            self.frame = QImage()
            self.show()

    def level(self, level):
        if self.state not in ("listening", "speaking"):
            return
        self.target = max(0.0, min(1.0, level))
        self.last_level = time.monotonic()

    def advance(self):
        now = time.monotonic()
        dt = min(0.08, max(0.0, now - self.last))
        self.last = now
        if (self.previewing or self.state == "error") and now >= self.until:
            self.state = "idle"
            self.previewing = False
        leaving = self.state == "idle" and now >= self.until
        self.envelope = max(0.0, min(1.0, self.envelope + dt * (-2.15 if leaving else 2.85)))
        if self.envelope <= 0.0 and leaving:
            self.hide()
            self.timer.stop()
            self.frame = QImage()
            self.activity = self.target = 0.0
            self.mood = MOODS["idle"]
            self.reclaim.start(1500 if self.cfg.profile == "Économie" else 20000)
            return
        if now - self.last_level > 0.13:
            self.target = 0.0
        self.activity += (self.target - self.activity) * (
            1 - math.exp(-dt * (17 if self.activity < self.target else 6))
        )
        k = 1 - math.exp(-dt * 5.2)
        self.mood = tuple(a + (b - a) * k for a, b in zip(self.mood, MOODS[self.state]))
        speed, hue, warmth, strength = self.mood
        self.phase += dt * (speed + 0.37 * self.activity)
        energy = 0.085 + 0.056 * math.sin(2.4 * self.phase) + 0.83 * self.activity
        strength += 0.26 * self.activity
        # The shader runs only while visible. Draw at native pixel density with modest supersampling.
        size = min(768, round(self.width() * self.devicePixelRatioF() * 1.25))
        if not self.failed:
            try:
                if self.backend is None:
                    self.backend = Glass()
                self.frame = self.backend.render(size, self.phase, energy, hue, warmth, strength)
            except Exception:
                logging.exception("OpenGL · rendu de secours")
                self.failed = True
                self.timer.setInterval(33)
                self.free_gpu()
        if self.failed:
            self.frame = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
            self.frame.fill(Qt.transparent)
            p = QPainter(self.frame)
            draw_pearl(p, size, self.phase, energy, warmth)
            p.end()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        if not self.frame.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            f = self.envelope**2 * (3.0 - 2.0 * self.envelope)
            p.setOpacity(f)
            side = self.width() * (
                0.65 + 0.334 * f + 0.018 * math.sin(self.phase * 2.15) + 0.025 * self.activity
            )
            x = (self.width() - side) * 0.5
            y = x + (1.0 - f) * self.height() * 0.074 + 1.6 * math.sin(self.phase * 1.32)
            p.drawImage(QRectF(x, y, side, side), self.frame)
        p.end()

    def free_gpu(self):
        if self.backend:
            self.backend.close()
            self.backend = None

    def dispose(self):
        self.timer.stop()
        self.reclaim.stop()
        self.hide()
        self.free_gpu()
