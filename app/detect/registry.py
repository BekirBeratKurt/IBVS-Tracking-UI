"""Arayüzdeki model seçicinin (A / C) arkasındaki dedektörler. Yeni hedef türü eklemek için
buraya bir satır eklemek yeterli; arayüz ve kontrol döngüsü değişmez.

Not: Uçak modeli eğitimi şimdilik yapılmıyor (C = el). Eğitilmiş bir YOLO modeli gelirse
`yolo.YoloDetector("…", MODELS_DIR / "airplane_c.pt")` ile yeni bir anahtar eklenebilir.
"""
from .base import Detector

# anahtar → (düğme yazısı, açıklama)
LABELS = {
    "A": ("YÜZ", "MediaPipe yüz tespiti"),
    "C": ("EL", "MediaPipe el tespiti (takip noktası: avuç merkezi)"),
}


def is_available(key: str) -> bool:
    return key in LABELS


def make(key: str) -> Detector:
    if key == "A":
        from .mp_face import MediaPipeFaceDetector
        return MediaPipeFaceDetector()
    if key == "C":
        from .mp_hand import MediaPipeHandDetector
        return MediaPipeHandDetector()
    raise KeyError(key)
