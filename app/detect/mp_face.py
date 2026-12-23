"""MediaPipe yüz tespiti (BlazeFace short-range, Apache-2.0). Test amaçlı hedef.

- Model: models/blaze_face_short_range.tflite (~230 KB, yoksa indirilir)
- Kameraya yakın yüzler için (~2 m'ye kadar); CPU'da kare başına birkaç ms.
"""
import urllib.request

import cv2

from .base import Detection, Detector
from .paths import MODELS_DIR

MODEL_PATH = MODELS_DIR / "blaze_face_short_range.tflite"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_detector/"
             "blaze_face_short_range/float16/latest/blaze_face_short_range.tflite")
CONF = 0.6  # 0.5'te uzak / küçük yüzlü karelerde yanlış tespit görüldü (gerçek yakın yüz ~0.9)


class MediaPipeFaceDetector(Detector):
    name = "A · YÜZ (MediaPipe)"
    device_name = "CPU (MediaPipe)"

    def __init__(self):
        self._det = None
        self._mp = None

    def load(self):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        if not MODEL_PATH.exists():
            MODELS_DIR.mkdir(exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        opts = vision.FaceDetectorOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=vision.RunningMode.IMAGE,
            min_detection_confidence=CONF,
        )
        self._mp = mp
        self._det = vision.FaceDetector.create_from_options(opts)

    def detect(self, frame) -> list[Detection]:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = self._det.detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb))
        out = []
        for d in res.detections:
            b = d.bounding_box
            out.append(Detection(b.origin_x, b.origin_y, b.origin_x + b.width, b.origin_y + b.height,
                                 float(d.categories[0].score), "face"))
        return out
