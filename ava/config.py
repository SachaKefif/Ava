import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DATA = Path(os.environ["LOCALAPPDATA"]) / "Ava"


def user_paths():
    import winreg

    base = Path.home()
    values = [base / "Downloads", base / "Documents", base / "Desktop", base / "Music", base / "Pictures"]
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            for name in (
                "Personal",
                "Desktop",
                "My Pictures",
                "My Music",
                "{374DE290-123F-4565-9164-39C4925E467B}",
            ):
                try:
                    values.append(Path(os.path.expandvars(winreg.QueryValueEx(key, name)[0])))
                except OSError:
                    pass
    except OSError:
        pass
    return list(dict.fromkeys(str(p) for p in values if p.is_dir()))


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    endpoint: str = Field(
        "http://localhost:11434", pattern=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]{1,5})?/?$"
    )
    model: str = Field("qwen2.5:7b", pattern=r"^[a-zA-Z0-9_.:/-]{1,120}$")
    context: int = Field(8192, ge=4096, le=32768)
    temperature: float = Field(0.05, ge=0, le=1)
    tokens: int = Field(384, ge=64, le=2048)
    timeout: int = Field(45, ge=5, le=180)
    keep_alive: str = Field("5m", pattern=r"^(-1|0|\d+[smh])$")
    iterations: int = Field(5, ge=1, le=10)
    tool_timeout: int = Field(12, ge=2, le=60)
    profile: Literal["Équilibré", "Économie", "Performance"] = "Équilibré"
    models: Path = Path(r"D:\Ava\models")
    whisper: str = Field("base", pattern=r"^[a-zA-Z0-9_.-]+$")
    device: Literal["cpu", "cuda"] = "cpu"
    raw_mic: bool = True
    mic: str = "integrated"
    speaker: str = "default"
    bluetooth_consent: str = ""
    mic_name: str = ""
    speaker_name: str = ""
    muted: bool = False
    wake: bool = True
    threshold: float = Field(0.6, ge=0.1, le=1)
    verify_threshold: float = Field(0.54, ge=0.3, le=1)
    cooldown: float = Field(1.0, ge=0.4, le=5)
    noise: int = Field(150, ge=30, le=3000)
    seconds: int = Field(18, ge=4, le=90)
    silence: float = Field(0.9, ge=0.45, le=3)
    speech: bool = True
    french: str = Field("fr_FR-siwis-medium", pattern=r"^(?:SAPI|fr_[A-Z]{2}-[\w.-]+)$")
    rate: float = Field(1.05, ge=0.6, le=1.8)
    volume: float = Field(0.85, ge=0, le=1)
    roots: list[str] = Field(default_factory=user_paths)
    bookmarks: dict[str, str] = {"quow": "https://quow.fr"}
    startup: bool = True
    orb_size: int = Field(168, ge=96, le=300)
    orb_screen: str = "cursor"

    @model_validator(mode="before")
    @classmethod
    def migrate(cls, data):
        if isinstance(data, dict):
            data = dict(data)
            # PortAudio indices can refer to an entirely different device after reboot.
            if isinstance(data.get("mic"), int):
                data["mic"] = "integrated"
            if isinstance(data.get("speaker"), int):
                data["speaker"] = "default"
            if data.get("bluetooth_consent") != data.get("mic"):
                data.pop("bluetooth_consent", None)
            data.pop("language", None)
            data.pop("english", None)
            if str(data.get("whisper", "")).lower().endswith(".en"):
                data["whisper"] = "base"
            if str(data.get("french", "")).startswith("en_"):
                data.pop("french")
        return data

    @classmethod
    def load(cls):
        file = DATA / "config.json"
        return cls.model_validate_json(file.read_bytes()) if file.exists() else cls()

    def save(self):
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = DATA / "config.tmp"
        tmp.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(DATA / "config.json")
