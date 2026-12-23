"""Uygulama girişi.

Çalıştırma:  .venv\\Scripts\\python -m app.main            (tam ekran)
             .venv\\Scripts\\python -m app.main --windowed (geliştirme için pencere)
             Masaüstü kısayolu: tools\\create_shortcut.ps1 (pythonw ile, konsolsuz)
Kısayollar:  F11 tam ekran aç/kapa, Ctrl+Q çıkış
"""
import argparse
import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Dosya doğrudan çalıştırılırsa (VS Code "Run", python app\main.py) proje kökünü yola ekle
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))


def _setup_windowless_logging():
    """pythonw (masaüstü kısayolu) ile konsol yok: çıktı ve hatalar kaybolmasın diye logs/app.log'a yaz."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    f = open(log_dir / "app.log", "a", encoding="utf-8", buffering=1)
    f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} başlatıldı =====\n")
    sys.stdout = sys.stderr = f

    def hook(exc_type, exc, tb):
        f.write("YAKALANMAMIŞ HATA:\n" + "".join(traceback.format_exception(exc_type, exc, tb)))
    sys.excepthook = hook


_setup_windowless_logging()

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui import theme  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

ICON = ROOT / "assets" / "icon.ico"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--windowed", action="store_true", help="tam ekran yerine 1600x900 pencere")
    args, qt_args = ap.parse_known_args()

    if sys.platform == "win32":
        # Görev çubuğunda python.exe yerine uygulamanın kendi simgesi görünsün
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("IBVS.TrackBot")

    app = QApplication([sys.argv[0], *qt_args])
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    app.setStyleSheet(theme.STYLESHEET)
    win = MainWindow()
    if args.windowed:
        win.resize(1600, 900)
        win.show()
    else:
        win.showFullScreen()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
