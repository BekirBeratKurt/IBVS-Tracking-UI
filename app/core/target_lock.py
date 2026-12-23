"""Hedef kilidi: kadrajda birden çok uçak olsa da hedefin kareden kareye atlamamasını sağlar.

- Kilit yokken: en yüksek güvenli tespit kilitlenir.
- Kilit varken: önceki konuma en yakın (ve kapı mesafesi içindeki) tespit seçilir.
- Hedef görünmezse kilit LOCK_MEMORY_S boyunca hatırlanır; bu sürede uzaktaki başka bir uçağa geçilmez.
"""
import math

from ..detect.base import Detection

LOCK_MEMORY_S = 0.5
GATE = 0.25  # kare köşegeninin bu oranından uzaktaki tespitler "aynı hedef" sayılmaz


class TargetLock:
    def __init__(self):
        self._pos: tuple[float, float] | None = None
        self._last_seen = 0.0

    def reset(self):
        self._pos = None

    @property
    def locked(self) -> bool:
        return self._pos is not None

    def update(self, dets: list[Detection], w: int, h: int, now: float) -> Detection | None:
        if self._pos is not None and now - self._last_seen > LOCK_MEMORY_S:
            self._pos = None  # kilit süresi doldu

        if self._pos is None:
            if not dets:
                return None
            target = max(dets, key=lambda d: d.conf)
        else:
            gate = GATE * math.hypot(w, h)
            px, py = self._pos
            near = [(math.hypot(d.cx - px, d.cy - py), d) for d in dets]
            near = [(dist, d) for dist, d in near if dist <= gate]
            if not near:
                return None
            target = min(near, key=lambda t: t[0])[1]

        self._pos = (target.cx, target.cy)
        self._last_seen = now
        return target
