"""Arayüzün yeniden kullanılan parçaları: panel çerçevesi, durum göstergesi, anahtar-değer satırı, video görünümü."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from . import theme


class Panel(QFrame):
    """İnce çerçeveli, bordo başlıklı panel. İçerik `body` layout'una eklenir."""

    def __init__(self, title: str, code: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        t = QLabel(f"▌ {title}")
        t.setObjectName("PanelTitle")
        head.addWidget(t, 1)
        if code:
            c = QLabel(code)
            c.setObjectName("PanelTitle")
            c.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            head.addWidget(c)
        outer.addLayout(head)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(10, 6, 10, 10)
        self.body.setSpacing(4)
        outer.addLayout(self.body, 1)


class StatusIndicator(QLabel):
    """Durum göstergesi: renk + simge + metin (sadece renge dayanmaz)."""

    def __init__(self, text: str = "BİLİNMİYOR", state: str = "unknown", parent=None):
        super().__init__(parent)
        self.set_state(state, text)

    def set_state(self, state: str, text: str):
        color, symbol = theme.STATUS_STYLE[state]
        self.setText(f"<span style='color:{color}'>{symbol}</span>&nbsp;{text}")


class KeyValueGrid(QWidget):
    """Sol panelde 'ANAHTAR ........ değer' satırları."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(5)
        self.values: dict[str, QLabel] = {}

    def add_row(self, key: str, label: str, value: str = "—"):
        r = self.grid.rowCount()
        k = QLabel(label)
        k.setObjectName("Key")
        v = QLabel(value)
        v.setObjectName("Value")
        v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.grid.addWidget(k, r, 0)
        self.grid.addWidget(v, r, 1)
        self.values[key] = v

    def set(self, key: str, value: str):
        self.values[key].setText(value)


class CommandLine(QLineEdit):
    """Komut satırı: yukarı/aşağı ok ile önceki komutlar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._history: list[str] = []
        self._pos = 0

    def push_history(self, text: str):
        if not self._history or self._history[-1] != text:
            self._history.append(text)
        self._pos = len(self._history)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Up and self._history:
            self._pos = max(0, self._pos - 1)
            self.setText(self._history[self._pos])
        elif e.key() == Qt.Key_Down and self._history:
            self._pos = min(len(self._history), self._pos + 1)
            self.setText(self._history[self._pos] if self._pos < len(self._history) else "")
        else:
            super().keyPressEvent(e)


class VideoView(QWidget):
    """Canlı görüntü alanı. Kareyi oranı koruyarak çizer, üstüne HUD bindirir.

    Şimdilik sadece iskelet: kare yokken 'SİNYAL YOK' gösterir.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self._image: QImage | None = None
        self.status_text = "SİNYAL YOK"
        self.ex: float | None = None
        self.ey: float | None = None
        self.detections = []          # Detection listesi (kare piksel koordinatları)
        self.target = None            # kilitli hedef (Detection) ya da None
        self.info_right = ""          # sağ üst: takip durumu
        self.info_right_state = "unknown"

    def set_image(self, image: QImage | None):
        self._image = image
        self.update()

    def set_overlay(self, detections=(), target=None, ex=None, ey=None):
        self.detections, self.target, self.ex, self.ey = list(detections), target, ex, ey
        self.update()

    def _video_rect(self) -> QRectF:
        """Görüntünün çizileceği alan (4:3 varsayılan, kare gelince kendi oranı)."""
        w, h = self.width(), self.height()
        ar = (self._image.width() / self._image.height()) if self._image else 4 / 3
        if w / h > ar:
            vw, vh = h * ar, h
        else:
            vw, vh = w, w / ar
        return QRectF((w - vw) / 2, (h - vh) / 2, vw, vh)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.PANEL_BG_DEEP))
        r = self._video_rect()

        if self._image is not None:
            p.drawImage(r, self._image)
            self._draw_detections(p, r)
        else:
            self._draw_grid(p, r)

        self._draw_corners(p, r)
        self._draw_crosshair(p, r)
        self._draw_readout(p, r)
        p.end()

    def _to_view(self, r: QRectF, x: float, y: float) -> QPointF:
        s = r.width() / self._image.width()
        return QPointF(r.left() + x * s, r.top() + y * s)

    def _draw_detections(self, p: QPainter, r: QRectF):
        f = QFont(self.font())
        f.setPointSizeF(9 * theme.SCALE)
        p.setFont(f)
        # tüm tespitler: ince gri
        p.setPen(QPen(QColor(theme.INFO), 1, Qt.DashLine))
        for d in self.detections:
            if d is self.target:
                continue
            a, b = self._to_view(r, d.x1, d.y1), self._to_view(r, d.x2, d.y2)
            p.drawRect(QRectF(a, b))
            p.drawText(a + QPointF(2, -4), f"{d.conf:.2f}")
            self._draw_points(p, r, d, QColor(theme.INFO))

        t = self.target
        if t is None:
            return
        a, b = self._to_view(r, t.x1, t.y1), self._to_view(r, t.x2, t.y2)
        box = QRectF(a, b)
        color = QColor(theme.TARGET)
        # hata vektörü: merkez → hedef
        c, tc = r.center(), self._to_view(r, t.cx, t.cy)
        p.setPen(QPen(color, 1, Qt.DashLine))
        p.drawLine(c, tc)
        # hedef çerçevesi (köşe parantezleri) + merkez noktası
        p.setPen(QPen(color, 2))
        L = max(8.0, min(box.width(), box.height()) * 0.25)
        for cx, cy, dx, dy in ((box.left(), box.top(), 1, 1), (box.right(), box.top(), -1, 1),
                               (box.left(), box.bottom(), 1, -1), (box.right(), box.bottom(), -1, -1)):
            p.drawLine(QPointF(cx, cy), QPointF(cx + dx * L, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy * L))
        p.drawEllipse(tc, 4, 4)
        p.drawText(box.topLeft() + QPointF(0, -6), f"HEDEF {t.conf:.2f}")
        self._draw_points(p, r, t, color)

    def _draw_points(self, p: QPainter, r: QRectF, d, color: QColor):
        """Eklem noktaları (el gibi) varsa küçük noktalar olarak çiz."""
        if not d.points:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        for x, y in d.points:
            p.drawEllipse(self._to_view(r, x, y), 2.2, 2.2)
        p.setBrush(Qt.NoBrush)

    def _draw_grid(self, p: QPainter, r: QRectF):
        p.setPen(QPen(QColor(theme.BORDER), 1))
        for i in range(1, 8):
            x = r.left() + r.width() * i / 8
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        for i in range(1, 6):
            y = r.top() + r.height() * i / 6
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

    def _draw_corners(self, p: QPainter, r: QRectF):
        p.setPen(QPen(QColor(theme.ACCENT_HI), 2))
        L = 28
        for cx, cy, dx, dy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                               (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
            p.drawLine(QPointF(cx, cy), QPointF(cx + dx * L, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy * L))

    def _draw_crosshair(self, p: QPainter, r: QRectF):
        c = r.center()
        p.setPen(QPen(QColor(theme.TEXT), 1))
        gap, arm = 8, 26
        p.drawLine(QPointF(c.x() - gap - arm, c.y()), QPointF(c.x() - gap, c.y()))
        p.drawLine(QPointF(c.x() + gap, c.y()), QPointF(c.x() + gap + arm, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - gap - arm), QPointF(c.x(), c.y() - gap))
        p.drawLine(QPointF(c.x(), c.y() + gap), QPointF(c.x(), c.y() + gap + arm))
        p.drawEllipse(c, 2, 2)

    def _draw_readout(self, p: QPainter, r: QRectF):
        f = QFont(self.font())
        f.setPointSizeF(10 * theme.SCALE)
        p.setFont(f)
        ex = "—" if self.ex is None else f"{self.ex:+.3f}"
        ey = "—" if self.ey is None else f"{self.ey:+.3f}"
        self._label(p, QPointF(r.left() + 10, r.top() + 10), f"ex {ex}   ey {ey}", theme.TEXT, left=True)

        if self.info_right:
            color, symbol = theme.STATUS_STYLE[self.info_right_state]
            self._label(p, QPointF(r.right() - 10, r.top() + 10), f"{symbol} {self.info_right}", color, left=False)

        if self.status_text:
            f.setPointSizeF(16 * theme.SCALE)
            f.setBold(True)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 4)
            p.setFont(f)
            p.setPen(QColor(theme.WARN))
            box = QRectF(r.left(), r.bottom() - 70, r.width(), 40)
            p.drawText(box, Qt.AlignCenter, f"▲ {self.status_text}")

    def _label(self, p: QPainter, anchor: QPointF, text: str, color: str, left: bool):
        """Görüntü üstünde okunur kalsın diye yarı saydam koyu zeminli yazı."""
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 14, fm.height() + 8
        x = anchor.x() if left else anchor.x() - w
        bg = QColor(theme.PANEL_BG_DEEP)
        bg.setAlpha(190)
        p.fillRect(QRectF(x, anchor.y(), w, h), bg)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, anchor.y(), w, h), Qt.AlignCenter, text)
