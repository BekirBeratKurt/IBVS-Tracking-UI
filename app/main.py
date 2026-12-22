"""Uygulama girişi.

Çalıştırma:  .venv\\Scripts\\python -m app.main            (tam ekran)
             .venv\\Scripts\\python -m app.main --windowed (geliştirme için pencere)
Kısayollar:  F11 tam ekran aç/kapa, Ctrl+Q çıkış
"""
import argparse
import sys
from pathlib import Path

# Dosya doğrudan çalıştırılırsa (VS Code "Run", python app\main.py) proje kökünü yola ekle
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from app.ui import theme
from app.ui.main_window import MainWindow


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--windowed", action="store_true", help="tam ekran yerine 1600x900 pencere")
    args, qt_args = ap.parse_known_args()

    app = QApplication([sys.argv[0], *qt_args])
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
