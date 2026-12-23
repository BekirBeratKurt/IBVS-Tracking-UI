"""Seçenekler paneli (UIPLAN §4.4): basit erişilebilirlik ayarları.

Her değişiklik anında uygulanır ve settings.json'a kaydedilir (on_change geri çağrısı ile).
"""
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout)

SCALES = (1.0, 1.25, 1.5)
DEFAULTS = {"ui_scale": 1.0, "high_contrast": False, "cb_palette": False, "log_pt": 10}


class OptionsDialog(QDialog):
    def __init__(self, opts: dict, on_change, parent=None):
        super().__init__(parent)
        self.setObjectName("Options")
        self.setWindowTitle("Seçenekler")
        self.setModal(False)
        self._on_change = on_change
        self._loading = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(10)

        title = QLabel("▌ SEÇENEKLER")
        title.setObjectName("PanelTitle")
        lay.addWidget(title)

        # Ölçek
        lay.addWidget(self._section("ARAYÜZ / YAZI ÖLÇEĞİ"))
        row = QHBoxLayout()
        row.setSpacing(0)
        self.scale_group = QButtonGroup(self)
        self.scale_buttons = {}
        for sc in SCALES:
            b = QPushButton(f"%{int(sc * 100)}")
            b.setCheckable(True)
            self.scale_group.addButton(b)
            b.clicked.connect(self._changed)
            row.addWidget(b)
            self.scale_buttons[sc] = b
        lay.addLayout(row)
        lay.addWidget(self._hint("Yazılar ve sabit genişlikli alanlar büyür. %150'de 1920×1080 ekranda\n"
                                 "bazı paneller sıkışabilir."))

        # Görünüm
        lay.addWidget(self._section("GÖRÜNÜM"))
        self.chk_contrast = QCheckBox("Yüksek kontrast (siyah zemin, beyaz yazı, belirgin çerçeveler)")
        self.chk_contrast.toggled.connect(self._changed)
        lay.addWidget(self.chk_contrast)
        self.chk_cb = QCheckBox("Renk körlüğüne uygun palet (yeşil/kırmızı yerine mavi/turuncu)")
        self.chk_cb.toggled.connect(self._changed)
        lay.addWidget(self.chk_cb)
        lay.addWidget(self._hint("Durumlar her zaman renge ek olarak simge ve metinle de gösterilir:\n"
                                 "● iyi   ◆ bilgi   ▲ uyarı   ✖ hata   ○ bilinmiyor"))

        # Log
        lay.addWidget(self._section("LOG"))
        row = QHBoxLayout()
        lbl = QLabel("Log yazı boyutu")
        lbl.setObjectName("FieldLabel")
        row.addWidget(lbl)
        self.spin_log = QSpinBox()
        self.spin_log.setRange(8, 18)
        self.spin_log.setSuffix(" pt")
        self.spin_log.valueChanged.connect(self._changed)
        row.addWidget(self.spin_log)
        row.addStretch(1)
        lay.addLayout(row)

        lay.addSpacing(6)
        row = QHBoxLayout()
        b_def = QPushButton("VARSAYILANLAR")
        b_def.clicked.connect(lambda: self.set_values(DEFAULTS, notify=True))
        b_close = QPushButton("KAPAT")
        b_close.clicked.connect(self.close)
        row.addWidget(b_def)
        row.addStretch(1)
        row.addWidget(b_close)
        lay.addLayout(row)

        self.set_values(opts)

    @staticmethod
    def _section(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("SectionTitle")
        return lbl

    @staticmethod
    def _hint(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("Hint")
        return lbl

    def set_values(self, opts: dict, notify: bool = False):
        self._loading = True
        sc = min(SCALES, key=lambda s: abs(s - opts.get("ui_scale", 1.0)))
        self.scale_buttons[sc].setChecked(True)
        self.chk_contrast.setChecked(bool(opts.get("high_contrast", False)))
        self.chk_cb.setChecked(bool(opts.get("cb_palette", False)))
        self.spin_log.setValue(int(opts.get("log_pt", 10)))
        self._loading = False
        if notify:
            self._changed()

    def values(self) -> dict:
        scale = next(s for s, b in self.scale_buttons.items() if b.isChecked())
        return {"ui_scale": scale, "high_contrast": self.chk_contrast.isChecked(),
                "cb_palette": self.chk_cb.isChecked(), "log_pt": self.spin_log.value()}

    def _changed(self, *_):
        if not self._loading:
            self._on_change(self.values())
