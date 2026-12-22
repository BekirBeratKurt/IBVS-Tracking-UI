"""UART protokolü (PC_INTERFACE.md §2): checksum, mesaj oluşturma, ayrıştırma, kullanıcı komutu çevirme."""
import re
from dataclasses import dataclass

MODES = {0: "MANUAL", 1: "TRACK", 2: "HOME", 3: "TIMEOUT"}

ERROR_BITS = {0x01: "WIFI", 0x02: "GOT_IP", 0x04: "SERVER", 0x08: "CAMERA_INIT",
              0x10: "UART_INIT", 0x20: "PAN_SERVO", 0x40: "TILT_SERVO"}


def checksum(body: str) -> int:
    cs = 0
    for b in body.encode("ascii"):
        cs ^= b
    return cs


def build(body: str) -> bytes:
    """'E,0.125,-0.340' → b'$E,0.125,-0.340*69\\n' (checksum her zaman eklenir)."""
    return f"${body}*{checksum(body):02X}\n".encode("ascii")


@dataclass
class Message:
    fields: list[str]
    checksum_ok: bool
    raw: str

    @property
    def cmd(self) -> str:
        return self.fields[0] if self.fields else ""


def parse(line: str) -> Message | None:
    """'$BODY*CS' → Message. '$' ile başlamayan satır log'dur → None."""
    if not line.startswith("$"):
        return None
    body, _, cs = line[1:].partition("*")
    ok = (cs == "") or (cs.strip().upper() == f"{checksum(body):02X}")
    return Message(body.split(","), ok, line)


@dataclass
class Status:
    """$ST,<mask hex>,<mod>,<pan>,<tilt>"""
    mask: int
    mode: int
    pan: float
    tilt: float

    @property
    def mode_name(self) -> str:
        return MODES.get(self.mode, f"?{self.mode}")


def parse_status(msg: Message) -> Status | None:
    if msg.cmd != "ST" or len(msg.fields) != 5:
        return None
    try:
        return Status(int(msg.fields[1], 16), int(msg.fields[2]),
                      float(msg.fields[3]), float(msg.fields[4]))
    except ValueError:
        return None


_SPLIT = re.compile(r"[,\s]+")


def command_from_user(text: str) -> str:
    """Komut satırı girdisini protokol gövdesine çevirir. Hatalıysa ValueError.

    'A 45 120' → 'A,45,120'   'p x 40 0 0' → 'P,X,40,0,0'   '$T*54' → 'T'
    """
    text = text.strip()
    if text.startswith("$"):
        text = text[1:].partition("*")[0]
    parts = [p for p in _SPLIT.split(text) if p]
    if not parts:
        raise ValueError("boş komut")
    cmd = parts[0].upper()
    args = parts[1:]

    def nums(vals, n):
        if len(vals) != n:
            raise ValueError(f"{cmd} için {n} sayı gerekli")
        for v in vals:
            try:
                float(v)
            except ValueError:
                raise ValueError(f"sayı değil: {v}") from None
        return vals

    if cmd in ("T", "H", "S", "N"):
        if args:
            raise ValueError(f"{cmd} parametre almaz")
    elif cmd == "A":
        args = nums(args, 2)
    elif cmd == "E":
        args = nums(args, 2)
    elif cmd == "P":
        if not args or args[0].upper() not in ("X", "Y", "D"):
            raise ValueError("P X|Y|D [kp ki kd]")
        axis = args[0].upper()
        rest = args[1:]
        if axis == "D" and rest:
            raise ValueError("P D parametre almaz")
        if rest:
            rest = nums(rest, 3)
        args = [axis, *rest]
    else:
        raise ValueError(f"bilinmeyen komut: {cmd} (T, H, S, N, A, E, P)")
    return ",".join([cmd, *args])
