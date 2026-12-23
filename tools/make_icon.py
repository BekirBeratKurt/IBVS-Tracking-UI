"""Uygulama simgesini üretir: assets/icon.ico (+ icon.png). Tema renkleriyle nişangah.

Kullanım:  .venv\\Scripts\\python tools\\make_icon.py
"""
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

BG = QColor("#111317")
ACCENT = QColor("#A0384A")
ACCENT_DARK = QColor("#6E1A28")
TEXT = QColor("#D8D4CC")
TARGET = QColor("#4FE08A")


def render(size: int = 256) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256

    # zemin: köşeleri hafif yuvarlatılmış koyu kare + bordo çerçeve
    p.setPen(QPen(ACCENT_DARK, 6 * s))
    p.setBrush(BG)
    p.drawRoundedRect(QRectF(6 * s, 6 * s, 244 * s, 244 * s), 28 * s, 28 * s)

    c = QPointF(128 * s, 128 * s)
    # dış halka
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ACCENT, 14 * s))
    p.drawEllipse(c, 78 * s, 78 * s)
    # nişangah kolları (merkezde boşluk)
    p.setPen(QPen(TEXT, 10 * s, Qt.SolidLine, Qt.FlatCap))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p.drawLine(QPointF(c.x() + dx * 34 * s, c.y() + dy * 34 * s),
                   QPointF(c.x() + dx * 104 * s, c.y() + dy * 104 * s))
    # hedef noktası
    p.setPen(Qt.NoPen)
    p.setBrush(TARGET)
    p.drawEllipse(c, 13 * s, 13 * s)
    p.end()
    return img


def main():
    app = QGuiApplication([])  # noqa: F841 (QPainter için gerekli)
    ASSETS.mkdir(exist_ok=True)
    png = ASSETS / "icon.png"
    render(256).save(str(png))
    Image.open(png).save(ASSETS / "icon.ico",
                         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Yazıldı: {ASSETS / 'icon.ico'}")


if __name__ == "__main__":
    main()
