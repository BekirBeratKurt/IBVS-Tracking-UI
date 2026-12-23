"""Renk paleti ve Qt stil sayfası (askeri HUD teması, bordo vurgu).

Seçenekler paneli (ölçek, yüksek kontrast, renk körü paleti, log yazı boyutu) `apply()` ile
bu modüldeki değerleri değiştirir ve yeni stil sayfasını döner. Widget'lar renkleri çizim anında
buradan okuduğu için değişiklik canlı uygulanır."""

FONT_FAMILY = "Cascadia Mono, Consolas, monospace"

# Zemin ve çerçeveler
BG = "#0A0B0D"
PANEL_BG = "#111317"
PANEL_BG_DEEP = "#08090B"
BORDER = "#262A31"

# Vurgu: koyu bordo (hata kırmızısıyla karışmaması için koyu ve doygunluğu düşük)
ACCENT = "#6E1A28"
ACCENT_HI = "#A0384A"   # bordo başlık / çerçeve vurgusu

# Yazı
TEXT = "#D8D4CC"
TEXT_DIM = "#7B7F88"

# Durum renkleri (renge ek olarak her durumun simgesi ve metni de var)
OK = "#3FA66B"
WARN = "#E0A526"
ERR = "#FF4A3D"
UNKNOWN = "#5A5E66"

INFO = "#B9BCC4"
TARGET = "#4FE08A"   # görüntü üzerindeki kilitli hedef (video üstünde okunur olsun diye parlak)

# Ayarlanabilir değerler
SCALE = 1.0      # arayüz / yazı ölçeği
LOG_PT = 10      # log yazı boyutu (pt)

# Durum → (renk, simge)
STATUS_STYLE = {
    "ok": (OK, "●"),
    "info": (INFO, "◆"),
    "warn": (WARN, "▲"),
    "err": (ERR, "✖"),
    "unknown": (UNKNOWN, "○"),
}

# Log akışı renkleri (etiket → renk)
LOG_COLORS = {
    "SYS": TEXT_DIM,     # arayüzün kendi mesajları
    "ESP": "#8E9199",    # ESP log satırları ($ ile başlamayan)
    "RX": "#D58A9A",     # ESP → PC protokol mesajları (açık bordo)
    "TX": "#6FA8C7",     # PC → ESP
    "OK": OK,
    "ERR": ERR,
    "WARN": WARN,
}

def _pt(base: float) -> str:
    return f"{base * SCALE:.1f}pt"


