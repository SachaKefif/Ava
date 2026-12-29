import re
import threading
import time

from ..registry import Cancelled, Failure


def clean(text):
    text = re.sub(r"<think>.*?</think>|[{}\[\]\x00-\x1f]", " ", text, flags=re.S)
    return re.sub(r"\s+", " ", text).strip()[:360]


def resample(samples, source, target=16000):
    if source == target:
        return samples
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(int(target), int(source))
    return resample_poly(samples, int(target) // g, int(source) // g).astype("float32")


class Speech:
    def __init__(self, cfg, emit=lambda *_: None):
        self.cfg, self.emit = cfg, emit
        self.voice = self.stt = None
        self.key = None
        self.lock = threading.RLock()

    def release(self):
        with self.lock:
            self.voice = self.stt = self.key = None

    def chunks(self, text):
        from piper_tts import PiperVoice, SynthesisConfig

        c = self.cfg
        name = c.french
        if not re.fullmatch(r"[\w.-]+", name) or name == "SAPI":
            raise Failure("Voix SAPI")
        path = c.models / "voices" / (name + ".onnx")
        with self.lock:
            if self.key != path:
                self.voice = PiperVoice.load(path)
                self.key = path
            syn = SynthesisConfig(length_scale=1 / c.rate, volume=c.volume)
            for data in self.voice.synthesize(clean(text), syn_config=syn):
                yield data.audio_float_array, data.sample_rate
            if c.profile == "Économie":
                self.voice = self.key = None

    def audio_chunks(self, text, cancel):
        try:
            chunks = iter(self.chunks(text))
            first = next(chunks)
        except Exception:
            yield from self.sapi(text, cancel)
            return
        yield first
        yield from chunks

    def speak(self, text, cancel):
        import pythoncom

        from .devices import speaker_id
        from .wasapi import play

        pythoncom.CoInitialize()
        try:
            started = time.perf_counter()
            output = speaker_id(self.cfg)
            for i, (samples, hz) in enumerate(self.audio_chunks(text, cancel)):
                if cancel.is_set():
                    break
                if not i:
                    self.emit("metric", ("tts", (time.perf_counter() - started) * 1000))
                play(output, samples, hz, cancel, self.emit)
        except Failure:
            raise
        except Exception as exc:
            raise Failure("Lecture impossible. Vérifiez la sortie dans Réglages → Audio.") from exc
        finally:
            pythoncom.CoUninitialize()

    def sapi(self, text, cancel):
        import numpy as np
        from win32com.client import dynamic

        voice = dynamic.Dispatch("SAPI.SpVoice")
        choices = voice.GetVoices("Language=40C", "Gender=Female")
        if not choices.Count:
            raise Failure(
                "Voix française indisponible. Vérifiez Piper ou installez une voix française Windows."
            )
        voice.Voice = choices.Item(0)
        voice.Rate = round((self.cfg.rate - 1) * 8)
        voice.Volume = round(self.cfg.volume * 100)
        # Synthèse en mémoire pour que SAPI respecte la même sortie que Piper.
        stream = dynamic.Dispatch("SAPI.SpMemoryStream")
        stream.Format.Type = 22  # SAFT22kHz16BitMono
        voice.AudioOutputStream = stream
        voice.Speak(clean(text), 1 | 16)
        while not voice.WaitUntilDone(50):
            if cancel.is_set():
                voice.Speak("", 3)
                return
        yield np.frombuffer(stream.GetData(), dtype="<i2").astype("float32") / 32768, 22050

    def decode(self, samples, cancel, woken):
        from ..commands import direct
        from .wake import WAKE

        vocabulary = "Ava. L'heure, les applications, la musique, le volume, la calculatrice, Spotify."
        from ..intents import ALIASES, negated
        from ..intents import clean as normalize
        from .input import transcript

        def attempt(hint):
            if cancel.is_set():
                raise Cancelled()
            segments, _ = self.stt.transcribe(
                samples,
                language="fr",
                task="transcribe",
                initial_prompt=hint,
                beam_size=3,
                temperature=0,
                condition_on_previous_text=False,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 450, "speech_pad_ms": 350, "threshold": 0.35},
            )
            raw = " ".join(s.text.strip() for s in segments).strip()
            self.emit("asr", (raw, "fr"))
            if hint and (
                hint.casefold() in raw.casefold()
                or (len(raw.split()) > 2 and raw.casefold() in hint.casefold())
            ):
                raw = ""
            return raw

        def recognized(text):
            calls = direct(transcript(text, woken))
            return bool(calls) and all(
                c.name != "ouvrir_application" or c.arguments["nom"] in ALIASES for c in calls
            )

        hint = (
            vocabulary
            if woken
            else "Ouvre, lance, passe, mets. L’heure, la musique, le volume, la calculatrice, Spotify, Ava."
        )
        text = attempt(hint)
        utterance = normalize(transcript(text, woken))
        if negated(utterance) and not re.fullmatch(
            r"pas a la (?:musique|piste|chanson) suivante", utterance
        ):
            return text
        if not text or recognized(text) or len(samples) >= 16000 * 10:
            return text
        retry = attempt(None)
        if recognized(retry) or (woken and WAKE.match(retry) and not WAKE.match(text)):
            return retry
        if woken and not WAKE.match(text) and not WAKE.match(retry):
            alternate = attempt(
                "Bonjour Ava. Ouvre, lance, démarre. Passe au titre suivant. Musique, calculatrice, Spotify, volume, heure."
            )
            if recognized(alternate):
                return alternate
        return text

    def transcribe(self, samples, cancel, woken=False):
        c = self.cfg
        with self.lock:
            start = time.perf_counter()
            from faster_whisper import WhisperModel

            path = c.models / ("whisper-" + c.whisper)
            if not (path / "model.bin").is_file():
                raise Failure("Modèle de dictée absent : " + str(path))
            use_gpu = False
            if c.device == "cuda" and c.profile != "Économie":
                try:
                    from ..tools.windows import gpu

                    free = int(gpu().split(",")[1].split()[0])
                    use_gpu = free > 3500 and c.whisper in ("base", "small", "tiny")
                except Exception:
                    pass
                if not use_gpu:
                    self.emit("notice", "Mémoire GPU limitée, dictée sur CPU.")
            for device in ["cuda", "cpu"] if use_gpu else ["cpu"]:
                try:
                    if self.stt is None:
                        self.stt = WhisperModel(
                            str(path),
                            device=device,
                            compute_type="int8" if device == "cpu" else "int8_float16",
                            cpu_threads={"Économie": 2, "Équilibré": 4, "Performance": 6}[c.profile],
                            local_files_only=True,
                        )
                    if cancel.is_set():
                        raise Cancelled()
                    text = self.decode(samples, cancel, woken)
                    self.emit("metric", ("stt", (time.perf_counter() - start) * 1000))
                    return text
                except Cancelled:
                    raise
                except Exception:
                    self.stt = None
                    if device == "cpu":
                        raise
                    self.emit("notice", "CUDA indisponible, nouvel essai sur CPU.")
                finally:
                    if device == "cuda" or c.profile == "Économie" or c.device == "cuda":
                        self.stt = None
