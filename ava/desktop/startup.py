import subprocess
import sys
import winreg
from pathlib import Path


def configure(enabled):
    command = (
        [sys.executable]
        if getattr(sys, "frozen", False)
        else [
            str(Path(sys.executable).with_name("pythonw.exe")),
            str(Path(__file__).resolve().parents[2] / "main.py"),
        ]
    )
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
        if enabled:
            target = subprocess.list2cmdline(command + ["--tray"])
            try:
                existing, kind = winreg.QueryValueEx(k, "Ava")
                if kind == winreg.REG_SZ and existing == target:
                    return
            except FileNotFoundError:
                pass
            winreg.SetValueEx(k, "Ava", 0, winreg.REG_SZ, target)
        else:
            try:
                winreg.DeleteValue(k, "Ava")
            except FileNotFoundError:
                pass
