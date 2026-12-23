"""Tespit modülleri için ortak arayüz. Arayüz ve haberleşme kodu sadece bunu bilir;
hangi model kullanılırsa kullanılsın (renk eşikleme, YOLO, ...) aynı biçimde sonuç döner."""
from dataclasses import dataclass


@dataclass
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    conf: float
    label: str = ""

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2


class Detector:
    """Alt sınıflar `load()` ve `detect()` yazar. `load()` yavaş olabilir (model + GPU ısınma)."""

    name = "?"
    device_name = "?"

    def load(self) -> None:
        raise NotImplementedError

    def detect(self, frame) -> list[Detection]:
        """BGR kare (H×W×3, çevrilmemiş) → tespit listesi (piksel koordinatları)."""
        raise NotImplementedError
