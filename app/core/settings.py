"""Kalıcı yerel ayarlar (proje kökündeki settings.json; git'e girmez)."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "settings.json"

DEFAULTS = {
    "esp_host": "trackbot.local",
    "serial_port": "",
    # seçenekler paneli
    "ui_scale": 1.0,
    "high_contrast": False,
    "cb_palette": False,
    "log_pt": 10,
}


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        data.update(json.loads(PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save(data: dict) -> None:
    try:
        PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
