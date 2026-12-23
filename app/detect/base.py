"""Tespit modülleri için ortak arayüz. Arayüz ve haberleşme kodu sadece bunu bilir;
hangi model kullanılırsa kullanılsın (renk eşikleme, YOLO, ...) aynı biçimde sonuç döner."""
from dataclasses import dataclass, field


@dataclass
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    conf: float
    label: str = ""
    center: tuple[float, float] | None = None   # takip noktası; yoksa kutu merkezi
    points: list[tuple[float, float]] = field(default_factory=list)  # çizim için (ör. el eklemleri)

    @property
    def cx(self) -> float:
        return self.center[0] if self.center else (self.x1 + self.x2) / 2

    @property
    def cy(self) -> float:
        return self.center[1] if self.center else (self.y1 + self.y2) / 2


class Detector:
    """Alt sınıflar `load()` ve `detect()` yazar. `load()` yavaş olabilir (model + GPU ısınma)."""

    name = "?"
    device_name = "?"

    def load(self) -> None:
        raise NotImplementedError

    def detect(self, frame) -> list[Detection]:
        """BGR kare (H×W×3, çevrilmemiş) → tespit listesi (piksel koordinatları)."""
        raise NotImplementedError
