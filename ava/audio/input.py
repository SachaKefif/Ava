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
    return (WAKE.sub("", text) if woken else text).strip()


class Recorder:
    """80 ms frames, a short noise history and a long rolling pre-roll."""

    def __init__(self, cfg, raw=False):
        self.cfg = cfg
        self.ring = deque(maxlen=32)
        self.raw = raw
        self.noise = 125 if raw else cfg.noise / 3
        self.background = deque(maxlen=32)
        self.rms = self.peak = 0.0
        self.threshold = cfg.noise
        self.count = 0
        self.recording = False
        self.frames = []
        self.voiced = self.quiet = 0

    def begin(self, woken, *, test=False):
        self.recording = True
        self.woken = woken
        self.test = test
        # A manual request needs only the most recent 240 ms, never the wake buffer.
        self.frames = list(self.ring) if woken else list(self.ring)[-3:]
        if test:
            self.frames.clear()
        self.recent = deque(maxlen=24)
        self.ring.clear()
        self.voiced = self.quiet = self.count = 0

    def feed(self, x):
        self.peak = float(np.max(np.abs(x))) * 32768
        self.rms = rms = float(np.sqrt(np.mean(np.square(x)))) * 32768
        self.threshold = threshold = max(self.cfg.noise, min(2400, self.noise * (1.9 if self.raw else 2.7)))
        if not self.recording:
            self.ring.append(x)
            if self.raw:
                self.background.append(rms)
                if len(self.background) >= 4:
                    self.noise = sorted(self.background)[len(self.background) // 4]
            else:
                self.noise = 0.98 * self.noise + 0.02 * min(rms, threshold)
            return
        self.frames.append(x)
        self.count += 1
        self.recent.append(rms)
        if not self.woken and len(self.recent) >= 12:
            # When PTT starts a cold stream there is no ambient pre-roll. Track
            # its lower quartile so steady fan noise does not hold it open.
            floor = sorted(self.recent)[len(self.recent) // 4]
            if self.raw and not self.background:
                threshold = max(self.cfg.noise, min(2400, floor * 1.9))
            # Quiet but varying audio may be real speech below the configured
            # idle gate. Permit it to extend PTT only, never automatic activation.
            if floor < 8 and threshold > 30:
                threshold = max(2, floor * 2.5)
            self.threshold = threshold
        if rms >= threshold:
            self.voiced += 1
            self.quiet = 0
        else:
            self.quiet += 1
        # Une fin de « OK Ava » encore audible peut ressembler au début de la commande.
        # Laisser le temps de parler après l’apparition de la sphère.
        grace = self.woken and self.voiced <= 4 and self.count < 36
        ended = not grace and self.voiced >= 2 and self.quiet * 0.08 >= self.cfg.silence
        if self.test:
            ended = self.count >= 75
        else:
            # Give quiet speakers time to finish even below the energy threshold.
            ended = ended or self.count * 0.08 >= self.cfg.seconds or (self.voiced < 2 and self.count >= 63)
        if ended:
            self.recording = False
            return np.concatenate(self.frames)


class Listener(threading.Thread):
    def __init__(self, cfg, emit, submit, busy):
        super().__init__(daemon=True)
        self.cfg, self.emit, self.submit, self.busy = cfg, emit, submit, busy
        self.stop_event = threading.Event()
        self.trigger = threading.Event()
        self.test = threading.Event()
        self.raw = False
        self.meter = None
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
        self.test.clear()
        self.calibration.clear()

    def manual(self):
        return self.trigger.is_set() or self.test.is_set()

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
            if self.cfg.muted or (not self.cfg.wake and not self.manual()):
                self.stop_event.wait(0.08)
                continue
            try:
                if self.cfg.wake and self.detector is None and not self.manual():
                    if time.monotonic() >= retry_at:
                        try:
                            self.detector = Wake(self.cfg)
                        except Exception:
                            retry_at = time.monotonic() + 10
                            self.emit(
                                "mic_error",
                                "Détection indisponible. Nouvel essai automatique. Ctrl + Alt + Espace reste disponible.",
                            )
                    if not self.detector and not self.manual():
                        self.stop_event.wait(0.1)
                        continue
                if not self.stop_event.is_set():
                    self.capture()
            except Exception as exc:
                if self.stop_event.is_set():
                    return
                LOG.warning("Flux micro interrompu (%s), nouvel essai", type(exc).__name__)
                self.trigger.clear()
                self.test.clear()
                self.recording = False
                self.emit(
                    "mic_error",
                    str(exc)
                    if isinstance(exc, Failure)
                    else f"Capture interrompue ({type(exc).__name__}). En attente du même micro.",
                )
                self.stop_event.wait(5)

    def capture(self):
        from . import wasapi

        device = choose_mic(self.cfg, endpoints(True), self.bound_mic_id)
        self.bound_mic_id = device.id
        if self.cfg.muted or self.stop_event.is_set():
            return
        try:
            with wasapi.microphone(device, self.stop_event, self.cfg.raw_mic) as (service, raw):
                self.active_mic = device
                self.raw = raw
                if self.cfg.raw_mic and device.integrated and not raw:
                    self.emit("capture_info", "Mode brut indisponible, mode standard sur le même micro.")
                self.process(wasapi.frames(service, self.stop_event, FRAME, raw=raw))
        finally:
            self.meter = None
            self.active_mic = None
            self.recording = False

    def process(self, frames):
        c = self.cfg
        rec = Recorder(c, self.raw)
        d = self.detector if c.wake else None
        until = peak = acoustic = 0
        if d and not self.manual():
            d.reset()
        ready = False
        cooldown = 0
        active = 0
        for x in frames:
            if self.stop_event.is_set() or c.muted:
                return
            if not c.wake and not rec.recording and not self.manual():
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
                rec = Recorder(c, self.raw)
                self.recording = False
                active = 0
                if not d and not self.manual():
                    return
                until = 0
                if d and not self.manual():
                    d.reset()
                cooldown = now + c.cooldown
            if self.manual() and not rec.recording:
                test = self.test.is_set()
                self.test.clear()
                self.trigger.clear()
                if until or self.calibration.is_set():
                    self.calibration.clear()
                    self.emit("calibration", (peak, acoustic, True))
                    until = 0
                rec.begin(False, test=test)
                self.recording = True
                self.emit("state", "listening")
            if self.calibration.is_set() and d and not rec.recording:
                self.calibration.clear()
                until = time.monotonic() + 8
                peak = acoustic = 0
                d.reset()
            if not rec.recording and now < cooldown:
                continue
            if until:
                rec.feed(x)
                self.meter = (rec.peak, rec.rms, rec.threshold, 0)
                d.feed((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
                peak = max(peak, d.last)
                done = time.monotonic() >= until
                acoustic = max(acoustic, d.score)
                self.emit("calibration", (peak, acoustic, done))
                if done:
                    until = 0
                    rec = Recorder(c, self.raw)
                    d.reset()
                    cooldown = time.monotonic() + 0.5
                continue
            audio = rec.feed(x)
            self.meter = (rec.peak, rec.rms, rec.threshold, rec.count * 0.08)
            if rec.recording:
                self.emit("level", min(1.0, rec.rms / 1800))
            if audio is not None:
                self.recording = False
                if not c.muted and not self.stop_event.is_set():
                    if rec.test:
                        self.emit("probe", audio)
                    else:
                        self.submit(audio, rec.woken)
                    cooldown = now + c.cooldown
                if not d:
                    return
                rec = Recorder(c, self.raw)
                d.reset()
                continue
            if rec.recording or not d:
                continue
            # Skip decoding long periods of silence but retain the end of an utterance.
            audible = (
                rec.rms >= max(c.noise, rec.noise * 1.5)
                if self.raw
                else rec.peak > max(c.noise, rec.noise * 3)
            )
            if audible:
                if self.raw and not active:
                    # Restore attack consonants after skipping quiet frames.
                    for previous in list(rec.ring)[-4:-1]:
                        d.feed((np.clip(previous, -1, 1) * 32767).astype("<i2").tobytes())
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
