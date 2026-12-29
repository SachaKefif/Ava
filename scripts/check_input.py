"""Explicit eight-second calibration, no recording, transcription or actions."""

import threading
import time

import psutil

from ava.audio.input import Listener
from ava.config import Settings

if __name__ == "__main__":
    ready = threading.Event()
    done = threading.Event()

    def status(key, value):
        if key == "mic_ready":
            ready.set()
        elif key == "calibration" and value[1]:
            print("Peak", value[0])
            done.set()
        elif key in ("mic_error", "notice"):
            print(value)
            done.set()

    listener = Listener(Settings(), status, lambda *_: None, threading.Event())
    listener.calibration.set()
    listener.start()
    try:
        if not ready.wait(15):
            raise RuntimeError("Microphone unavailable")
        proc = psutil.Process()
        proc.cpu_percent()
        t = time.perf_counter()
        if not done.wait(11):
            raise RuntimeError("Calibration did not finish")
        print("Elapsed seconds", round(time.perf_counter() - t, 2))
        print("CPU, % of one logical core", proc.cpu_percent())
        print("Working set, MiB", round(proc.memory_info().rss / 2**20))
    finally:
        listener.close()
        listener.join(2)
        print("Stopped", not listener.is_alive())
