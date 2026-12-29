import logging
import os
import threading
import time
from collections import deque

import numpy as np

from ..registry import Failure
from .devices import choose_mic, endpoints
from .wake import WAKE, Wake

FRAME = 1280
LOG = logging.getLogger(__name__)


def transcript(text, woken):
    return WAKE.sub("", text).strip()


class Recorder:
    """80 ms frames, a short noise history and a long rolling pre-roll."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.ring = deque(maxlen=32)
        self.noise = cfg.noise / 3
        self.recording = False
        self.frames = []
        self.voiced = self.quiet = 0

    def begin(self, woken):
        self.recording = True
        self.woken = woken
        self.frames = list(self.ring)
        self.ring.clear()
        self.voiced = self.quiet = self.count = 0

    def feed(self, x):
        rms = float(np.sqrt(np.mean(np.square(x)))) * 32768
        threshold = max(self.cfg.noise, min(2400, self.noise * 2.7))
        if not self.recording:
            self.ring.append(x)
            self.noise = 0.98 * self.noise + 0.02 * min(rms, threshold)
            return
        self.frames.append(x)
        self.count += 1
        if rms >= threshold:
            self.voiced += 1
            self.quiet = 0
        else:
            self.quiet += 1
        # Une fin de « OK Ava » encore audible peut ressembler au début de la commande.
        # Laisser le temps de parler après l’apparition de la sphère.
        grace = self.woken and self.voiced <= 4 and self.count < 36
        ended = not grace and self.voiced >= 2 and self.quiet * 0.08 >= self.cfg.silence
        if ended or self.count * 0.08 >= self.cfg.seconds or (self.voiced < 2 and self.count >= 45):
            self.recording = False
            return np.concatenate(self.frames)


class Listener(threading.Thread):
    def __init__(self, cfg, emit, submit, busy):
        super().__init__(daemon=True)
        self.cfg, self.emit, self.submit, self.busy = cfg, emit, submit, busy
        self.stop_event = threading.Event()
        self.trigger = threading.Event()
        self.abort = threading.Event()
        self.active_mic = None
        self.bound_mic_id = None
        self.detector = None
        self.recording = False
        self.calibration = threading.Event()

    def close(self):
        self.stop_event.set()
        self.abort.set()
        if self.is_alive() and self is not threading.current_thread():
            self.join(timeout=3)
        return not self.is_alive()

    def interrupt(self):
        self.abort.set()
        self.trigger.clear()

    def run(self):
        import pythoncom

        pythoncom.CoInitialize()
        try:
            self.listen()
        finally:
            pythoncom.CoUninitialize()

    def listen(self):
        retry_at = 0.0
        while not self.stop_event.is_set():
            if self.cfg.muted or (not self.cfg.wake and not self.trigger.is_set()):
                self.stop_event.wait(0.08)
                continue
            try:
                if self.cfg.wake and self.detector is None:
                    if time.monotonic() >= retry_at:
                        try:
                            self.detector = Wake(self.cfg)
                        except Exception:
                            retry_at = time.monotonic() + 10
                            self.emit(
                                "mic_error",
                                "Détection indisponible. Nouvel essai automatique. Ctrl + Alt + Espace reste disponible.",
                            )
                    if not self.detector and not self.trigger.is_set():
                        self.stop_event.wait(0.1)
                        continue
                if not self.stop_event.is_set():
                    self.capture()
            except Exception as exc:
                if self.stop_event.is_set():
                    return
                LOG.warning("Flux micro interrompu (%s), nouvel essai", type(exc).__name__)
                self.trigger.clear()
                self.recording = False
                self.emit(
                    "mic_error",
                    str(exc)
                    if isinstance(exc, Failure)
                    else "Micro interrompu. En attente du même appareil. Vérifiez Réglages → Audio.",
                )
                self.stop_event.wait(5)

    def capture(self):
        from . import wasapi

        device = choose_mic(self.cfg, endpoints(True), self.bound_mic_id)
        self.bound_mic_id = device.id
        if self.cfg.muted or self.stop_event.is_set():
            return
        try:
            with wasapi.stream(device.id, 16000, wasapi.IAudioCaptureClient, self.stop_event) as (
                _,
                service,
            ):
                self.active_mic = device
                self.process(wasapi.frames(service, self.stop_event, FRAME))
        finally:
            self.active_mic = None
            self.recording = False

    def process(self, frames):
        c = self.cfg
        rec = Recorder(c)
        d = self.detector if c.wake else None
        until = peak = acoustic = 0
        if d:
            d.reset()
        ready = False
        cooldown = 0
        active = 0
        for x in frames:
            if self.stop_event.is_set() or c.muted:
                return
            if not c.wake and not rec.recording and not self.trigger.is_set():
                return
            now = time.monotonic()
            if not ready and d:
                ready = True
                LOG.info(
                    "PID %s · OK Ava · micro %s · Bluetooth %s · 16000 Hz",
                    os.getpid(),
                    "synthétique"
                    if getattr(self.active_mic, "synthetic", False)
                    else "intégré"
                    if self.active_mic.integrated
                    else "sélectionné",
                    "oui" if self.active_mic.bluetooth else "non",
                )
                self.emit("mic_ready", True)
            if self.busy.is_set():
                self.abort.set()
                continue
            if self.abort.is_set():
                self.abort.clear()
                rec = Recorder(c)
                self.recording = False
                active = 0
                if not d:
                    return
                d.reset()
                cooldown = now + c.cooldown
            if self.calibration.is_set() and d and not rec.recording:
                self.calibration.clear()
                until = time.monotonic() + 8
                peak = acoustic = 0
                d.reset()
            if self.trigger.is_set() and not rec.recording and not until:
                self.trigger.clear()
                rec.ring.clear()
                rec.begin(False)
                self.recording = True
                self.emit("state", "listening")
            if not rec.recording and now < cooldown:
                continue
            if until:
                d.feed((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
                peak = max(peak, d.last)
                done = time.monotonic() >= until
                acoustic = max(acoustic, d.score)
                self.emit("calibration", (peak, acoustic, done))
                if done:
                    until = 0
                    rec = Recorder(c)
                    d.reset()
                    cooldown = time.monotonic() + 0.5
                continue
            if rec.recording:
                # Only a normalized level leaves the audio worker.
                self.emit("level", min(1.0, float(np.sqrt(np.mean(x * x))) * 15))
            audio = rec.feed(x)
            if audio is not None:
                self.recording = False
                if not c.muted and not self.stop_event.is_set():
                    self.submit(audio, rec.woken)
                    cooldown = now + c.cooldown
                if not d:
                    return
                rec = Recorder(c)
                if d:
                    d.reset()
                continue
            if rec.recording or not d:
                continue
            # Skip decoding long periods of silence but retain the end of an utterance.
            if float(np.max(np.abs(x))) * 32768 > max(c.noise, rec.noise * 3):
                active = 18
            if not active:
                continue
            active -= 1
            started = time.perf_counter()
            hit = d.feed((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
            if getattr(d, "candidate", False):
                self.emit("activation", (d.last, d.score, hit))
            if hit:
                self.emit("metric", ("wake_frame", (time.perf_counter() - started) * 1000))
                rec.begin(True)
                rec.frames = [np.concatenate(rec.frames)[-d.tail :]]
                self.recording = True
                self.emit("state", "listening")
                d.reset()
            elif not active:
                d.reset()
