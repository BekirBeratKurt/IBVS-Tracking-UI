"""MJPEG stream okuyucu: ayrı thread'de sürekli okur, sadece en son kareyi tutar (PC_INTERFACE §1.2).

Bağlantı koparsa kendiliğinden yeniden dener. Arayüzden bağımsızdır; arayüz `latest()` ile son kareyi çeker.
"""
import socket
import threading
import time

import cv2

OPEN_TIMEOUT_MS = 3000
READ_TIMEOUT_MS = 3000
RETRY_S = 2.0
STALE_S = 2.0  # bu süredir kare gelmiyorsa "bağlı değil" sayılır


def resolve(host: str) -> str:
    """mDNS (.local) Windows'ta yavaş olabilir: adı bir kez IP'ye çevir."""
    try:
        return socket.gethostbyname(host)
    except OSError:
        return host


class StreamReader:
    def __init__(self, host: str, port: int = 81):
        self.host, self.port = host, port
        self.url = ""
        self._frame = None
        self._seq = 0
        self._last_t = 0.0
        self._fps = 0.0
        self._error = ""
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="stream", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)

    # --------------------------------------------------------------- okuma
    def latest(self):
        """(sıra_no, kare) döner. Kare yoksa (sıra_no, None)."""
        with self._lock:
            return self._seq, self._frame

    @property
    def connected(self) -> bool:
        return self._frame is not None and (time.monotonic() - self._last_t) < STALE_S

    @property
    def fps(self) -> float:
        return self._fps if self.connected else 0.0

    @property
    def error(self) -> str:
        return self._error

    # --------------------------------------------------------------- thread
    def _loop(self):
        while self._running:
            ip = resolve(self.host)
            self.url = f"http://{ip}:{self.port}/stream"
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG,
                                   [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, OPEN_TIMEOUT_MS,
                                    cv2.CAP_PROP_READ_TIMEOUT_MSEC, READ_TIMEOUT_MS])
            if not cap.isOpened():
                self._error = f"açılamadı: {self.url}"
                cap.release()
                self._sleep(RETRY_S)
                continue
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self._error = ""
            n, t0 = 0, time.monotonic()
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    self._error = "kare okunamadı, yeniden bağlanılıyor"
                    break
                now = time.monotonic()
                with self._lock:
                    self._frame, self._seq, self._last_t = frame, self._seq + 1, now
                n += 1
                if now - t0 >= 1.0:
                    self._fps, n, t0 = n / (now - t0), 0, now
            cap.release()
            with self._lock:
                self._frame = None
            if self._running:
                self._sleep(RETRY_S)

    def _sleep(self, s: float):
        end = time.monotonic() + s
        while self._running and time.monotonic() < end:
            time.sleep(0.05)
