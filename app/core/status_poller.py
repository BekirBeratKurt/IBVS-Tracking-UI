"""ESP /status JSON'unu ayrı thread'de saniyede bir sorgular (PC_INTERFACE §1.1)."""
import threading
import time

import requests

from .stream import resolve

PERIOD_S = 1.0
TIMEOUT_S = 1.5


class StatusPoller:
    def __init__(self, host: str):
        self.host = host
        self._data: dict | None = None
        self._t = 0.0
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="status", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def latest(self) -> dict | None:
        """Son 3 sn içinde alınmış durum, yoksa None."""
        if self._data is not None and time.monotonic() - self._t < 3 * PERIOD_S:
            return self._data
        return None

    def _loop(self):
        ip = resolve(self.host)
        session = requests.Session()
        while self._running:
            t0 = time.monotonic()
            try:
                r = session.get(f"http://{ip}/status", timeout=TIMEOUT_S)
                r.raise_for_status()
                self._data, self._t = r.json(), time.monotonic()
            except (requests.RequestException, ValueError):
                ip = resolve(self.host)  # IP değişmiş olabilir
            time.sleep(max(0.0, PERIOD_S - (time.monotonic() - t0)))