def build_stylesheet() -> str:
    return f"""
* {{
    font-family: {FONT_FAMILY};
    font-size: {_pt(10)};
    color: {TEXT};
}}
QMainWindow, QWidget#Root {{
    background: {BG};
}}
QFrame#Panel {{
    background: {PANEL_BG};
    border: 1px solid {BORDER};
}}
QLabel {{
    background: transparent;
}}
QLabel#PanelTitle {{
    color: {ACCENT_HI};
    font-weight: bold;
    letter-spacing: 2px;
    padding: 5px 8px;
    border-bottom: 1px solid {ACCENT};
}}
QLabel#SectionTitle {{
    color: {TEXT_DIM};
    letter-spacing: 1px;
    padding-top: 8px;
}}
QLabel#Key {{
    color: {TEXT_DIM};
}}
QLabel#Value {{
    color: {TEXT};
    font-weight: bold;
}}
QLabel#AppTitle {{
    font-size: {_pt(15)};
    font-weight: bold;
    letter-spacing: 3px;
    color: {TEXT};
}}
QLabel#AppSubtitle {{
    color: {ACCENT_HI};
    letter-spacing: 2px;
}}
QLabel#Clock {{
    color: {TEXT_DIM};
}}
QFrame#Header {{
    background: {PANEL_BG};
    border: 1px solid {BORDER};
    border-bottom: 2px solid {ACCENT};
}}
QPushButton {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 6px 14px;
    letter-spacing: 1px;
}}
QPushButton:hover {{
    border-color: {ACCENT_HI};
}}
QPushButton:checked {{
    background: {ACCENT};
    border-color: {ACCENT_HI};
    color: #FFFFFF;
}}
QPushButton:disabled {{
    color: {UNKNOWN};
    border-style: dashed;
}}
QLineEdit#HostField, QComboBox {{
    background: {PANEL_BG_DEEP};
    border: 1px solid {BORDER};
    padding: 5px 6px;
}}
QLineEdit#HostField:focus, QComboBox:focus {{
    border-color: {ACCENT_HI};
}}
QComboBox::drop-down {{
    border: none;
    width: 16px;
}}
QComboBox QAbstractItemView {{
    background: {PANEL_BG};
    border: 1px solid {ACCENT};
    selection-background-color: {ACCENT};
}}
QSpinBox, QDoubleSpinBox {{
    background: {PANEL_BG_DEEP};
    border: 1px solid {BORDER};
    padding: 4px 6px;
}}
QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT_HI};
}}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0;
    border: none;
}}
QPushButton#TrackButton {{
    font-size: {_pt(12)};
    font-weight: bold;
    letter-spacing: 3px;
    padding: 12px;
    border: 1px solid {ACCENT_HI};
}}
QPushButton#TrackButton:checked {{
    background: {ACCENT};
    color: #FFFFFF;
}}
QLabel#FieldLabel {{
    color: {TEXT_DIM};
}}
QPlainTextEdit#Log {{
    font-size: {LOG_PT}pt;
    background: {PANEL_BG_DEEP};
    border: none;
    padding: 4px;
}}
QLineEdit#Command {{
    background: {PANEL_BG_DEEP};
    border: none;
    border-top: 1px solid {ACCENT};
    padding: 6px;
}}
QLabel#Prompt {{
    color: {ACCENT_HI};
    font-weight: bold;
    padding-left: 8px;
}}
QCheckBox {{
    color: {TEXT_DIM};
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 12px; height: 12px;
    border: 1px solid {TEXT_DIM};
    background: {PANEL_BG_DEEP};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT_HI};
    border-color: {ACCENT_HI};
}}
QScrollBar:vertical {{
    background: {PANEL_BG_DEEP};
    width: 8px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {BORDER};
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
}}
QDialog#Options {{
    background: {PANEL_BG};
    border: 1px solid {ACCENT_HI};
}}
QLabel#Hint {{
    color: {TEXT_DIM};
    font-size: {_pt(9)};
}}
"""


# --- paletler -------------------------------------------------------------------------
_NORMAL = dict(BG="#0A0B0D", PANEL_BG="#111317", PANEL_BG_DEEP="#08090B", BORDER="#262A31",
               ACCENT="#6E1A28", ACCENT_HI="#A0384A", TEXT="#D8D4CC", TEXT_DIM="#7B7F88",
               UNKNOWN="#5A5E66", INFO="#B9BCC4")
_HIGH_CONTRAST = dict(BG="#000000", PANEL_BG="#000000", PANEL_BG_DEEP="#000000", BORDER="#9AA0AA",
                      ACCENT="#8C2234", ACCENT_HI="#E8687D", TEXT="#FFFFFF", TEXT_DIM="#D2D4D8",
                      UNKNOWN="#A8ACB4", INFO="#FFFFFF")
# Durum renkleri: normal (yeşil / sarı / kırmızı) ve renk körü dostu (Okabe-Ito: mavi / sarı / turuncu-kızıl)
_STATUS_NORMAL = dict(OK="#3FA66B", WARN="#E0A526", ERR="#FF4A3D", TARGET="#4FE08A")
_STATUS_CB = dict(OK="#56B4E9", WARN="#F0E442", ERR="#D55E00", TARGET="#56B4E9")


def apply(scale: float = 1.0, high_contrast: bool = False, cb_palette: bool = False, log_pt: int = 10) -> str:
    """Seçenekleri uygula, yeni stil sayfasını döndür."""
    g = globals()
    g.update(_HIGH_CONTRAST if high_contrast else _NORMAL)
    g.update(_STATUS_CB if cb_palette else _STATUS_NORMAL)
    g["SCALE"], g["LOG_PT"] = scale, log_pt
    STATUS_STYLE.update(ok=(OK, "●"), info=(INFO, "◆"), warn=(WARN, "▲"), err=(ERR, "✖"),
                        unknown=(UNKNOWN, "○"))
    LOG_COLORS.update(SYS=TEXT_DIM, ESP="#B5B8BE" if high_contrast else "#8E9199", OK=OK, ERR=ERR, WARN=WARN)
    return build_stylesheet()


STYLESHEET = build_stylesheet()
