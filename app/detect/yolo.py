"""YOLO tabanlı dedektör (Model C: Colab'da eğitilecek tek sınıflı uçak modeli)."""
from pathlib import Path

import numpy as np

from .base import Detection, Detector

CONF = 0.35  # güven eşiği


class YoloDetector(Detector):
    def __init__(self, name: str, path: Path, classes: list[int] | None = None):
        self.name, self.path, self.classes = name, path, classes
        self._model = None
        self._device = "cpu"

    def load(self):
        import torch                      # yavaş import: sadece model yüklenirken
        from ultralytics import YOLO

        if not self.path.exists():
            raise FileNotFoundError(f"model dosyası yok: {self.path}")
        if torch.cuda.is_available():
            self._device = 0
            self.device_name = torch.cuda.get_device_name(0)
        else:
            self._device = "cpu"
            self.device_name = "CPU"
        self._model = YOLO(str(self.path))
        # ısınma: ilk çağrı CUDA çekirdeklerini hazırlar, yavaştır
        self._model.predict(np.zeros((480, 640, 3), np.uint8), device=self._device, verbose=False)

    def detect(self, frame) -> list[Detection]:
        res = self._model.predict(frame, conf=CONF, classes=self.classes,
                                  device=self._device, verbose=False)[0]
        out = []
        for b in res.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            out.append(Detection(x1, y1, x2, y2, float(b.conf), res.names[int(b.cls)]))
        return out
