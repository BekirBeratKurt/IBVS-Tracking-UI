"""Model A hızlı testi: COCO ön-eğitimli YOLO ile oyuncak uçak tespiti (arayüzsüz).

Servolara komut GÖNDERMEZ, sadece gözlem içindir.

Kullanım:
  python tools/test_model_a.py image samples/dummies.jpeg
  python tools/test_model_a.py stream http://trackbot.local:81/stream
  python tools/test_model_a.py stream 0          # PC webcam ile deneme

Seçenekler:
  --model yolo11n.pt   (yolo11s.pt, yolo11m.pt, yolov8s-worldv2.pt, yolov8l-worldv2.pt)
  --conf 0.25          güven eşiği
  --all                tüm COCO sınıflarını göster (uçak başka bir şey sanılıyor mu?)

Stream kipinde tuşlar: q = çık, s = kareyi outputs/ altına kaydet
"""
import argparse
import shutil
import threading
import time
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO, YOLOWorld

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
OUTPUTS = ROOT / "outputs"
COCO_AIRPLANE = 4
DEVICE = 0 if torch.cuda.is_available() else "cpu"


WORLD_PROMPTS = ["toy fighter jet", "airplane", "jet"]


def load_model(name: str):
    MODELS.mkdir(exist_ok=True)
    path = MODELS / name
    cls = YOLOWorld if "world" in name else YOLO
    if not path.exists():
        cls(name)  # ultralytics çalışma dizinine indirir
        shutil.move(name, path)
    model = cls(str(path))
    if cls is YOLOWorld:
        model.set_classes(WORLD_PROMPTS)
    return model


def detect(model, frame, conf: float, all_classes: bool):
    """Tek kare tespit. (kutular, süre_ms) döner. Kutu: (x1,y1,x2,y2,güven,sınıf_adı)."""
    is_world = isinstance(model, YOLOWorld)
    classes = None if (all_classes or is_world) else [COCO_AIRPLANE]
    t0 = time.perf_counter()
    res = model.predict(frame, conf=conf, classes=classes, device=DEVICE, verbose=False)[0]
    ms = (time.perf_counter() - t0) * 1000
    boxes = []
    for b in res.boxes:
        x1, y1, x2, y2 = map(int, b.xyxy[0].tolist())
        boxes.append((x1, y1, x2, y2, float(b.conf), res.names[int(b.cls)]))
    return boxes, ms


def draw(frame, boxes, ms):
    h, w = frame.shape[:2]
    cv2.drawMarker(frame, (w // 2, h // 2), (200, 200, 200), cv2.MARKER_CROSS, 30, 1)
    for x1, y1, x2, y2, c, name in boxes:
        color = (0, 255, 0) if name in ("airplane", *WORLD_PROMPTS) else (0, 165, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"{name} {c:.2f}", (x1, max(15, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    cv2.putText(frame, f"{ms:5.1f} ms  {w}x{h}  hedef: {len(boxes)}", (8, 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)


class LatestFrame:
    """Stream'i ayrı thread'de okur, sadece en son kareyi tutar (PC_INTERFACE §1.2)."""

    def __init__(self, src):
        self.cap = cv2.VideoCapture(src)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.frame, self.seq = None, 0
        self.lock, self.running = threading.Lock(), True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame, self.seq = f, self.seq + 1
            else:
                time.sleep(0.01)

    def get(self):
        with self.lock:
            return self.seq, (None if self.frame is None else self.frame.copy())

    def stop(self):
        self.running = False
        self.cap.release()


def run_image(model, path, conf, all_classes):
    frame = cv2.imread(path)
    if frame is None:
        raise SystemExit(f"Görsel açılamadı: {path}")
    detect(model, frame, conf, all_classes)  # ısınma (ilk çağrı yavaştır)
    boxes, ms = detect(model, frame, conf, all_classes)
    for b in boxes:
        print(f"  {b[5]:10s} güven={b[4]:.2f} kutu={b[:4]}")
    print(f"{len(boxes)} tespit, {ms:.1f} ms")
    draw(frame, boxes, ms)
    OUTPUTS.mkdir(exist_ok=True)
    out = OUTPUTS / f"{Path(path).stem}_{Path(model.ckpt_path).stem}.jpg"
    cv2.imwrite(str(out), frame)
    print(f"Kaydedildi: {out}")


def run_stream(model, src, conf, all_classes):
    src = int(src) if src.isdigit() else src
    stream = LatestFrame(src)
    last_seq, n, t_start, ms_sum, hits = -1, 0, time.perf_counter(), 0.0, 0
    try:
        while True:
            seq, frame = stream.get()
            if frame is None or seq == last_seq:
                time.sleep(0.002)
                continue
            last_seq = seq
            boxes, ms = detect(model, frame, conf, all_classes)
            n, ms_sum, hits = n + 1, ms_sum + ms, hits + bool(boxes)
            draw(frame, boxes, ms)
            cv2.imshow("Model A test", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                OUTPUTS.mkdir(exist_ok=True)
                p = OUTPUTS / f"stream_{int(time.time() * 1000)}.jpg"
                cv2.imwrite(str(p), frame)
                print(f"Kaydedildi: {p}")
    finally:
        stream.stop()
        cv2.destroyAllWindows()
        if n:
            dt = time.perf_counter() - t_start
            print(f"{n} kare, işlenen {n / dt:.1f} Hz, ort. tespit {ms_sum / n:.1f} ms, "
                  f"hedef bulunan kare %{100 * hits / n:.0f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["image", "stream"])
    ap.add_argument("source")
    ap.add_argument("--model", default="yolo11n.pt")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    model = load_model(a.model)
    dev = torch.cuda.get_device_name(0) if DEVICE == 0 else "CPU"
    print(f"Model: {a.model}  cihaz: {dev}")
    if a.mode == "image":
        run_image(model, a.source, a.conf, a.all)
    else:
        run_stream(model, a.source, a.conf, a.all)


if __name__ == "__main__":
    main()
