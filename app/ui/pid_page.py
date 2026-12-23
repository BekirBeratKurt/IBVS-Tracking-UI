"""PID Settings sayfası (UIPLAN §4.3, PC_INTERFACE §3.4).

- Pan (X) / tilt (Y) için kp, ki, kd → `$P,X,kp,ki,kd`; ESP hemen uygular ve flash'a kaydeder → `$OK,P` / `$ERR`.
- Sayfa açılınca `$P,X` ve `$P,Y` ile mevcut değerler okunur → `$PV`.
- `$P,D` kayıtlı kazançları silip firmware varsayılanlarına döner.
- Etkiyi görmek için: küçük canlı görüntü + ex/ey (her kare) ve pan/tilt ($ST, 1 Hz) grafiği.
"""
import math
import time
from collections import deque

import pyqtgraph as pg
from PySide6.QtCore import QLocale, Qt, QTimer
from PySide6.QtWidgets import (QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from . import theme
from .widgets import Panel, StatusIndicator, VideoView

AXES = (("X", "PAN"), ("Y", "TILT"))
GAINS = ("kp", "ki", "kd")
GRAPH_WINDOW_S = 10.0
DEADBAND = 0.03   # ESP'deki ölü bölge (PC_INTERFACE §3.3)
REPLY_TIMEOUT_MS = 2000

ERR_TEXT = {
    "RANGE": "değer aralık dışı (0–1000)",
    "BUSY": "ESP kazancı uygulayamadı (meşgul)",
    "FORMAT": "mesaj biçimi hatalı",
    "CHECKSUM": "checksum tutmadı",
    "UNKNOWN": "bilinmeyen komut",
}


def _fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s or "0"


class PidPage(QWidget):
    def __init__(self, send, log, parent=None):
        """send(body) -> bool : seri porttan gönder.  log(tag, text) : log akışına yaz."""
        super().__init__(parent)
        self._send, self._log = send, log
        self._pending: str | None = None      # cevap beklenen $P isteğinin açıklaması
        self._pending_axis: str | None = None
        self._err_t = deque(maxlen=2000)
        self._ex = deque(maxlen=2000)
        self._ey = deque(maxlen=2000)
        self._st_t = deque(maxlen=200)
        self._pan = deque(maxlen=200)
        self._tilt = deque(maxlen=200)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self._build_gain_panel(), 30)

        right = QVBoxLayout()
        right.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        vp = Panel("CANLI GÖRÜNTÜ", "[07]")
        vp.body.setContentsMargins(4, 4, 4, 4)
        self.video = VideoView()
        vp.body.addWidget(self.video, 1)
        top.addWidget(vp, 1)
        right.addLayout(top, 50)
        right.addWidget(self._build_graph_panel(), 50)
        lay.addLayout(right, 70)

        self._graph_timer = QTimer(self, interval=100, timeout=self._redraw_graph)
        self._graph_timer.start()

    # ================================================================ kazanç paneli
    def _build_gain_panel(self) -> Panel:
        p = Panel("PID KAZANÇLARI", "[06]")
        p.body.setSpacing(10)

        info = QLabel(
            "Birimler ESP'deki kontrol moduna bağlıdır.\n"
            "Varsayılan HIZ TABANLI mod: çıktı açı hızı,\n"
            "kazanç birimi °/s (e = 1 başına).\n"
            "  ör. Kp 40 → hata 0.5 iken 20 °/s\n"
            "Varsayılanlar: Kp pan 40 / tilt 30, Ki = Kd = 0.\n"
            "Hız tavanı 75 °/s, ölü bölge |e| < 0.03.\n"
            "Aralık 0–1000. UYGULA ile ESP hemen uygular\n"
            "ve flash'a kaydeder (ayrı kaydetme yok).\n"
            "Kazanç değişince ESP integrali sıfırlar.")
        info.setObjectName("Key")
        info.setWordWrap(True)
        p.body.addWidget(info)

        self.spins: dict[str, dict[str, QDoubleSpinBox]] = {}
        self.esp_labels: dict[str, QLabel] = {}
        for axis, name in AXES:
            title = QLabel(f"{name}  ·  {axis} EKSENİ")
            title.setObjectName("SectionTitle")
            p.body.addWidget(title)

            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(4)
            self.spins[axis] = {}
            for col, g in enumerate(GAINS):
                lbl = QLabel(g.upper())
                lbl.setObjectName("FieldLabel")
                grid.addWidget(lbl, 0, col)
                s = QDoubleSpinBox()
                s.setRange(0.0, 1000.0)
                s.setDecimals(3)
                s.setSingleStep(1.0 if g == "kp" else 0.1)
                s.setAlignment(Qt.AlignRight)
                s.setLocale(QLocale.c())  # ondalık ayırıcı nokta (protokolle aynı), Türkçe virgül değil
                grid.addWidget(s, 1, col)
                self.spins[axis][g] = s
            p.body.addLayout(grid)

            row = QHBoxLayout()
            esp = QLabel("ESP: —")
            esp.setObjectName("Key")
            self.esp_labels[axis] = esp
            row.addWidget(esp, 1)
            b_read = QPushButton("OKU")
            b_read.setToolTip(f"$P,{axis}: ESP'deki değerleri oku")
            b_read.clicked.connect(lambda _=False, a=axis: self.read_axis(a))
            b_apply = QPushButton("UYGULA")
            b_apply.setToolTip(f"$P,{axis},kp,ki,kd: uygula ve ESP flash'ına kaydet")
            b_apply.clicked.connect(lambda _=False, a=axis: self.apply_axis(a))
            row.addWidget(b_read)
            row.addWidget(b_apply)
            p.body.addLayout(row)

        p.body.addSpacing(6)
        row = QHBoxLayout()
        b_all = QPushButton("TÜMÜNÜ OKU")
        b_all.clicked.connect(self.read_all)
        b_def = QPushButton("VARSAYILANLARA DÖN")
        b_def.setToolTip("$P,D: kayıtlı kazançları sil, firmware varsayılanlarına dön")
        b_def.clicked.connect(self._reset_defaults)
        row.addWidget(b_all)
        row.addWidget(b_def)
        p.body.addLayout(row)

        self.reply = StatusIndicator("CEVAP BEKLENMİYOR", "unknown")
        self.reply.setWordWrap(True)
        p.body.addWidget(self.reply)

        p.body.addStretch(1)
        self.btn_track = QPushButton("▶ TAKİP BAŞLAT")
        self.btn_track.setObjectName("TrackButton")
        self.btn_track.setCheckable(True)
        p.body.addWidget(self.btn_track)
        return p

    # ================================================================ grafik paneli
    def _build_graph_panel(self) -> Panel:
        p = Panel("ZAMAN GRAFİĞİ  ·  SON 10 s", "[08]")
        p.body.setContentsMargins(4, 4, 4, 4)
        pg.setConfigOptions(antialias=True)

        def make_plot(title: str, yrange):
            w = pg.PlotWidget()
            w.setBackground(theme.PANEL_BG_DEEP)
            w.showGrid(x=True, y=True, alpha=0.15)
            w.setXRange(-GRAPH_WINDOW_S, 0, padding=0)
            w.setYRange(*yrange, padding=0.02)
            w.setMouseEnabled(x=False, y=False)
            w.hideButtons()
            w.setMenuEnabled(False)
            w.setTitle(title, color=theme.TEXT_DIM, size="9pt")
            for ax in ("left", "bottom"):
                w.getAxis(ax).setPen(pg.mkPen(theme.BORDER))
                w.getAxis(ax).setTextPen(pg.mkPen(theme.TEXT_DIM))
            w.addLegend(offset=(8, 4), labelTextColor=theme.TEXT_DIM)
            return w

        self.plot_err = make_plot("HATA  ex / ey  (her kare)", (-1, 1))
        self.plot_err.addLine(y=0, pen=pg.mkPen(theme.TEXT_DIM, width=1))
        for y in (DEADBAND, -DEADBAND):
            self.plot_err.addLine(y=y, pen=pg.mkPen(theme.UNKNOWN, width=1, style=Qt.DashLine))
        self.curve_ex = self.plot_err.plot(name="ex (pan)", pen=pg.mkPen(theme.LOG_COLORS["TX"], width=2),
                                           connect="finite")
        self.curve_ey = self.plot_err.plot(name="ey (tilt)", pen=pg.mkPen(theme.LOG_COLORS["RX"], width=2),
                                           connect="finite")

        self.plot_ang = make_plot("AÇI  pan / tilt  ($ST, 1 Hz)", (0, 180))
        self.curve_pan = self.plot_ang.plot(name="pan°", pen=pg.mkPen(theme.LOG_COLORS["TX"], width=2),
                                            symbol="o", symbolSize=4, symbolBrush=theme.LOG_COLORS["TX"])
        self.curve_tilt = self.plot_ang.plot(name="tilt°", pen=pg.mkPen(theme.LOG_COLORS["RX"], width=2),
                                             symbol="o", symbolSize=4, symbolBrush=theme.LOG_COLORS["RX"])

        p.body.addWidget(self.plot_err, 1)
        p.body.addWidget(self.plot_ang, 1)
        return p

    # ================================================================ komutlar
    def on_open(self):
        """Sayfa açılınca mevcut değerleri ESP'den oku."""
        self.read_all()

    def read_all(self):
        self.read_axis("X")
        self.read_axis("Y")

    def read_axis(self, axis: str):
        if not self._send(f"P,{axis}"):
            self._set_reply("err", "Seri port bağlı değil")

    def apply_axis(self, axis: str):
        vals = [self.spins[axis][g].value() for g in GAINS]
        body = f"P,{axis}," + ",".join(_fmt(v) for v in vals)
        if not self._send(body):
            self._set_reply("err", "Seri port bağlı değil")
            return
        name = dict(AXES)[axis]
        self._expect(f"{name}: Kp {_fmt(vals[0])}  Ki {_fmt(vals[1])}  Kd {_fmt(vals[2])}", axis)

    def _reset_defaults(self):
        ans = QMessageBox.question(self, "Varsayılanlara dön",
                                   "ESP'deki kayıtlı PID kazançları silinip firmware varsayılanlarına "
                                   "dönülecek. Devam edilsin mi?")
        if ans != QMessageBox.Yes:
            return
        if not self._send("P,D"):
            self._set_reply("err", "Seri port bağlı değil")
            return
        self._expect("varsayılanlar", "D")

    def _expect(self, desc: str, axis: str):
        self._pending, self._pending_axis = desc, axis
        self._set_reply("warn", f"CEVAP BEKLENİYOR · {desc}")
        QTimer.singleShot(REPLY_TIMEOUT_MS, lambda d=desc: self._check_timeout(d))

    def _check_timeout(self, desc: str):
        if self._pending == desc:
            self._pending = None
            self._set_reply("err", f"CEVAP GELMEDİ · {desc}")

    def _set_reply(self, state: str, text: str):
        self.reply.set_state(state, text)

    # ================================================================ ESP cevapları
    def on_pv(self, fields: list[str]):
        """$PV,X,kp,ki,kd"""
        if len(fields) != 5 or fields[1].upper() not in ("X", "Y"):
            return
        axis = fields[1].upper()
        try:
            vals = [float(v) for v in fields[2:5]]
        except ValueError:
            return
        for g, v in zip(GAINS, vals):
            self.spins[axis][g].setValue(v)
        self.esp_labels[axis].setText("ESP: " + " / ".join(_fmt(v) for v in vals))

    def on_ok(self, fields: list[str]):
        """$OK,P → bekleyen istek başarılı; değeri ESP'den geri oku (doğrulama)."""
        if len(fields) < 2 or fields[1] != "P" or self._pending is None:
            return
        desc, axis = self._pending, self._pending_axis
        self._pending = None
        self._set_reply("ok", f"UYGULANDI · {desc}")
        if axis == "D":
            self.read_all()
        else:
            self.read_axis(axis)

    def on_err(self, fields: list[str]):
        if self._pending is None:
            return
        reason = fields[1] if len(fields) > 1 else "?"
        desc = self._pending
        self._pending = None
        self._set_reply("err", f"REDDEDİLDİ · {ERR_TEXT.get(reason, reason)} · {desc}")

    # ================================================================ grafik verisi
    def add_error(self, t: float, ex, ey):
        self._err_t.append(t)
        self._ex.append(math.nan if ex is None else ex)
        self._ey.append(math.nan if ey is None else ey)

    def add_angles(self, t: float, pan: float, tilt: float):
        self._st_t.append(t)
        self._pan.append(pan)
        self._tilt.append(tilt)

    def _redraw_graph(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        xs = [t - now for t in self._err_t]
        self.curve_ex.setData(xs, list(self._ex))
        self.curve_ey.setData(xs, list(self._ey))
        xs = [t - now for t in self._st_t]
        self.curve_pan.setData(xs, list(self._pan))
        self.curve_tilt.setData(xs, list(self._tilt))
