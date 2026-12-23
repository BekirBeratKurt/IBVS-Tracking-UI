# PLAN — IBVS TrackBot PC Tarafı

> Kararlar ve aşamalar. Bağlam: `UIPLAN.md` (istekler) ve `PC_INTERFACE.md` (ESP sözleşmesi).
> Her aşama sonunda kullanıcı onayı alınır.

## Kararlar

| # | Tarih | Karar |
|---|---|---|
| K1 | 2026-12-23 | Hedef: elde taşınan **oyuncak savaş uçakları** (`samples/dummies.jpeg`: 4 adet, yeşil / beyaz / mavi / siyah, yassı 3D baskı F-22/F-35 tipi). |
| K2 | 2026-12-23 | **Tek sınıf**: `airplane`. Tip ayrımı yok. |
| K3 | 2026-12-23 | Sıra: önce **Model A** (hazır COCO YOLO, `airplane` sınıfı, eğitim yok), sonra **Model C** (kendi veri setiyle ince ayar). |
| K4 | 2026-12-23 | Model C eğitimi **Google Colab**'da yapılacak. Ağırlıklar PC'ye indirilip `models/` altına konacak (git'e girmez). |
| K5 | 2026-12-23 | Arayüzde **A ↔ C model geçiş tuşu** olacak. Tespit modülü değiştirilebilir yapıda olacak, arayüz ve haberleşme koduna dokunulmadan model değişecek. |
| K6 | 2026-12-23 | **Ücretli / ticari lisanslı ürün yok.** Sadece ücretsiz araçlar: Ultralytics (AGPL, ders projesi için ücretsiz), OpenCV, PyTorch, Colab ücretsiz katman, CVAT / Label Studio. |
| K8 | 2026-12-23 | A ↔ C yapısı korunuyor. **Sıra: önce arayüz, model eğitimi (C) en son.** Kullanıcı A modellerini önce kendisi deneyecek (`tools/test_model_a.py`, arayüzde de A seçili çalışacak). |
| K9 | 2026-12-23 | **Model A = MediaPipe yüz tespiti (test amaçlı), COCO kaldırıldı.** BlazeFace short-range (`models/blaze_face_short_range.tflite`, Apache-2.0, CPU, ~2–4 ms), güven eşiği 0.6. Kayıt: `app/detect/registry.py`. |
| K10 | 2026-12-23 | **Model C eğitimi yapılmıyor; C = MediaPipe el tespiti** (HandLandmarker, `models/hand_landmarker.task`, Apache-2.0, CPU ~18 ms). Takip noktası avuç merkezi (bilek + 4 parmak kökü). IMAGE kipi (VIDEO kipi aynı karede eli bir bulup bir kaçırdı). Eşik 0.3 (0.5'te JPEG gürültüsüyle 10/30 kare; 0.3'te 30/30, yüz/uçak görsellerinde yanlış el yok). YOLO kodu (`yolo.py`) ileride gerekirse diye duruyor. |
| K7 | 2026-12-23 | Donanım: **RTX 3060 Laptop (6 GB)**, Python 3.13, PyTorch 2.14 + CUDA 12.6. Çıkarım PC GPU'sunda, eğitim Colab'da. |

## Aşama 1 sonuçları — Model A (2026-12-23)

`samples/dummies.jpeg` üzerinde (`tools/test_model_a.py`):

| Model | `airplane` en yüksek güven | Ne sandı |
|---|---|---|
| YOLO11n / s / m (COCO) | **0.000** (4 uçağın hiçbiri) | bıçak, makas, şemsiye, kuş, yemek masası |
| YOLO-World v2 s / l (açık sözlük: "toy fighter jet", "jet"…) | ≤ 0.006 | konum kabaca doğru ama güven kullanılamayacak kadar düşük |

**Sonuç:** Eğitimsiz modeller bu oyuncakları tanımıyor. COCO'daki uçaklar gerçek uçakların yandan / gökyüzünde çekilmiş fotoğrafları; üstten görünen yassı 3D baskı silüete benzemiyor. **Model C (ince ayar) zorunlu.** Otomatik etiketleme de YOLO-World ile yapılamaz.

## Tespit tasarımı (taslak)

- Ortak arayüz: `Detector.detect(frame) -> list[Detection]` (kutu, güven, merkez).
- `registry.py`: düğme anahtarı → dedektör. Yeni hedef türü = bir satır.
- A: `mp_face.MediaPipeFaceDetector` (yüz, test). C: `yolo.YoloDetector` (`models/airplane_c.pt`, Colab'da eğitilecek).
- Model geçişi çalışırken yapılabilir; tespit thread'i bir sonraki karede yeni modele geçer. C ağırlığı yoksa tuş pasif görünür.
- Tespitin üstünde **hedef kilidi**: önceki hedefe en yakın kutuyu seç, kısa kayıplarda birkaç kare tolerans. İlk kilit: en yüksek güvenli tespit.
- Kare başına tespit süresi ölçülüp arayüzde gösterilecek (hedef: ≥ 15 Hz döngü).

## Bilinen riskler

- Uçak kenardan görülünce silüet kayboluyor → `$N` beklenen davranış.
- Siyah uçak koyu zeminde düşük kontrastlı.
- El ile kapanma, hareket bulanıklığı, değişken arka plan → C veri setinde elde tutulan çekimler ağırlıklı olmalı, negatif (uçaksız) kareler de eklenmeli.

## Aşamalar

- [x] **Aşama 1 — Model A hızlı testi (arayüzsüz):** `.venv`, `.gitignore`, `requirements.txt`, `tools/test_model_a.py`. Sonuç: A yetersiz (yukarıda). Stream kipi hazır, ESP ile henüz denenmedi.
- [x] Aşama 2 — Arayüz kütüphanesi: **PySide6** (LGPL) + grafikler için `pyqtgraph` (MIT). Kullanıcı onayladı.
- [x] Aşama 3 — Ana pencere iskeleti (`app/`): tam ekran, bordo tema, başlık (stream / seri / mod durumu, A↔C model seçici, PID, seçenekler, saat), cihaz bilgileri, canlı görüntü (HUD: köşe çerçeveleri, nişangah, ex/ey, "SİNYAL YOK"), hata bitleri, log + komut satırı + "$E göster" seçeneği. Veri bağlantısı yok. Çalıştırma: `.venv\Scripts\python -m app.main` (F11 tam ekran, Ctrl+Q çıkış). → **Kullanıcı yerleşimi onayladı (2026-12-23).**
- [x] Aşama 4 — Bağlantılar (`app/core/`): `protocol.py` (checksum, build, parse, komut çevirme), `stream.py` (en son kare, yeniden bağlanma, FPS), `serial_link.py` (DTR/RTS kapalı, okuma thread'i, kilitli yazma, olay kuyruğu), `status_poller.py` (/status 1 Hz), `settings.py` (`settings.json`). Başlıkta bağlantı kontrolleri (karar: seçenek **a**): ESP adresi + BAĞLAN/KES, COM portu + TARA + BAĞLAN/KES. Kapanışta `$H`. Sahte ESP sunucusu (stream + /status) ve enjekte edilmiş seri mesajlarla denendi. **Kullanıcı gerçek cihazla test etti: başarılı (2026-12-23).**
- [x] Aşama 5 — `app/detect/` (`base.py` ortak arayüz, `yolo.py` A: `models/yolo11n.pt` sınıf 4 / C: `models/airplane_c.pt`), `app/core/control_loop.py` (ayrı thread: kare → tespit → kilit → `$E`/`$N`, takip kapalıyken sadece tespit), `app/core/target_lock.py`. Kararlar: **ilk kilit en yüksek güvenli tespit**, sonra en yakın (0,5 s hafıza); **TAKİP BAŞLAT/DURDUR** (`$T` + akış / akış durur + `$H`); **hızlı komutlar** (TRACK, HOME, DURUM, PAN/TILT + GİT) KOMUTLAR panelinde. `$A`/`$H` PC takibini de durdurur. HUD: tüm kutular, kilitli hedef, hata vektörü, ex/ey, HEDEF YOK / MODEL YÜKLENİYOR, TAKİP AKTİF/KAPALI. Sahte ESP + sahte seri port ile denendi: A modeli GPU'da ~16 ms, `$E` ≈ kare hızı, ex/ey doğru, kapanışta `$H`. **Gerçek cihazla henüz denenmedi.**
- [x] Aşama 5b — A modeli COCO yerine **MediaPipe yüz tespiti** (K9). `mediapipe==1.5.0` kuruldu (yanında `opencv-contrib-python` geldi, OpenCV sorunsuz). Sahte ESP ile denendi: yüz tespiti ~3,6 ms, kutu koordinatları doğru. **Gerçek cihazla henüz denenmedi.**
- [x] Aşama 5b sonucu: kullanıcı gerçek cihazla yüz takibini denedi, **çalışıyor ama takip yavaş** → PID ayarı (2026-12-23).
- [x] Aşama 6 — **PID Settings sayfası** (`app/ui/pid_page.py`): başlıktaki PID tuşu ana sayfa ↔ PID sayfası (başlık ve log iki sayfada da görünür). X/Y için kp/ki/kd (0–1000, ondalık nokta), OKU (`$P,X`) / UYGULA (`$P,X,kp,ki,kd` → `$OK,P` sonrası geri okuyup doğrular) / TÜMÜNÜ OKU / VARSAYILANLARA DÖN (`$P,D`, onaylı). Cevap göstergesi (UYGULANDI / REDDEDİLDİ + sebep / CEVAP GELMEDİ 2 s). Birim açıklaması. Küçük canlı görüntü + pyqtgraph: ex/ey (her kare, ±0.03 ölü bölge çizgisi) ve pan/tilt ($ST, 1 Hz), son 10 s. Sayfada eş TAKİP tuşu. Sahte ESP cevaplarıyla denendi. **Gerçek cihazla henüz denenmedi.**
- [x] Aşama 6 sonucu: kullanıcı PID sayfasını onayladı (2026-12-23).
- [x] Aşama 7 — **Seçenekler paneli** (`app/ui/options_dialog.py`, ⚙ tuşu): arayüz/yazı ölçeği %100 / %125 / %150 (>%100'de bağlantı kontrolleri başlığın 2. satırına iner), yüksek kontrast, renk körü paleti (Okabe-Ito: OK mavi, uyarı sarı, hata turuncu-kızıl; simge+metin her zaman var), log yazı boyutu 8–18 pt. Anında uygulanır, `settings.json`'a kaydedilir. `theme.apply()` ile tema canlı yeniden üretilir. "Animasyonları azalt" eklenmedi: arayüzde animasyon / yanıp sönme yok. Bilinen sınır: %150'de 1080p ekranda sol paneldeki satırlar sıkışıyor. Sahte ESP ile denendi.
- [x] Aşama 8 — **C = el tespiti** (K10): `app/detect/mp_hand.py`, `Detection`'a takip noktası (`center`) ve çizim noktaları (`points`) eklendi, HUD eklem noktalarını çiziyor. Sahte ESP ile denendi: 76/76 karede `$E`, ~18 ms. **Kullanıcı gerçek cihazla denedi: el takibi düzgün (2026-12-23).** Model tuşlarından A/C önekleri kaldırıldı: `YÜZ | EL`.
- [x] Aşama 9 — **Masaüstü kısayolu**: `tools/create_shortcut.ps1` (masaüstüne `IBVS TrackBot.lnk`, `.venv\Scripts\pythonw.exe -m app.main`, konsolsuz), `tools/make_icon.py` → `assets/icon.ico` (bordo nişangah). `app/main.py`: pythonw'da çıktı/hata `logs/app.log`'a, pencere simgesi, görev çubuğu kimliği (`IBVS.TrackBot`). Kısayolla açılış denendi: çalışıyor, log temiz.
- [ ] ~~Aşama C — uçak modeli eğitimi~~ → kullanıcı kararıyla iptal (K10). Gerekirse: veri toplama (`/capture`), etiketleme, Colab, `yolo.YoloDetector`.

## Açık sorular

- (şu an yok)
