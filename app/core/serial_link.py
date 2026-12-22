"""Seri port bağlantısı (PC_INTERFACE §2.1).

- Port DTR/RTS kapalı açılır (aksi halde bazı kartlar resetlenir / download moduna girer).
- Okuma ayrı thread'de; gelen her şey `events` kuyruğuna konur, arayüz kuyruğu boşaltır.
- Yazma kilitle korunur; birden fazla thread güvenle yazabilir. Gönderilen her mesaj da kuyruğa 'tx' olarak düşer.

Kuyruk olayları (tür, veri):
  ("log", str)            ESP log satırı ('$' ile başlamayan)
  ("rx", Message)         protokol mesajı
  ("tx", str)             PC'nin gönderdiği satır
  ("closed", str)         port kapandı / koptu (sebep)
"""
import queue
import re
import threading

import serial
from serial.tools import list_ports

from . import protocol

BAUD = 115200
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def available_ports() -> list[tuple[str, str]]:
    """[(cihaz, açıklama)] ör. [('COM5', 'USB-SERIAL CH340 (COM5)')]"""
    return [(p.device, p.description) for p in sorted(list_ports.comports(), key=lambda p: p.device)]


class SerialLink:
    def __init__(self):
        self.events: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self._ser: serial.Serial | None = None
        self._wlock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self.port = ""

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self, port: str):
        """Hata olursa serial.SerialException fırlatır."""
        self.close()
        ser = serial.Serial()
        ser.port, ser.baudrate, ser.timeout = port, BAUD, 0.1
        ser.dtr = False
        ser.rts = False
        ser.open()
        self._ser, self.port = ser, port
        self._running = True
        self._thread = threading.Thread(target=self._read_loop, name="serial-rx", daemon=True)
        self._thread.start()

    def close(self, reason: str = "kapatıldı"):
        if self._ser is None:
            return
        self._running = False
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)
        try:
            self._ser.close()
        except serial.SerialException:
            pass
        self._ser = None
        self.events.put(("closed", reason))

    def send(self, body: str) -> bool:
        """Gövdeyi checksum'la gönderir. Port kapalıysa False."""
        data = protocol.build(body)
        with self._wlock:
            if not self.is_open:
                return False
            try:
                self._ser.write(data)
            except serial.SerialException as e:
                self._fail(f"yazma hatası: {e}")
                return False
        self.events.put(("tx", data.decode("ascii").rstrip()))
        return True

    def _read_loop(self):
        buf = b""
        while self._running:
            try:
                chunk = self._ser.read(self._ser.in_waiting or 1)
            except (serial.SerialException, OSError, TypeError, AttributeError) as e:
                if self._running:
                    self._fail(f"okuma hatası: {e}")
                return
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = _ANSI.sub("", raw.decode("utf-8", errors="replace")).strip("\r\n ")
                if not line:
                    continue
                msg = protocol.parse(line)
                self.events.put(("rx", msg) if msg else ("log", line))

    def _fail(self, reason: str):
        """Port koptu (USB çekildi vb.)."""
        self._running = False
        try:
            if self._ser:
                self._ser.close()
        except serial.SerialException:
            pass
        self._ser = None
        self.events.put(("closed", reason))
