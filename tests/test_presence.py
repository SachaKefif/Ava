import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication

from ava.config import Settings
from ava.desktop.controller import Controller
from ava.desktop.presence import Presence, placement, screen_for
from ava.desktop.settings import Preferences


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize(
    "work",
    [
        QRect(0, 0, 1920, 1032),
        QRect(-1920, 45, 1920, 1035),
        QRect(1920, -1440, 2560, 1390),
        QRect(50, 0, 1550, 900),
        QRect(-1366, 0, 1316, 768),
        QRect(0, 0, 1280, 680),
    ],
)
@pytest.mark.parametrize("size", [96, 168, 300])
def test_monitor_placement(work, size):
    rect = placement(work, size)
    assert work.contains(rect)
    assert rect.right() == work.right() - 8 and rect.bottom() == work.bottom() - 8
    assert rect.width() == rect.height() == round(size * 1.275)


def test_lifecycle_and_transparency(app):
    view = Presence(Settings())
    view.setAttribute(Qt.WA_DontShowOnScreen)
    try:
        assert not view.isVisible() and not view.timer.isActive()
        flags = view.windowFlags()
        for flag in (
            Qt.FramelessWindowHint,
            Qt.WindowDoesNotAcceptFocus,
            Qt.WindowStaysOnTopHint,
            Qt.WindowTransparentForInput,
        ):
            assert flags & flag
        assert view.testAttribute(Qt.WA_TranslucentBackground)
        assert view.testAttribute(Qt.WA_ShowWithoutActivating)
        view.change("listening")
        view.level(0.8)
        view.advance()
        assert view.timer.isActive() and view.isVisible()
        first = view.frame.copy()
        assert first.pixelColor(0, 0).alpha() == 0
        assert first.pixelColor(first.width() // 2, first.height() // 2).alpha() > 0
        view.phase += 0.9
        view.advance()
        assert first != view.frame
        view.change("thinking")
        view.change("idle")
        view.until = 0
        for _ in range(10):
            view.last -= 0.07
            view.advance()
            if not view.timer.isActive():
                break
        assert not view.isVisible() and not view.timer.isActive()
        assert view.frame.isNull()
        view.free_gpu()
        assert view.backend is None
    finally:
        view.dispose()


def test_voice_never_opens_keyboard_palette(tmp_path, app):
    c = Controller(Settings(muted=True), tmp_path)
    orb = c.panel.orb
    orb.setAttribute(Qt.WA_DontShowOnScreen)
    c.start()
    try:
        assert not orb.isVisible() and not c.panel.isVisible()
        for state in ("listening", "transcribing", "thinking", "executing", "speaking"):
            c.receive("state", state)
            assert not c.panel.isVisible()
            assert orb.isVisible() and orb.state == state
        c.receive("finish", None)
        assert orb.state == "idle"
    finally:
        import ctypes

        ctypes.windll.user32.UnregisterHotKey(c.hwnd, 1)
        c.tick.stop()
        c.panel.tray.hide()
        orb.dispose()


def test_preferences_preview_does_not_save(tmp_path, app):
    c = Controller(Settings(muted=True), tmp_path)
    orb = c.panel.orb
    orb.setAttribute(Qt.WA_DontShowOnScreen)
    d = Preferences(c)
    try:
        assert screen_for("missing-monitor") == app.primaryScreen()
        d.fields["orb_size"].setValue(224)
        d.preview()
        assert orb.previewing and orb.diameter == 224
        assert c.cfg.orb_size == 168
        orb.change("listening")
        assert not orb.previewing and orb.diameter == 168
        assert not c.panel.isVisible()
    finally:
        orb.dispose()
        d.close()
        c.panel.tray.hide()


def test_software_rendering(app):
    view = Presence(Settings())
    view.failed = True
    view.setAttribute(Qt.WA_DontShowOnScreen)
    try:
        view.change("speaking")
        view.advance()
        image = view.frame.copy()
        view.phase += 1
        view.advance()
        assert not image.isNull() and image != view.frame
        assert image.pixelColor(0, 0).alpha() == 0
    finally:
        view.dispose()
