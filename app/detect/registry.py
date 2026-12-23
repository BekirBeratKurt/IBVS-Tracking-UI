"""Arayüzdeki model seçicinin (A / C) arkasındaki dedektörler. Yeni hedef türü eklemek için
buraya bir satır eklemek yeterli; arayüz ve kontrol döngüsü değişmez."""
from .base import Detector
from .paths import MODELS_DIR

C_WEIGHTS = MODELS_DIR / "airplane_c.pt"

# anahtar → (düğme yazısı, açıklama)
LABELS = {
    "A": ("A · YÜZ", "MediaPipe yüz tespiti (test)"),
    "C": ("C · UÇAK", "Eğitilmiş uçak modeli (models/airplane_c.pt)"),
}


def is_available(key: str) -> bool:
    if key == "C":
        return C_WEIGHTS.exists()
    return key in LABELS


def make(key: str) -> Detector:
    if key == "A":
        from .mp_face import MediaPipeFaceDetector
        return MediaPipeFaceDetector()
    if key == "C":
        from .yolo import YoloDetector
        return YoloDetector("C · UÇAK (YOLO)", C_WEIGHTS)
    raise KeyError(key)
