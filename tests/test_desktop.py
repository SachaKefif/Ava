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
    assert "Services" in [prefs.tabs.tabText(i) for i in range(prefs.tabs.count())]
    assert len(prefs.service_buttons) == 2
    assert prefs.fields["model"].currentText() == "qwen2.5:7b"
    from unittest.mock import Mock

    c.agent.provider = Mock()
    c.agent.provider.chat.side_effect = [
        {"tool_calls": [dict(function=dict(name="systeme", arguments={"info": "heure"}))]},
        {"content": "fin"},
    ]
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


def test_audio_preferences_keep_independent_devices_and_require_consent(tmp_path, monkeypatch):
    from ava.audio.devices import Endpoint
    from ava.desktop import settings

    app = QApplication.instance() or QApplication([])
    assert app is not None
    internal = Endpoint("mic", "Microphone Array", True, integrated=True, transport_known=True)
    headset = Endpoint("bt", "Bluetooth headset", True, bluetooth=True, transport_known=True)
    output = Endpoint("stereo", "Bluetooth headphones Stereo", False, bluetooth=True)
    monkeypatch.setattr(
        settings, "endpoints", lambda direction: [headset, internal] if direction else [output]
    )
    c = Controller(Settings(muted=True, speech=False, speaker=output.id), tmp_path)
    prefs = Preferences(c)
    try:
        assert prefs.fields["mic"].currentData() == "integrated"
        assert prefs.fields["speaker"].currentData() == output.id
        assert prefs.fields["muted"].isChecked()
        prefs.fields["mic"].setCurrentIndex(prefs.fields["mic"].findData(headset.id))
        assert "mains libres" in prefs.mic_hint.text()
        data = c.cfg.model_dump()
        data["mic"] = headset.id
        monkeypatch.setattr(settings, "confirm", lambda *_: False)
        assert not prefs.approve_input(data)
        assert not data["bluetooth_consent"]
        monkeypatch.setattr(settings, "confirm", lambda *_: True)
        assert prefs.approve_input(data)
        assert data["bluetooth_consent"] == headset.id
        assert data["speaker"] == output.id
        # A disappeared device remains selected, never silently replaced.
        monkeypatch.setattr(settings, "endpoints", lambda direction: [internal] if direction else [output])
        prefs.refresh_audio()
        assert prefs.fields["mic"].currentData() == headset.id
        assert "Déconnecté" in prefs.fields["mic"].currentText()
        assert prefs.fields["speaker"].currentData() == output.id
    finally:
        prefs.close()
        c.panel.orb.dispose()
        c.panel.tray.hide()


def test_live_probe_is_isolated_and_forgotten(tmp_path, monkeypatch):
    from unittest.mock import Mock

    import numpy as np

    from ava.audio.input import Listener

    app = QApplication.instance() or QApplication([])
    c = Controller(Settings(wake=False), tmp_path)
    c.panel.orb.setAttribute(Qt.WA_DontShowOnScreen)
    c.listener = Listener(c.cfg, Mock(), Mock(), c.busy)
    c.dialog = prefs = Preferences(c)
    prefs.setAttribute(Qt.WA_DontShowOnScreen)
    prefs.show()
    c.agent.ask = Mock()

    def transcribe(x, cancel, woken):
        assert len(x) == 96000 and not woken
        c.emit("vad", 1.3)
        c.emit("asr", ("Ouvre la calculatrice.", "fr"))
        return "Ouvre la calculatrice."

    monkeypatch.setattr(c.speech, "transcribe", transcribe)
    try:
        prefs.record_test()
        assert c.listener.test.is_set()
        c.listener.test.clear()
        c.receive("listener", (c.listener, "probe", np.zeros(96000, "f")))
        for _ in range(100):
            app.processEvents()
            if not c.busy.is_set():
                break
            time.sleep(0.01)
        prefs.update_status()
        assert "VAD Whisper" in prefs.trace.toPlainText()
        assert "Ouvre la calculatrice." in prefs.trace.toPlainText()
        c.agent.ask.assert_not_called()
        assert prefs.clip is not None
        prefs.close()
        assert prefs.clip is None
    finally:
        prefs.close()
        c.panel.orb.dispose()
        c.panel.tray.hide()
