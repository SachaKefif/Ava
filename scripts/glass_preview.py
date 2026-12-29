from time import perf_counter

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from ava.desktop.glass import Glass

app = QApplication([])
g = Glass()
print(g.device)
board = QImage(1000, 660, QImage.Format_ARGB32_Premultiplied)
board.fill(QColor("#161828"))
p = QPainter(board)
p.setRenderHint(QPainter.SmoothPixmapTransform)
for j, t in enumerate((0.0, 1.4, 2.8, 4.2, 6.1, 10.6)):
    rect = QRect((j % 3) * 333, (j // 3) * 330, 330, 330)
    if j == 4:
        p.fillRect(rect, QColor("#eff2ff"))
    im = g.render(500, t, 0.22, 0.0, 0.0, 1.15)
    p.drawImage(rect, im)
p.end()
board.save(".cache/glass.png")
t = perf_counter()
for i in range(90):
    im = g.render(256, i * 0.017)
print(
    "Frame ms",
    (perf_counter() - t) * 1000 / 90,
    im.format(),
    im.pixelColor(0, 0).getRgb(),
    im.pixelColor(128, 128).getRgb(),
)
g.close()
