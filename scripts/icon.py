from pathlib import Path

from PySide6.QtWidgets import QApplication

from ava.desktop.visual import icon

app = QApplication([])
Path(".cache").mkdir(exist_ok=True)
assert icon().pixmap(128, 128).save(".cache/Ava.ico", "ICO")
