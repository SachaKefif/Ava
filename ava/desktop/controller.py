import ctypes
import logging
import re
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtWidgets import QApplication

from ..audio.input import Listener, transcript
from ..audio.speech import Speech
from ..config import DATA
from ..permissions import confirmation_text, normal, sensitive
from ..registry import Cancelled, Failure
from ..runtime import build
from ..storage import Store
from .panel import Bridge, Panel
from .settings import Preferences, confirm
from .startup import configure
from .trace import Trace


class Controller(QObject):
    def __init__(self, cfg, root=DATA, *, dictation_only=False):
        super().__init__()
        self.cfg = cfg
        self.dictation_only = dictation_only
        self.store = Store(root)
        self.bridge = Bridge()
        self.bridge.event.connect(self.receive)
        self.emit = self.bridge.event.emit
        self.busy = threading.Event()
        self.cancelled = threading.Event()
        self.metrics = {}
        self.log = deque(maxlen=80)
        self.trace = Trace()
        self.ready = False
        self.listener = None
        self.private = False
        self.started_at = None
        self.closing = False
        self.dialog = None
        self.error = False
        self.agent = build(cfg, self.store, self.confirm, self.emit)
        self.speech = Speech(cfg, self.emit)
        self.panel = Panel(self)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.reminders)

    def start(self, tray=True):
        if not tray:
            self.panel.reveal()
        self.listen()
        self.tick.start(1500)
        import ctypes

        self.hwnd = int(self.panel.winId())
        if not ctypes.windll.user32.RegisterHotKey(self.hwnd, 1, 0x4003, 0x20):
            self.emit("notice", "Ctrl + Alt + Espace déjà utilisé. Le bouton Parler reste disponible.")

    def listen(self):
        if self.listener and not self.listener.close():
            self.ready = False
            self.panel.refresh()
            self.emit("mic_error", "Arrêt du microphone en cours. Aucun autre flux ne sera ouvert.")
            return
        self.ready = False

        def report(k, v):
            self.emit("listener", (listener, k, v))

        def submit(samples, woken):
            if listener is self.listener and not listener.stop_event.is_set():
                self.audio(samples, woken)

        listener = Listener(self.cfg, report, submit, self.busy)
        self.listener = listener
        if not self.cfg.muted:
            self.listener.start()
        self.panel.refresh()

    def mute(self):
        self.cfg.muted = not self.cfg.muted
        if self.cfg.muted:
            self.cancel()
        self.listen()
        self.cfg.save()

    def cancel(self):
        self.cancelled.set()
        if self.listener:
            self.listener.interrupt()
        if self.dialog:
            self.dialog.testing = False
            if self.cfg.muted:
                self.dialog.clip = None
        if not self.busy.is_set():
            self.panel.change("idle")
        self.panel.show_text("Interrompu. Une action déjà transmise peut se terminer.")

    def ptt(self):
        if self.cfg.muted:
            self.panel.reveal()
            self.panel.show_text("Réactivez le micro pour parler.")
        elif self.listener and not self.busy.is_set() and not self.listener.recording:
            self.listener.trigger.set()

    def settings(self):
        if self.dialog and self.dialog.isVisible():
            self.dialog.raise_()
            return
        self.dialog = Preferences(self)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def configure(self, cfg):
        if self.busy.is_set():
            raise Failure("Attendez la fin de la demande.")
        if cfg.startup != self.cfg.startup:
            configure(cfg.startup)
        cfg.save()
        self.cfg = cfg
        self.agent = build(cfg, self.store, self.confirm, self.emit)
        self.speech = Speech(cfg, self.emit)
        self.listen()

    def quit(self):
        self.closing = True
        self.tick.stop()
        self.cancelled.set()
        if self.listener:
            self.listener.close()
        if hasattr(self, "hwnd"):
            ctypes.windll.user32.UnregisterHotKey(self.hwnd, 1)
        self.panel.orb.dispose()
        self.panel.tray.hide()
        QApplication.quit()

    def release(self):
        if self.busy.is_set():
            self.panel.show_text("Attendez la fin de la demande.")
            return

        def free():
            self.speech.release()
            try:
                self.agent.provider.release()
                self.emit("notice", "Modèles de dictée, voix et modèle Ollama libérés.")
            except Exception:
                self.emit("notice", "Dictée et voix libérées. Déchargement Ollama non confirmé.")

        threading.Thread(target=free, daemon=True).start()

    def confirm(self, name, args):
        event = threading.Event()
        result = []
        self.emit("confirm", (name, args, event, result))
        end = time.monotonic() + 60
        while not event.wait(0.1):
            if self.cancelled.is_set() or time.monotonic() > end:
                return False
        return bool(result and result[0] and not self.cancelled.is_set())

    def reminders(self):
        if self.listener and not self.cfg.muted and not self.closing and not self.listener.is_alive():
            self.listen()
        if self.busy.is_set() or self.listener and self.listener.recording:
            return
        for (text,) in self.store.due():
            self.panel.tray.showMessage("Rappel · Ava", text)
            self.panel.show_text("Rappel · " + text)
            QApplication.beep()
            if self.cfg.speech and not self.busy.is_set():
                self.start_job("", announcement="Rappel. " + text)

    @Slot(str, object)
    def receive(self, k, v):
        if self.closing:
            return
        if k == "listener":
            source, k, v = v
            if source is not self.listener or self.cfg.muted:
                return
        p = self.panel
        self.trace.event(k, v)
        if k == "probe":
            if self.dialog and self.dialog.isVisible() and self.dialog.testing:
                self.dialog.testing = False
                self.dialog.clip = v
                self.start_job("", samples=v, test=True)
            elif not self.busy.is_set():
                p.change("idle")
        elif k == "state":
            if v == "listening":
                self.started_at = time.perf_counter()
                p.show_text("")
            p.change(v)
        elif k == "level":
            p.orb.level(v)
        elif k == "confirm":
            name, args, event, result = v
            if not self.cancelled.is_set():
                result.append(confirm(p, "Confirmation", confirmation_text(name, args)))
            event.set()
        elif k == "tool":
            self.private |= v.private
            self.metrics["tool"] = v.ms
            self.log.append(f"{v.name}  ·  {v.code}  ·  {v.ms:.1f} ms")
            if not v.ok:
                self.error = True
        elif k == "calibration" and self.dialog:
            peak, acoustic, done = v
            self.dialog.score.setText(
                ("Terminé" if done else "Dites « OK Ava »")
                + f" · détection {peak:.2f} · acoustique {acoustic:.2f}"
            )
            self.dialog.calibrate.setEnabled(done)
        elif k == "metric":
            self.metrics[v[0]] = v[1]
        elif k == "answer":
            p.show_text(v)
            if not self.private:
                self.log.append("Ava   " + v[:600])
        elif k == "request":
            if not sensitive(v) and not re.search(
                r"@|courriel|e-?mail|agenda|rendez-vous|clipboard|presse[ -]?papier|copie|copy", normal(v)
            ):
                self.log.append("Vous   " + v[:600])
        elif k == "mic_ready":
            self.ready = True
            p.refresh()
        elif k in ("notice", "error", "mic_error"):
            if k == "mic_error":
                if self.dialog:
                    self.dialog.testing = False
                self.ready = False
            if k != "notice":
                if k != "mic_error" or p.orb.timer.isActive():
                    p.change("error")
                else:
                    p.tray.setToolTip("Ava · Microphone indisponible")
                    p.state.setText("Microphone indisponible")
                self.error = True
            p.show_text(v)
            if not p.isVisible() and k == "notice" and not self.busy.is_set():
                p.tray.showMessage("Ava", v)
        elif k == "finish":
            p.change("error" if self.error else "idle")
            if self.private:
                QTimer.singleShot(
                    20000, lambda: p.show_text("") if self.private and not self.busy.is_set() else None
                )
            self.busy.clear()

    def audio(self, samples, woken):
        if not self.cfg.muted:
            self.start_job("", samples, woken, test=self.dictation_only)

    def test_voice(self, output=None):
        self.start_job("", announcement="Bonjour, je suis Ava.", output=output)

    def submit(self, text):
        if self.listener and self.listener.recording:
            self.listener.interrupt()
        return self.start_job(text)

    def start_job(
        self,
        text,
        samples=None,
        woken=False,
        announcement="",
        output=None,
        *,
        test=False,
        replay=None,
        steps=None,
    ):
        if self.busy.is_set() or self.closing:
            return False
        self.busy.set()
        self.private = self.error = False
        self.cancelled = threading.Event()
        ev = self.cancelled

        def run():
            started = time.perf_counter()
            origin = self.started_at if samples is not None and self.started_at else started
            try:
                nonlocal text
                self.emit(
                    "begin",
                    "Test micro"
                    if test
                    else "Réécoute"
                    if replay is not None
                    else "Synthèse"
                    if announcement
                    else ("OK Ava" if woken else "Micro" if samples is not None else "Clavier"),
                )
                if replay is not None:
                    import pythoncom

                    from ..audio.devices import speaker_id
                    from ..audio.wasapi import play

                    self.emit("state", "speaking")
                    pythoncom.CoInitialize()
                    try:
                        play(speaker_id(self.cfg), replay, 16000, ev, self.emit)
                    except Exception as exc:
                        raise Failure(
                            "Réécoute impossible. Vérifiez la sortie dans Réglages → Audio."
                        ) from exc
                    finally:
                        pythoncom.CoUninitialize()
                    return
                if samples is not None:
                    self.emit("state", "transcribing")
                    try:
                        raw = self.speech.transcribe(samples, ev, woken)
                    except (Failure, Cancelled):
                        raise
                    except Exception as exc:
                        raise Failure(f"Transcription Whisper interrompue ({type(exc).__name__}).") from exc
                    if test:
                        return
                    text = transcript(raw, woken)
                    if not text:
                        self.emit("route", "Aucune transcription")
                        self.emit(
                            "notice",
                            "Commande inaudible. Réessayez ou utilisez Parler."
                            if woken
                            else "Aucune parole reconnue.",
                        )
                        return
                if ev.is_set():
                    return
                if not announcement:
                    self.emit("request", text)
                answer = announcement or self.agent.ask(text, ev, steps=steps, spoken=samples is not None)
                if ev.is_set():
                    return
                self.emit("metric", ("total", (time.perf_counter() - started) * 1000))
                self.emit("answer", answer)
                # Clipboard and file paths are displayed only.
                say = "Résultat affiché." if self.agent.last_private else answer
                if re.search(
                    r"clipboard|presse[ -]?papier|copie|copy|[A-Za-z]:\\", text + " " + answer, re.I
                ):
                    say = "Résultat affiché."
                if (self.cfg.speech or announcement) and not ev.is_set():
                    self.emit("state", "speaking")
                    voice = self.speech
                    if output and output != self.cfg.speaker:
                        voice = Speech(self.cfg.model_copy(update={"speaker": output}), self.emit)
                    voice.speak(say, ev)
            except Cancelled:
                pass
            except Failure as e:
                self.emit("error", str(e))
            except Exception as e:
                logging.error("worker %s", type(e).__name__)
                self.emit("error", "Erreur locale : " + type(e).__name__ + ". Vérifiez les réglages.")
            finally:
                self.emit("metric", ("complete", (time.perf_counter() - origin) * 1000))
                self.emit("finish", None)

        threading.Thread(target=run, daemon=True).start()
        return True
