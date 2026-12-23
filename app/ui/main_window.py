"""Ana pencere (UIPLAN §4.2).

Veri akışı: stream / seri port / status thread'leri arayüzden bağımsız çalışır.
Arayüz bir QTimer ile (~30 Hz) sadece son durumu çeker ve gösterir; böylece arayüz yavaşlasa bile
arka plan işleri etkilenmez, arka plan işleri de arayüzü dondurmaz.
"""
import html
import time
from datetime import datetime

import serial
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QPlainTextEdit, QPushButton, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core import protocol, settings
from ..core.control_loop import ControlLoop
from ..core.serial_link import SerialLink, available_ports
from ..detect import registry
from ..core.status_poller import StatusPoller
from ..core.stream import StreamReader
from . import theme
from .options_dialog import OptionsDialog
from .pid_page import PidPage
from .widgets import CommandLine, KeyValueGrid, Panel, StatusIndicator, VideoView

UI_TICK_MS = 30          # arayüz yenileme (~33 Hz)
SLOW_TICK_S = 0.5        # gösterge yenileme
ST_STALE_S = 3.0         # bu süredir $ST gelmediyse ESP verisi eski sayılır
MAX_EVENTS_PER_TICK = 300
RESULT_FRESH_S = 0.5     # tespit sonucu bundan eskiyse ham stream karesi gösterilir

