import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QLabel, QPushButton

STYLE = """
* { color:#eeeef6; font-family:'Segoe UI Variable','Segoe UI'; font-size:14px; }
QMessageBox, QMenu { background:#1b1d28; }
QMenu {padding:6px; border:1px solid #393948;}
QMenu::item {padding:8px 26px 8px 14px; border-radius:6px;}
QListWidget#nav {padding:0;outline:0;background:transparent;border:none;color:#b5bbd2;font-size:14px;}
QListWidget#nav::item {border-radius:11px;padding:6px 13px;margin:1px 0;}
QListWidget#nav::item:selected {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #3c4766,stop:1 #36374e);color:#f5f6ff;}
QListWidget#nav::item:hover:!selected {background:#292c3b;}
QMenu::separator {height:1px; background:#393946; margin:4px 8px;}
QMenu::item:selected, QComboBox QAbstractItemView::item:selected { background:#34364a; }
QFrame#console, QFrame#preferences {
  background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #202434,stop:.48 #191b25,stop:1 #181821);
  border-radius:21px;
}
QFrame#console {background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #252a3b,stop:.55 #191b26,stop:1 #262235);}
QLabel {background:transparent;}
QLabel#brand {font-size:19px;font-weight:600;letter-spacing:2px;color:#dfe3ff;}
QLabel#status {font-size:12px;color:#b1bad4;}
QLabel#sub {color:#b4b8cc;font-size:13px;}
QLabel#head {font-size:20px;font-weight:600;color:#f5f4ff;padding:2px 0 8px;}
QLabel#hint {color:#a7adca;font-size:12px;}
QPushButton, QComboBox, QSpinBox,QDoubleSpinBox {
 border-radius:9px; padding:8px 13px; background:#303344; border:0;
}
QPushButton:hover {background:#3e4258;}
QPushButton#primary {background:#bdcaff;color:#181d34;font-weight:600;}
QPushButton#primary:hover {background:#dce4ff;}
QPushButton#muted {background:#512d41;color:#ffd9e0;}
QPushButton#quiet {background:transparent;color:#bec3dc;font-size:13px;padding:7px 10px;}
QPushButton#quiet:hover {background:#343748;color:white;}
QPushButton#close {background:transparent;color:#c3cae2;font-size:21px;padding:0 6px;}
QPushButton#close:hover {background:#453344;}
QPushButton:disabled,QPushButton#quiet:disabled {color:#72788c;}
QLineEdit,QPlainTextEdit,QListWidget,QTextBrowser,QComboBox QAbstractItemView {
 background:#11131d; border:1px solid #343646; border-radius:9px; padding:9px;selection-background-color:#4c4a84;
}
QComboBox QLineEdit,QSpinBox QLineEdit,QDoubleSpinBox QLineEdit {border:0;background:transparent;padding:0;}
QLineEdit#compose {font-size:17px;padding:10px 6px;background:transparent;border:0;}
QPlainTextEdit#reply {font-size:16px;background:transparent;border:0;padding:4px 0;color:#e3e6fb;}
QLineEdit:focus,QPlainTextEdit:focus {border:1px solid #919fde;}
QTabWidget::pane,QScrollArea {border:0; background:transparent;}
QTabBar::tab {padding:8px 11px;color:#b4bad3;background:transparent;border-radius:8px;margin-right:2px;}
QTabBar::tab:selected {color:#f1f3ff;background:#3a405c;}
QTabBar::tab:hover:!selected {background:#292c3c;}
QScrollArea > QWidget > QWidget {background:transparent;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar::handle:vertical {background:#44485e;min-height:32px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;}
QToolTip {color:#f6f7ff;background:#282c3a;border:0;padding:4px;}
"""

STATES = {
    "idle": "En veille",
    "listening": "J’écoute…",
    "transcribing": "Transcription…",
    "observing": "Observation…",
    "thinking": "Réflexion…",
    "executing": "Action en cours…",
    "speaking": "Réponse…",
    "error": "À vérifier",
}


def button(text, slot, name=""):
    w = QPushButton(text)
    w.setObjectName(name)
    w.clicked.connect(slot)
    w.setCursor(Qt.PointingHandCursor)
    w.setAutoDefault(False)
    return w


def label(text, name=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w


def draw_pearl(p, side, t, energy, warmth):
    """Vector fallback for a lost GL device, also drawn at icon resolution."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(side * 0.5, side * 0.5)
    p.scale(side / 256, side / 256)
    shape = QPainterPath()
    for j in range(129):
        a = j * math.tau / 128
        r = (
            100
            + 5 * math.sin(3 * a + t)
            + 4 * math.cos(4 * a - 1.6 * t)
            + energy * 4 * math.sin(5 * a + 2.3 * t)
        )
        point = QPointF(r * math.cos(a), r * math.sin(a))
        if j:
            shape.lineTo(point)
        else:
            shape.moveTo(point)
    shape.closeSubpath()
    center = QPointF(-18 + 12 * math.sin(t), -21)
    grad = QRadialGradient(QPointF(0, 0), 111, center)
    for pos, col in (
        (0, "#bbccff"),
        (0.21, "#9184de"),
        (0.58, "#405fba"),
        (0.82, "#413a86"),
        (0.91, "#86befb"),
        (1, "#e8ccff"),
    ):
        grad.setColorAt(pos, QColor(col))
    p.fillPath(shape, grad)
    p.setClipPath(shape)
    p.rotate(16 * math.cos(0.7 * t) - 18)
    for i in range(21):
        u = i / 20
        y = -64 + 106 * u
        wave = QPainterPath(QPointF(-119, y + 21 * math.cos(t)))
        wave.cubicTo(-27, 128 * math.cos(u + 1.23 * t), 28, -108 * math.sin(u + t), 118, -y * 0.64)
        shine = QLinearGradient(-90, 0, 90, 0)
        shine.setColorAt(0, QColor(110, 235, 255, 162 - i * 6))
        shine.setColorAt(0.5, QColor(255, 235, 255, int(93 * math.cos(4 * u) ** 4)))
        shine.setColorAt(1, QColor(255, 155, 241, 26 + i * 7))
        p.setPen(QPen(shine, 4.6))
        p.drawPath(wave)
    if warmth:
        p.fillPath(shape, QColor(255, 96, 128, int(119 * warmth)))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(246, 250, 255, 210), 5, Qt.SolidLine, Qt.RoundCap))
    glint = QPainterPath(QPointF(-66, -46))
    glint.cubicTo(-46, -72, -23, -72, -7, -75)
    p.drawPath(glint)
    p.restore()
    p.save()
    p.translate(side * 0.5, side * 0.5)
    p.scale(side / 256, side / 256)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(228, 245, 255, 230), 2))
    p.drawPath(shape)
    p.restore()


def icon():
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_pearl(p, 128, 1.3, 0.3, 0.0)
    p.end()
    return QIcon(pm)
