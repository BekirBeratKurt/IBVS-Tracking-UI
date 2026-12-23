"""MediaPipe el tespiti (HandLandmarker, Apache-2.0). Eğitim gerektirmez.

- Model: models/hand_landmarker.task (~7.8 MB, yoksa indirilir)
- Her el için 21 eklem noktası verir. Kutu = noktaların sınırı.
- Takip noktası = avuç merkezi (bilek + 4 parmak kökü ortalaması): parmaklar açılıp kapansa da
  kayma yapmaz, kutu merkezinden daha kararlıdır.
- IMAGE kipi: her karede baştan arar. VIDEO kipi (kareler arası takip) denendi: aynı sabit karede
  eli bir bulup bir kaçırdı (1,0,1,0…) → $E/$N sırayla gider, hareket kesik olur. IMAGE kipi 10/10 buldu,
  hız aynı (~18 ms, CPU).
- Kameraya yakın eller için (~1,5 m'ye kadar); uzakta küçük kalan el bulunmaz.
"""
import urllib.request

import cv2

from .base import Detection, Detector
from .paths import MODELS_DIR

MODEL_PATH = MODELS_DIR / "hand_landmarker.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/latest/hand_landmarker.task")
CONF = 0.3  # 0.5 ve 0.4te JPEG gürültüsüyle el kareden kareye kaçtı (10/30, 21/30); 0.3te 30/30, yüz / uçak görsellerinde yanlış el yok
MAX_HANDS = 2
PALM = (0, 5, 9, 13, 17)  # bilek + işaret / orta / yüzük / serçe parmak kökleri


class MediaPipeHandDetector(Detector):
    name = "EL (MediaPipe)"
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
        opts = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=MAX_HANDS,
            min_hand_detection_confidence=CONF,
            min_hand_presence_confidence=CONF,
        )
        self._mp = mp
        self._det = vision.HandLandmarker.create_from_options(opts)

    def detect(self, frame) -> list[Detection]:
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = self._det.detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb))
        out = []
        for lms, handed in zip(res.hand_landmarks, res.handedness):
            pts = [(p.x * w, p.y * h) for p in lms]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            palm = (sum(pts[i][0] for i in PALM) / len(PALM), sum(pts[i][1] for i in PALM) / len(PALM))
            out.append(Detection(max(0.0, min(xs)), max(0.0, min(ys)), min(w, max(xs)), min(h, max(ys)),
                                 float(handed[0].score), "hand", center=palm, points=pts))
        return out
