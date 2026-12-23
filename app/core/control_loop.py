"""Kontrol döngüsü: kare → tespit → hedef kilidi → (ex, ey) → $E / $N.

Ayrı thread'de çalışır, arayüzden bağımsızdır (UIPLAN §5): arayüz yavaşlasa bile gönderim sürer.
- Her yeni kare için tam olarak bir mesaj gönderilir (PC_INTERFACE §3.1), sadece takip açıkken.
- Takip kapalıyken de tespit çalışır; sonuçlar ekranda görünür ama ESP'ye bir şey gitmez.
- Hata çevrilmemiş kare üzerinden hesaplanır ve [-1, 1]'e kırpılır (§2.3).
"""
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from ..detect import registry
from ..detect.base import Detection, Detector
from .serial_link import SerialLink
from .stream import StreamReader
from .target_lock import TargetLock


@dataclass
class Result:
    seq: int
    t: float
    frame: object                       # BGR ndarray (tespit yapılan kare)
    detections: list[Detection] = field(default_factory=list)
    target: Detection | None = None
    ex: float | None = None
    ey: float | None = None
    det_ms: float = 0.0


def _clip(v: float) -> float:
    return max(-1.0, min(1.0, v))


class ControlLoop:
    def __init__(self, link: SerialLink):
        self.link = link
        self.tracking = False
        self.state = "idle"        # idle | loading | ready | error
        self.error = ""
        self.model_name = "—"
        self.device_name = "—"
        self.det_ms = 0.0          # üstel ortalama
        self._stream: StreamReader | None = None
        self._want_key = "A"
        self._key: str | None = None
        self._detector: Detector | None = None
        self._lockon = TargetLock()
        self._tx_times: deque[float] = deque()
        self._result: Result | None = None
        self._rlock = threading.Lock()
        self._running = False

    # ------------------------------------------------------------ dışarıdan kontrol
    def start(self):
        self._running = True
        threading.Thread(target=self._run, name="control", daemon=True).start()

    def stop(self):
        self._running = False

    def set_stream(self, stream: StreamReader | None):
        self._stream = stream
        self._lockon.reset()

    def request_model(self, key: str):
        self._want_key = key

    def set_tracking(self, on: bool):
        self._lockon.reset()
        self.tracking = on

    def latest(self) -> Result | None:
        with self._rlock:
            return self._result

    @property
    def tx_hz(self) -> float:
        now = time.monotonic()
        while self._tx_times and now - self._tx_times[0] > 1.0:
            self._tx_times.popleft()
        return float(len(self._tx_times))

    # ------------------------------------------------------------ thread
    def _load(self, key: str):
        self.state, self.error = "loading", ""
        self._detector = None
        self._key = key
        try:
            det = registry.make(key)
            self.model_name = det.name
            det.load()
        except Exception as e:  # dosya yok, CUDA hatası vb. → arayüzde gösterilir
            self.state, self.error = "error", str(e)
            return
        if self._want_key == key:   # yüklenirken başka model istenmediyse
            self._detector = det
            self.device_name = det.device_name
            self.det_ms = 0.0
            self._lockon.reset()
            self.state = "ready"

    def _run(self):
        last_seq = -1
        while self._running:
            if self._want_key != self._key:
                self._load(self._want_key)
                continue
            stream, det = self._stream, self._detector
            if stream is None or det is None:
                time.sleep(0.01)
                continue
            seq, frame = stream.latest()
            if frame is None or seq == last_seq:
                time.sleep(0.002)
                continue
            last_seq = seq

            t0 = time.perf_counter()
            try:
                dets = det.detect(frame)
            except Exception as e:
                self.state, self.error = "error", f"tespit hatası: {e}"
                self._detector = None
                continue
            ms = (time.perf_counter() - t0) * 1000
            self.det_ms = ms if self.det_ms == 0 else 0.9 * self.det_ms + 0.1 * ms

            now = time.monotonic()
            h, w = frame.shape[:2]
            target = self._lockon.update(dets, w, h, now)
            ex = ey = None
            if target is not None:
                ex = _clip((target.cx - w / 2) / (w / 2))
                ey = _clip((target.cy - h / 2) / (h / 2))

            # Gönderim: tespitten hemen sonra, her kare için tam olarak bir mesaj
            if self.tracking:
                body = f"E,{ex:.3f},{ey:.3f}" if target is not None else "N"
                if self.link.send(body):
                    self._tx_times.append(now)

            with self._rlock:
                self._result = Result(seq, now, frame, dets, target, ex, ey, ms)