MODE_STATE = {"TRACK": "ok", "MANUAL": "info", "HOME": "info", "TIMEOUT": "warn"}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IBVS TrackBot — Komuta Kontrol")
        self.cfg = settings.load()

        # Arka plan bileşenleri
        self.serial = SerialLink()
        self.stream: StreamReader | None = None
        self.poller: StatusPoller | None = None
        self._last_seq = -1
        self._frame_size: tuple[int, int] | None = None
        self._last_st: protocol.Status | None = None
        self._last_st_t = 0.0
        self._last_slow = 0.0
        self._last_res_seq = -1
        self._scaled_widths: list[tuple[QWidget, int]] = []
        self._options_dialog: OptionsDialog | None = None

        # Kontrol döngüsü (tespit + $E/$N), arayüzden bağımsız thread
        self.loop = ControlLoop(self.serial)
        self.loop.request_model("A")
        self.loop.start()

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        lay.addWidget(self._build_header())

        main_page = QWidget()
        middle = QHBoxLayout(main_page)
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(8)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self._build_device_panel(), 1)
        left.addWidget(self._build_command_panel())
        middle.addLayout(left, 18)
        middle.addWidget(self._build_video_panel(), 64)
        middle.addWidget(self._build_error_panel(), 18)
        self.pid_page = PidPage(self._send_pid, self.log)
        self.pid_page.btn_track.toggled.connect(self.btn_track.setChecked)
        self.pages = QStackedWidget()
        self.pages.addWidget(main_page)
        self.pages.addWidget(self.pid_page)
        lay.addWidget(self.pages, 70)

        lay.addWidget(self._build_log_panel(), 26)

        QShortcut(QKeySequence("F11"), self, self._toggle_fullscreen)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)

        self._timer = QTimer(self, interval=UI_TICK_MS, timeout=self._tick)
        self._timer.start()

        self.btn_options.clicked.connect(self._open_options)
        self._apply_options(self._options(), save=False)

        self.log("SYS", "Arayüz başlatıldı")
        self._refresh_ports()

    # ================================================================ başlık
    def _build_header(self) -> QFrame:
        h = QFrame()
        h.setObjectName("Header")
        # İki satırlı başlık: %100 ölçekte her şey üst satırda; daha büyük ölçekte bağlantı
        # kontrolleri (ESP / PORT) alt satıra iner ki başlık tek satıra sığmaya zorlanmasın.
        self._hdr_outer = QVBoxLayout(h)
        self._hdr_outer.setContentsMargins(14, 8, 14, 8)
        row = QHBoxLayout()
        row.setSpacing(10)
        self._hdr_outer.addLayout(row)
        self._hdr_top = row
        self._hdr_bottom = QHBoxLayout()
        self._hdr_bottom.addStretch(1)
        self._hdr_outer.addLayout(self._hdr_bottom)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        t = QLabel("IBVS // TRACKBOT")
        t.setObjectName("AppTitle")
        s = QLabel("KOMUTA KONTROL ARAYÜZÜ")
        s.setObjectName("AppSubtitle")
        titles.addWidget(t)
        titles.addWidget(s)
        row.addLayout(titles)
        row.addSpacing(24)

        self._conn_index = row.count()
        self.conn_box = QWidget()
        crow = QHBoxLayout(self.conn_box)
        crow.setContentsMargins(0, 0, 0, 0)
        crow.setSpacing(10)
        # --- Stream bağlantısı
        crow.addWidget(self._field_label("ESP"))
        self.host_field = QLineEdit(self.cfg["esp_host"])
        self.host_field.setObjectName("HostField")
        self._fix_width(self.host_field, 160)
        self.host_field.setToolTip("ESP adı ya da IP adresi (ör. trackbot.local, 192.168.1.42)")
        self.host_field.returnPressed.connect(lambda: self.btn_stream.click())
        crow.addWidget(self.host_field)
        self.btn_stream = QPushButton("BAĞLAN")
        self.btn_stream.setCheckable(True)
        self._fix_width(self.btn_stream, 90)
        self.btn_stream.toggled.connect(self._on_stream_toggled)
        crow.addWidget(self.btn_stream)
        self.ind_stream = StatusIndicator("KAPALI", "unknown")
        self._fix_width(self.ind_stream, 130)
        crow.addWidget(self.ind_stream)

        crow.addSpacing(14)

        # --- Seri port bağlantısı
        crow.addWidget(self._field_label("PORT"))
        self.port_combo = QComboBox()
        self._fix_width(self.port_combo, 110)
        crow.addWidget(self.port_combo)
        btn_refresh = QPushButton("TARA")
        btn_refresh.setToolTip("Portları yeniden tara")
        btn_refresh.clicked.connect(self._refresh_ports)
        crow.addWidget(btn_refresh)
        self.btn_serial = QPushButton("BAĞLAN")
        self.btn_serial.setCheckable(True)
        self._fix_width(self.btn_serial, 90)
        self.btn_serial.toggled.connect(self._on_serial_toggled)
        crow.addWidget(self.btn_serial)
        self.ind_serial = StatusIndicator("KAPALI", "unknown")
        self._fix_width(self.ind_serial, 130)
        crow.addWidget(self.ind_serial)

        row.addWidget(self.conn_box)
        row.addSpacing(14)
        self.ind_mode = StatusIndicator("MOD —", "unknown")
        row.addWidget(self.ind_mode)
        row.addStretch(1)

        # --- Model seçici (A: MediaPipe yüz [test], C: eğitilmiş uçak modeli)
        row.addWidget(self._field_label("MODEL"))
        self.model_group = QButtonGroup(self)
        self.btn_model_a = QPushButton(registry.LABELS["A"][0])
        self.btn_model_c = QPushButton(registry.LABELS["C"][0])
        self.btn_model_a.setToolTip(registry.LABELS["A"][1])
        for b in (self.btn_model_a, self.btn_model_c):
            b.setCheckable(True)
            self.model_group.addButton(b)
        self.btn_model_a.setChecked(True)
        self.btn_model_a.clicked.connect(lambda: self._select_model("A"))
        self.btn_model_c.clicked.connect(lambda: self._select_model("C"))
        self._update_model_buttons()
        seg = QHBoxLayout()
        seg.setSpacing(0)
        seg.addWidget(self.btn_model_a)
        seg.addWidget(self.btn_model_c)
        row.addLayout(seg)

        row.addSpacing(8)
        self.btn_pid = QPushButton("PID")
        self.btn_pid.setCheckable(True)
        self.btn_pid.setToolTip("PID ayar sayfası (tekrar basınca ana ekran)")
        self.btn_pid.toggled.connect(self._on_pid_toggled)
        self.btn_options = QPushButton("⚙")
        self.btn_options.setToolTip("Seçenekler")
        row.addWidget(self.btn_pid)
        row.addWidget(self.btn_options)

        row.addSpacing(8)
        self.clock = QLabel()
        self.clock.setObjectName("Clock")
        row.addWidget(self.clock)
        return h

    def _fix_width(self, w: QWidget, base: int):
        """Sabit genişlik; arayüz ölçeği değişince yeniden hesaplanır."""
        self._scaled_widths.append((w, base))
        w.setFixedWidth(base)

    # ================================================================ seçenekler
    def _options(self) -> dict:
        return {k: self.cfg[k] for k in ("ui_scale", "high_contrast", "cb_palette", "log_pt")}

    def _open_options(self):
        if self._options_dialog is None:
            self._options_dialog = OptionsDialog(self._options(), self._apply_options, self)
        self._options_dialog.show()
        self._options_dialog.raise_()
        self._options_dialog.activateWindow()

    def _apply_options(self, opts: dict, save: bool = True):
        self.cfg.update(opts)
        QApplication.instance().setStyleSheet(
            theme.apply(opts["ui_scale"], opts["high_contrast"], opts["cb_palette"], opts["log_pt"]))
        for w, base in self._scaled_widths:
            w.setFixedWidth(round(base * opts["ui_scale"]))
        self._layout_header(two_rows=opts["ui_scale"] > 1.0)
        self.update()
        if save:
            settings.save(self.cfg)

    def _layout_header(self, two_rows: bool):
        self._hdr_top.removeWidget(self.conn_box)
        self._hdr_bottom.removeWidget(self.conn_box)
        if two_rows:
            self._hdr_bottom.insertWidget(0, self.conn_box)
        else:
            self._hdr_top.insertWidget(self._conn_index, self.conn_box)
        self._hdr_outer.setSpacing(6 if two_rows else 0)

    @staticmethod
    def _field_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        return lbl

    # ================================================================ sol panel
    def _build_device_panel(self) -> Panel:
        p = Panel("CİHAZ BİLGİLERİ", "[01]")

        def section(title: str) -> KeyValueGrid:
            lbl = QLabel(title)
            lbl.setObjectName("SectionTitle")
            p.body.addWidget(lbl)
            g = KeyValueGrid()
            p.body.addWidget(g)
            return g

        self.kv_esp = section("ESP · $ST")
        self.kv_esp.add_row("mode", "MOD")
        self.kv_esp.add_row("pan", "PAN")
        self.kv_esp.add_row("tilt", "TILT")

        self.kv_status = section("ESP · /status")
        for k, label in (("fps", "STREAM FPS"), ("res", "ÇÖZÜNÜRLÜK"), ("ip", "IP"),
                         ("rssi", "RSSI"), ("heap", "BOŞ BELLEK"), ("psram", "BOŞ PSRAM"),
                         ("uptime", "ÇALIŞMA SÜRESİ")):
            self.kv_status.add_row(k, label)

        self.kv_pc = section("PC")
        for k, label in (("rx_fps", "ALINAN FPS"), ("det_ms", "TESPİT SÜRESİ"),
                         ("tx_hz", "$E HIZI"), ("model", "MODEL"), ("device", "CİHAZ")):
            self.kv_pc.add_row(k, label)

        p.body.addStretch(1)
        return p

    # ================================================================ komut paneli
    def _build_command_panel(self) -> Panel:
        p = Panel("KOMUTLAR", "[05]")
        p.body.setSpacing(8)

        self.btn_track = QPushButton("▶ TAKİP BAŞLAT")
        self.btn_track.setObjectName("TrackButton")
        self.btn_track.setCheckable(True)
        self.btn_track.setToolTip("Başlat: $T + her karede $E/$N gönderimi.  Durdur: gönderim kesilir + $H")
        self.btn_track.toggled.connect(self._on_track_toggled)
        p.body.addWidget(self.btn_track)

        quick = QHBoxLayout()
        quick.setSpacing(6)
        for text, tip, slot in (("TRACK", "$T: ESP takip moduna geçer (PC gönderimini başlatmaz)", lambda: self._quick("T")),
                                ("HOME", "$H: başlangıç konumu 90°/90° (PC takibini durdurur)", lambda: self._quick("H")),
                                ("DURUM", "$S: durum iste ($ST)", lambda: self._quick("S"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            quick.addWidget(b)
        p.body.addLayout(quick)

        manual = QHBoxLayout()
        manual.setSpacing(6)
        manual.addWidget(self._field_label("PAN"))
        self.spin_pan = QSpinBox()
        self.spin_pan.setRange(0, 180)
        self.spin_pan.setValue(90)
        self.spin_pan.setSuffix("°")
        manual.addWidget(self.spin_pan, 1)
        manual.addWidget(self._field_label("TILT"))
        self.spin_tilt = QSpinBox()
        self.spin_tilt.setRange(10, 140)   # mekanik limit (PC_INTERFACE §2.4)
        self.spin_tilt.setValue(90)
        self.spin_tilt.setSuffix("°")
        manual.addWidget(self.spin_tilt, 1)
        btn_go = QPushButton("GİT")
        btn_go.setToolTip("$A,pan,tilt: manuel açı (PC takibini durdurur)")
        btn_go.clicked.connect(lambda: self._quick(f"A,{self.spin_pan.value()},{self.spin_tilt.value()}"))
        manual.addWidget(btn_go)
        p.body.addLayout(manual)
        return p

    # ================================================================ orta panel
    def _build_video_panel(self) -> Panel:
        p = Panel("CANLI GÖRÜNTÜ", "[02]")
        p.body.setContentsMargins(4, 4, 4, 4)
        self.video = VideoView()
        p.body.addWidget(self.video, 1)
        return p

    # ================================================================ sağ panel
    def _build_error_panel(self) -> Panel:
        p = Panel("HATA BİTLERİ", "[03]")

        def kv_row(key: str) -> QLabel:
            row = QHBoxLayout()
            k = QLabel(key)
            k.setObjectName("Key")
            v = QLabel("—")
            v.setObjectName("Value")
            v.setAlignment(Qt.AlignRight)
            row.addWidget(k)
            row.addWidget(v)
            p.body.addLayout(row)
            return v

        self.lbl_mask = kv_row("MASK")
        self.lbl_mask_src = kv_row("KAYNAK")
        p.body.addSpacing(6)

        self.error_indicators: dict[int, StatusIndicator] = {}
        for bit, name in protocol.ERROR_BITS.items():
            row = QHBoxLayout()
            n = QLabel(f"B{bit.bit_length() - 1}  {name}")
            n.setObjectName("Key")
            ind = StatusIndicator("?", "unknown")
            ind.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(n)
            row.addWidget(ind)
            p.body.addLayout(row)
            self.error_indicators[bit] = ind
        p.body.addStretch(1)
        return p

    # ================================================================ alt panel
    def _build_log_panel(self) -> Panel:
        p = Panel("LOG AKIŞI", "[04]")
        p.setMinimumHeight(200)  # PID sayfasında da $OK / $ERR okunabilsin
        p.body.setContentsMargins(0, 0, 0, 0)
        p.body.setSpacing(0)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("Log")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        p.body.addWidget(self.log_view, 1)

        cmd_row = QHBoxLayout()
        cmd_row.setSpacing(0)
        prompt = QLabel(">")
        prompt.setObjectName("Prompt")
        self.cmd = CommandLine()
        self.cmd.setObjectName("Command")
        self.cmd.setPlaceholderText("komut: T · H · S · A 45 120 · P X · P X 40 0 0 · P D   (↑↓ geçmiş)")
        self.cmd.returnPressed.connect(self._on_command)
        self.chk_show_e = QCheckBox("Gönderilen $E / $N göster")
        cmd_row.addWidget(prompt)
        cmd_row.addWidget(self.cmd, 1)
        cmd_row.addSpacing(12)
        cmd_row.addWidget(self.chk_show_e)
        cmd_row.addSpacing(12)
        p.body.addLayout(cmd_row)
        return p

    # ================================================================ bağlantılar
    def _on_stream_toggled(self, on: bool):
        if on:
            host = self.host_field.text().strip()
            if not host:
                self.log("ERR", "ESP adresi boş")
                self.btn_stream.setChecked(False)
                return
            self.cfg["esp_host"] = host
            settings.save(self.cfg)
            self.stream = StreamReader(host)
            self.stream.start()
            self.poller = StatusPoller(host)
            self.poller.start()
            self.loop.set_stream(self.stream)
            self.host_field.setEnabled(False)
            self.btn_stream.setText("KES")
            self.log("SYS", f"Stream bağlanıyor: {host} (port 81), /status (port 80)")
        else:
            self._stop_stream()
            self.btn_stream.setText("BAĞLAN")
            self.host_field.setEnabled(True)
            self.log("SYS", "Stream kesildi")

    def _stop_stream(self):
        self.loop.set_stream(None)
        if self.stream:
            self.stream.stop()
            self.stream = None
        if self.poller:
            self.poller.stop()
            self.poller = None
        self._last_seq = -1
        self._last_res_seq = -1
        self._frame_size = None
        self._clear_video()

    def _refresh_ports(self):
        current = self.port_combo.currentData() or self.cfg.get("serial_port", "")
        self.port_combo.clear()
        ports = available_ports()
        for dev, desc in ports:
            self.port_combo.addItem(dev, dev)
            self.port_combo.setItemData(self.port_combo.count() - 1, desc, Qt.ToolTipRole)
        if not ports:
            self.port_combo.addItem("port yok", None)
        idx = self.port_combo.findData(current)
        if idx >= 0:
            self.port_combo.setCurrentIndex(idx)

    def _on_serial_toggled(self, on: bool):
        if on:
            port = self.port_combo.currentData()
            if not port:
                self.log("ERR", "Seri port seçilmedi (USB-TTL takılı mı? TARA ile yeniden tara)")
                self.btn_serial.setChecked(False)
                return
            try:
                self.serial.open(port)
            except serial.SerialException as e:
                self.log("ERR", f"{port} açılamadı: {e}  (idf.py monitor açık olabilir)")
                self.btn_serial.blockSignals(True)
                self.btn_serial.setChecked(False)
                self.btn_serial.blockSignals(False)
                return
            self.cfg["serial_port"] = port
            settings.save(self.cfg)
            self.port_combo.setEnabled(False)
            self.btn_serial.setText("KES")
            self.log("SYS", f"Seri port açıldı: {port} @ 115200 (DTR/RTS kapalı)")
            self.serial.send("S")  # durum iste → $ST
        else:
            self.serial.close("kullanıcı kesti")

    def _on_serial_closed(self, reason: str):
        if self.btn_track.isChecked():
            self._set_track_button(False)
            self.loop.set_tracking(False)
            self.log("WARN", "Seri port kapandığı için takip durdu")
        self.btn_serial.blockSignals(True)
        self.btn_serial.setChecked(False)
        self.btn_serial.blockSignals(False)
        self.btn_serial.setText("BAĞLAN")
        self.port_combo.setEnabled(True)
        self.log("SYS" if reason == "kullanıcı kesti" else "ERR", f"Seri port kapandı: {reason}")

    # ================================================================ model / takip / komutlar
    def _update_model_buttons(self):
        ok = registry.is_available("C")
        self.btn_model_c.setEnabled(ok)
        self.btn_model_c.setToolTip(registry.LABELS["C"][1] if ok else "Eğitilmiş model yok: models/airplane_c.pt")

    def _select_model(self, key: str):
        self.loop.request_model(key)
        self.log("SYS", f"Model seçildi: {registry.LABELS[key][0]} (yükleniyor…)")

    def _set_track_button(self, on: bool):
        self.btn_track.blockSignals(True)
        self.btn_track.setChecked(on)
        self.btn_track.blockSignals(False)
        for b in (self.btn_track, self.pid_page.btn_track):
            b.blockSignals(True)
            b.setChecked(on)
            b.blockSignals(False)
            b.setText("■ TAKİP DURDUR" if on else "▶ TAKİP BAŞLAT")

    def _on_track_toggled(self, on: bool):
        if on:
            if not self.serial.is_open:
                self.log("ERR", "Takip başlatılamadı: seri port bağlı değil")
                self._set_track_button(False)
                return
            if self.stream is None:
                self.log("WARN", "Stream bağlı değil: görüntü gelene kadar $E/$N gönderilmez")
            self.serial.send("T")
            self.loop.set_tracking(True)
            self._set_track_button(True)
            self.log("SYS", "Takip başladı")
        else:
            self.loop.set_tracking(False)
            self._set_track_button(False)
            self.serial.send("H")
            self.log("SYS", "Takip durdu, başlangıç konumuna dönülüyor")

    def _on_pid_toggled(self, on: bool):
        self.pages.setCurrentIndex(1 if on else 0)
        self.btn_pid.setText("◀ ANA EKRAN" if on else "PID")
        if on and self.serial.is_open:
            self.pid_page.on_open()

    def _send_pid(self, body: str) -> bool:
        return self.serial.send(body)

    def _stop_tracking_silently(self, why: str):
        """$A / $H gibi komutlar ESP'de takibi zaten durdurur; PC gönderimini de kes."""
        if self.btn_track.isChecked():
            self.loop.set_tracking(False)
            self._set_track_button(False)
            self.log("SYS", f"Takip durdu ({why})")

    def _send_user(self, body: str):
        if body[0] in ("A", "H"):
            self._stop_tracking_silently(f"${body[0]} komutu")
        if not self.serial.send(body):
            self.log("ERR", f"${body} gönderilemedi: seri port bağlı değil")

    def _quick(self, body: str):
        self._send_user(body)

    def _on_command(self):
        text = self.cmd.text().strip()
        if not text:
            return
        self.cmd.push_history(text)
        self.cmd.clear()
        try:
            body = protocol.command_from_user(text)
        except ValueError as e:
            self.log("ERR", f"'{text}': {e}")
            return
        self._send_user(body)

    # ================================================================ periyodik yenileme
    def _tick(self):
        self._update_video()
        self._drain_serial()
        now = time.monotonic()
        if now - self._last_slow >= SLOW_TICK_S:
            self._last_slow = now
            self._update_indicators(now)

    def _update_video(self):
        """Tespit sonucu tazeyse tespit yapılan kareyi + kutuları göster (kutular kareyle hizalı kalsın),
        değilse (model yükleniyor / hata) ham stream karesini göster."""
        if not self.stream:
            return
        res = self.loop.latest()
        fresh = res is not None and time.monotonic() - res.t < RESULT_FRESH_S
        if fresh:
            if res.seq == self._last_res_seq:
                return
            self._last_res_seq = res.seq
            frame = res.frame
            self.pid_page.add_error(res.t, res.ex, res.ey)
            self._each_video(lambda v: v.set_overlay(res.detections, res.target, res.ex, res.ey))
            status = "HEDEF YOK" if res.target is None else ""
        else:
            seq, frame = self.stream.latest()
            if frame is None:
                if self._last_seq != -1:
                    self._last_seq = -1
                    self._clear_video()
                return
            if seq == self._last_seq:
                return
            self._last_seq = seq
            self._each_video(lambda v: v.set_overlay())
            status = {"loading": "MODEL YÜKLENİYOR", "error": "MODEL HATASI"}.get(self.loop.state, "")
        h, w = frame.shape[:2]
        self._frame_size = (w, h)
        img = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888).copy()
        for v in self._videos():
            v.status_text = status
            v.set_image(img)

    def _videos(self):
        return (self.video, self.pid_page.video)

    def _each_video(self, fn):
        for v in self._videos():
            fn(v)

    def _clear_video(self):
        for v in self._videos():
            v.set_overlay()
            v.set_image(None)
            v.status_text = "SİNYAL YOK"

    def _drain_serial(self):
        for _ in range(MAX_EVENTS_PER_TICK):
            try:
                kind, data = self.serial.events.get_nowait()
            except Exception:
                break
            if kind == "log":
                self.log("ESP", data)
            elif kind == "tx":
                if self.chk_show_e.isChecked() or not data.startswith(("$E", "$N")):
                    self.log("TX", data)
            elif kind == "rx":
                self._handle_rx(data)
            elif kind == "closed":
                self._on_serial_closed(data)

    def _handle_rx(self, msg: protocol.Message):
        if not msg.checksum_ok:
            self.log("WARN", f"{msg.raw}   (checksum tutmadı, yok sayıldı)")
            return
        tag = {"OK": "OK", "ERR": "ERR"}.get(msg.cmd, "RX")
        self.log(tag, msg.raw)
        if msg.cmd == "PV":
            self.pid_page.on_pv(msg.fields)
        elif msg.cmd == "OK":
            self.pid_page.on_ok(msg.fields)
        elif msg.cmd == "ERR":
            self.pid_page.on_err(msg.fields)
        elif msg.cmd == "ST":
            st = protocol.parse_status(msg)
            if st:
                self._last_st, self._last_st_t = st, time.monotonic()
                self._apply_status(st)

    def _apply_status(self, st: protocol.Status):
        self.kv_esp.set("mode", st.mode_name)
        self.kv_esp.set("pan", f"{st.pan:6.1f}°")
        self.kv_esp.set("tilt", f"{st.tilt:6.1f}°")
        self.pid_page.add_angles(time.monotonic(), st.pan, st.tilt)
        self.ind_mode.set_state(MODE_STATE.get(st.mode_name, "unknown"), f"MOD {st.mode_name}")
        self._apply_mask(st.mask, "$ST")

    def _apply_mask(self, mask: int | None, source: str):
        if mask is None:
            self.lbl_mask.setText("—")
            self.lbl_mask_src.setText("—")
            for ind in self.error_indicators.values():
                ind.set_state("unknown", "?")
            return
        self.lbl_mask.setText(f"0x{mask:02X}")
        self.lbl_mask_src.setText(source)
        for bit, ind in self.error_indicators.items():
            if mask & bit:
                ind.set_state("err", "HATA")
            else:
                ind.set_state("ok", "OK")

    def _update_indicators(self, now: float):
        self.clock.setText(datetime.now().strftime("%H:%M:%S"))

        # Stream
        if self.stream is None:
            self.ind_stream.set_state("unknown", "KAPALI")
            self.kv_pc.set("rx_fps", "—")
        elif self.stream.connected:
            self.ind_stream.set_state("ok", f"{self.stream.fps:4.1f} FPS")
            self.kv_pc.set("rx_fps", f"{self.stream.fps:.1f}")
            self.ind_stream.setToolTip(self.stream.url)
        else:
            self.ind_stream.set_state("warn", "BAĞLANIYOR")
            self.kv_pc.set("rx_fps", "—")
            self.ind_stream.setToolTip(self.stream.error or "bağlanıyor…")

        # Seri port
        st_fresh = self._last_st is not None and now - self._last_st_t < ST_STALE_S
        if not self.serial.is_open:
            self.ind_serial.set_state("unknown", "KAPALI")
        elif st_fresh:
            self.ind_serial.set_state("ok", self.serial.port)
        else:
            self.ind_serial.set_state("warn", f"{self.serial.port} $ST YOK")

        if not st_fresh:
            self.ind_mode.set_state("unknown", "MOD —")
            for k in ("mode", "pan", "tilt"):
                self.kv_esp.set(k, "—")

        # /status
        data = self.poller.latest() if self.poller else None
        if data:
            self.kv_status.set("fps", f"{data.get('stream_fps', 0):.1f}")
            res = data.get("frame_size", "—")
            if self._frame_size:
                res = f"{res} {self._frame_size[0]}×{self._frame_size[1]}"
            self.kv_status.set("res", res)
            self.kv_status.set("ip", str(data.get("ip", "—")))
            self.kv_status.set("rssi", f"{data.get('rssi', 0)} dBm")
            self.kv_status.set("heap", f"{data.get('free_heap', 0) / 1024:.1f} KB")
            self.kv_status.set("psram", f"{data.get('free_psram', 0) / 1024 / 1024:.2f} MB")
            self.kv_status.set("uptime", _fmt_uptime(data.get("uptime_s", 0)))
        else:
            for k in ("fps", "res", "ip", "rssi", "heap", "psram", "uptime"):
                self.kv_status.set(k, "—")

        # PC / tespit
        lp = self.loop
        self.kv_pc.set("model", {"loading": "YÜKLENİYOR", "error": "HATA"}.get(lp.state, lp.model_name))
        self.kv_pc.set("device", lp.device_name)
        self.kv_pc.set("det_ms", f"{lp.det_ms:.1f} ms" if lp.state == "ready" and lp.det_ms else "—")
        self.kv_pc.set("tx_hz", f"{lp.tx_hz:.0f} Hz" if lp.tracking else "—")
        if lp.state == "error" and lp.error != getattr(self, "_shown_error", ""):
            self._shown_error = lp.error
            self.log("ERR", f"Model: {lp.error}")
        info = ("TAKİP AKTİF", "ok") if lp.tracking else ("TAKİP KAPALI", "unknown")
        for v in self._videos():
            v.info_right, v.info_right_state = info
            v.update()

        # Hata bitleri: $ST öncelikli, yoksa /status
        if st_fresh:
            self._apply_mask(self._last_st.mask, "$ST")
        elif data and "error_mask" in data:
            self._apply_mask(int(data["error_mask"]), "/status")
        else:
            self._apply_mask(None, "")

    # ================================================================ yardımcılar
    def log(self, tag: str, text: str):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        color = theme.LOG_COLORS.get(tag, theme.TEXT)
        label = f"[{tag}]".ljust(6).replace(" ", "&nbsp;")
        self.log_view.appendHtml(
            f"<span style='color:{theme.TEXT_DIM}'>{ts}</span>&nbsp;&nbsp;"
            f"<span style='color:{color}'>{label}&nbsp;{html.escape(text)}</span>"
        )

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def closeEvent(self, e):
        """Kapanırken: ESP'yi başlangıç konumuna al, portu düzgün kapat (UIPLAN §5)."""
        self._timer.stop()
        self.loop.set_tracking(False)
        self.loop.stop()
        if self.serial.is_open:
            self.serial.send("H")
            time.sleep(0.05)
            self.serial.close("uygulama kapandı")
        self._stop_stream()
        settings.save(self.cfg)
        super().closeEvent(e)


def _fmt_uptime(s: int) -> str:
    s = int(s)
    return f"{s // 3600:d}:{s // 60 % 60:02d}:{s % 60:02d}"
