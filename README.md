# IBVS TrackBot — PC Komuta Kontrol Arayüzü

<img src="assets/icon.png" width="72" align="right" alt="simge">

Görüntü işleme dersi proje ödevi: **IBVS (Image-Based Visual Servoing, görüntü tabanlı görsel servo kontrol)** ile çalışan, 2 eksenli (pan / tilt) bir kamera bileğinin hedef takibi.

Bu depo sistemin **PC tarafıdır**. ESP32-CAM'in gönderdiği canlı görüntüde hedefi bulur, hedefin görüntü merkezinden ne kadar saptığını hesaplar ve bu hatayı seri port üzerinden ESP'ye gönderir. ESP bu hatayla kendi PID kontrolcüsünü çalıştırıp servoları sürer ve kamera hedefi ortalayacak şekilde döner. Kullanıcı tüm sistemi askeri komuta ekranı tarzında, tam ekran bir arayüzden izler ve yönetir.

Şu an takip edilebilen hedefler: **yüz** ve **el**. İkisi de MediaPipe ile, eğitim gerektirmeden çalışır.

---

## İçindekiler

- [Sistem nasıl çalışır](#sistem-nasıl-çalışır)
- [Özellikler](#özellikler)
- [Kurulum](#kurulum)
- [Çalıştırma](#çalıştırma)
- [Kullanım](#kullanım)
- [Proje yapısı](#proje-yapısı)
- [Yeni hedef türü eklemek](#yeni-hedef-türü-eklemek)
- [Bilinen sınırlar](#bilinen-sınırlar)
- [Kullanılan kütüphaneler ve lisanslar](#kullanılan-kütüphaneler-ve-lisanslar)

---

## Sistem nasıl çalışır

```
 ┌──────────────────── PC (bu depo) ────────────────────┐   Wi-Fi: MJPEG    ┌──────── ESP32-CAM ────────┐
 │  stream thread  ◄────────────────────────────────────┼───────────────────┼── OV2640 kamera            │
 │       │ en son kare                                  │   HTTP /status    │                           │
 │       ▼                                              │ ◄─────────────────┼── durum JSON'u            │
 │  kontrol döngüsü thread'i                            │                   │                           │
 │   tespit (yüz / el) → hedef kilidi → (ex, ey)        │                   │                           │
 │       │ $E,ex,ey  /  $N                              │      UART         │                           │
 │       └──────────────────────────────────────────────┼──────────────────►│ PID (ESP'de) → 2× servo   │
 │  seri port thread'i  ◄── $ST, $OK, $ERR, $PV, log ───┼───────────────────┼──                         │
 │                                                      │                   └───────────────────────────┘
 │  arayüz (PySide6): sadece son durumu gösterir        │
 └──────────────────────────────────────────────────────┘
```

**Görev dağılımı**

| Taraf | Görevi |
|---|---|
| **ESP32-CAM** (ayrı depo) | Görüntüyü Wi-Fi üzerinden MJPEG olarak yayınlar. UART'tan gelen hatayla PID'i çalıştırır ve servoları sürer. |
| **PC** (bu depo) | Hedefi bulur ve normalize hatayı gönderir. Servo açısı hesaplamaz. |

**Normalize hata.** Hedefin görüntüdeki merkezi `(cx, cy)`, karenin boyutu `W × H` ise:

```
ex = (cx − W/2) / (W/2)      −1 = en sol,  0 = merkez,  +1 = en sağ
ey = (cy − H/2) / (H/2)      −1 = en üst,  0 = merkez,  +1 = en alt
```

**Kontrol döngüsü kuralları**

- Her yeni karede **tam olarak bir** mesaj gider: hedef görüldüyse `$E,ex,ey`, görülmediyse `$N`.
- Mesaj tespitten hemen sonra gönderilir. ESP'nin beklediği en düşük hız yaklaşık 7 Hz, tercihen 15 Hz ve üstü. Sistem kamera kare hızında, yani yaklaşık 15–18 Hz'de gönderir.
- Stream okuma, tespit ve seri port ayrı thread'lerde çalışır. Arayüz bu thread'lerden yalnızca son durumu okur, böylece arayüz yavaşlasa bile kontrol döngüsü aksamaz.

Haberleşmenin tüm ayrıntıları (adresler, mesaj formatı, checksum, hata bitleri, ESP'nin davranışı) [PC_INTERFACE.md](PC_INTERFACE.md) dosyasında.

---

## Özellikler

### Ana ekran (1920×1080, tam ekran)

- **Başlık:**
  - ESP adresi ve COM portu için bağlan / kes kontrolleri.
  - Stream, seri port ve ESP modu göstergeleri.
  - **YÜZ | EL** model seçici, **PID** sayfası tuşu, **⚙ Seçenekler** tuşu.
- **Canlı görüntü:** görüntünün üstüne şunlar çizilir:
  - merkez nişangahı,
  - bulunan bütün hedefler (ince çerçeve), kilitli hedef (belirgin köşe çerçevesi),
  - el seçiliyse eklem noktaları,
  - merkezden hedefe hata vektörü ve sayısal `ex` / `ey`,
  - "HEDEF YOK", "SİNYAL YOK", "TAKİP AKTİF" gibi durumlar.
- **Cihaz bilgileri:**
  - ESP'nin gönderdiği `$ST` mesajından: mod, pan ve tilt açıları.
  - `/status` adresinden: stream FPS, çözünürlük, IP, RSSI, boş bellek, çalışma süresi.
  - PC tarafından: alınan FPS, tespit süresi (ms), `$E` gönderim hızı (Hz), etkin model.
- **Hata bitleri:** 7 hata bitinin her biri ayrı göstergede. Durum renge ek olarak simge ve metinle de belirtilir.
- **Komutlar:**
  - **TAKİP BAŞLAT / DURDUR:** başlatınca `$T` gider ve `$E` / `$N` akışı başlar. Durdurunca akış kesilir ve `$H` gider.
  - Hızlı komut tuşları: TRACK, HOME, DURUM.
  - Manuel açı girişi: pan ve tilt açısını yazıp GİT.
- **Log akışı:**
  - ESP log satırları ile protokol mesajları farklı renklerde akar.
  - Komut satırından komut yazılabilir; ↑ ve ↓ tuşları önceki komutları getirir.
  - Saniyede onlarca `$E` mesajı log'u boğmasın diye bunları gizleme / gösterme seçeneği var.

### PID ayar sayfası

- Pan (X) ve tilt (Y) için Kp, Ki, Kd girişleri.
  - Sayfa açılınca mevcut değerler ESP'den okunur.
  - **UYGULA**'ya basınca değer ESP'ye gönderilir, ESP onaylayınca geri okunarak doğrulanır. ESP değeri kendi flash'ına kaydeder.
  - **Varsayılanlara dön** tuşu.
  - ESP'nin cevabı ekranda gösterilir: UYGULANDI, REDDEDİLDİ (sebebiyle) ya da CEVAP GELMEDİ.
- Ayarın etkisini görmek için:
  - küçük bir canlı görüntü,
  - son 10 saniyenin `ex` / `ey` grafiği (ölü bölge çizgisiyle) ve pan / tilt grafiği.

### Seçenekler (erişilebilirlik)

- Arayüz / yazı ölçeği: %100, %125, %150.
- Yüksek kontrast modu.
- Renk körlüğüne uygun palet (Okabe-Ito renkleri).
- Log yazı boyutu.
- Ayarlar `settings.json` dosyasında saklanır ve uygulama yeniden açıldığında korunur.

### Güvenlik ve dayanıklılık

- Uygulama kapanırken ESP'ye `$H` gönderilir (kamera başlangıç konumuna döner) ve seri port düzgünce kapatılır.
- Seri port DTR/RTS kapalı açılır. Bazı kartlarda bu hatlar açık kalırsa kart resetlenir.
- Stream koparsa kendiliğinden yeniden bağlanır.
- Seri port koparsa takip durur ve arayüzde gösterilir.

---

## Kurulum

**Gereksinimler**
- Windows 11 (geliştirme ve test ortamı)
- Python 3.13
- USB-TTL dönüştürücü
- Aynı ağda çalışan ESP32-CAM firmware'i

```powershell
git clone https://github.com/BekirBeratKurt/IBVS-Tracking-UI.git
cd IBVS-Tracking-UI
python -m venv .venv

# PyTorch (NVIDIA GPU varsa CUDA sürümü; yoksa bu satırı atlayın, CPU sürümü kurulur)
.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126

.venv\Scripts\python -m pip install -r requirements.txt
```

- Yüz ve el takibi **CPU'da** çalışır, GPU gerekmez.
- PyTorch ve Ultralytics yalnızca YOLO tabanlı denemeler için ([tools/test_model_a.py](tools/test_model_a.py)) ve ileride eğitilebilecek bir model için gerekir.
- MediaPipe model dosyaları depoda tutulmaz. İlk kullanımda kendiliğinden `models/` klasörüne iner: yüz modeli yaklaşık 230 KB, el modeli yaklaşık 7,8 MB.

---

## Çalıştırma

**Masaüstü kısayolu (önerilen)** — kısayolu bir kez oluşturmak yeterli, sonra masaüstündeki **IBVS TrackBot** simgesine çift tıklanır:

```powershell
powershell -ExecutionPolicy Bypass -File tools\create_shortcut.ps1
```

- Kısayol uygulamayı konsol penceresi açmadan başlatır.
- Hatalar `logs/app.log` dosyasına yazılır; uygulama açılmazsa önce bu dosyaya bakın.
- Proje klasörü taşınırsa kısayolu bu komutla yeniden oluşturun.

**Komut satırı**

```powershell
.venv\Scripts\python -m app.main             # tam ekran
.venv\Scripts\python -m app.main --windowed  # pencere içinde (geliştirme için)
```

| Kısayol tuşu | İşlev |
|---|---|
| `F11` | Tam ekranı aç / kapat |
| `Ctrl+Q` | Çıkış (önce ESP'ye `$H` gönderilir) |

---

## Kullanım

1. **Bağlan.**
   - ESP adresini yazıp (`trackbot.local` ya da IP) **BAĞLAN**'a bas. Görüntü gelir.
   - COM portunu seçip **BAĞLAN**'a bas. Saniyede bir `$ST` mesajı gelmeye başlar.
   - Stream aynı anda tek istemciye açıktır: tarayıcıdaki test sayfası kapalı olmalı.
   - Seri port aynı anda tek programa açıktır: `idf.py monitor` kapalı olmalı.
2. **Hedefi seç:** **YÜZ** ya da **EL**. Takip kapalıyken de tespit çalışır; kutuları görürsün ama ESP'ye hiçbir şey gönderilmez.
3. **TAKİP BAŞLAT.** Kamera hedefi ortalamaya başlar.
   - Kadrajda birden fazla hedef varsa ilk kilit en yüksek güvenle bulunan hedefe atılır. Sonra her karede bir önceki konuma en yakın hedef seçilir.
   - Hedef kaybolursa kilit 0,5 saniye hatırlanır; bu sürede kamera olduğu yerde bekler.
4. **Takip yavaş ya da salınımlıysa PID sayfasından ayarla.** Önerilen sıra:
   1. Ki = Kd = 0 iken Kp'yi hafif salınım başlayana kadar artır, sonra yaklaşık %20 geri al.
   2. Hâlâ hedefi geçip salınıyorsa Kd'yi azar azar artır.
   3. Hız tabanlı modda Ki genellikle gerekmez.

**Komut satırı komutları** (checksum kendiliğinden eklenir):

| Yazılan | Gönderilen | Anlamı |
|---|---|---|
| `T` | `$T` | Takip moduna geç |
| `H` | `$H` | Başlangıç konumu (90° / 90°) |
| `S` | `$S` | Durum iste (`$ST`) |
| `A 45 120` | `$A,45,120` | Manuel açı: pan, tilt (derece) |
| `P X` / `P Y` | `$P,X` | Eksenin PID kazançlarını sor |
| `P X 40 0 0` | `$P,X,40,0,0` | Kazançları ayarla: kp, ki, kd |
| `P D` | `$P,D` | Firmware varsayılan kazançlarına dön |

`A` ve `H` komutları ESP'de takibi durdurduğu için PC tarafındaki `$E` gönderimini de durdurur.

---

## Proje yapısı

```
app/
├── main.py              Giriş noktası (simge, konsolsuz çalışmada log, tam ekran)
├── core/                Arayüzden bağımsız çekirdek
│   ├── protocol.py      UART protokolü: checksum, mesaj oluşturma ve ayrıştırma, komut çevirme
│   ├── stream.py        MJPEG okuyucu: en son kare, yeniden bağlanma, FPS ölçümü
│   ├── serial_link.py   Seri port: DTR/RTS kapalı açılış, okuma thread'i, kilitli yazma
│   ├── status_poller.py /status adresini saniyede bir sorgular
│   ├── control_loop.py  Kare → tespit → hedef kilidi → $E / $N
│   ├── target_lock.py   Hedef kilidi (kadrajdaki hedefler arasında atlamayı önler)
│   └── settings.py      settings.json (bağlantı ve seçenek ayarları)
├── detect/              Değiştirilebilir tespit modülleri
│   ├── base.py          Ortak arayüz: Detector.detect(kare) → [Detection]
│   ├── registry.py      Model seçici tuşu → dedektör eşlemesi
│   ├── mp_face.py       MediaPipe yüz tespiti (BlazeFace)
│   ├── mp_hand.py       MediaPipe el tespiti (21 eklem, takip noktası avuç merkezi)
│   └── yolo.py          YOLO dedektörü (ileride eğitilecek bir model için hazır)
└── ui/                  PySide6 arayüzü
    ├── main_window.py   Ana ekran, bağlantılar, komutlar, log
    ├── pid_page.py      PID ayar sayfası ve grafikler
    ├── options_dialog.py Seçenekler paneli
    ├── widgets.py       Panel, gösterge, video ve HUD bileşenleri
    └── theme.py         Renk paletleri ve stil sayfası
tools/
├── create_shortcut.ps1  Masaüstü kısayolunu oluşturur
├── make_icon.py         assets/icon.ico simgesini üretir
└── test_model_a.py      Arayüzsüz model deneme aracı (görsel ya da stream üzerinde)
```

**Belgeler**

| Dosya | İçerik |
|---|---|
| [UIPLAN.md](UIPLAN.md) | Projenin istekleri ve çalışma kuralları |
| [PC_INTERFACE.md](PC_INTERFACE.md) | ESP ile haberleşme sözleşmesi |
| [PLAN.md](PLAN.md) | Alınan kararlar ve aşamaların ayrıntılı kaydı |

---

## Yeni hedef türü eklemek

Arayüz ve kontrol döngüsü değişmeden yeni bir tespit yöntemi eklenebilir. Örneğin renk eşikleme, daire tespiti ya da eğitilmiş bir YOLO modeli:

1. `app/detect/` altında `Detector` sınıfından türeyen yeni bir sınıf yaz.
   - `load()`: modeli yükler.
   - `detect(kare)`: kutu listesi döndürür. İstersen her kutuya bir takip noktası (`center`) ve çizilecek noktalar (`points`) verebilirsin.
2. [app/detect/registry.py](app/detect/registry.py) içinde bu sınıfı bir tuşa bağla.

Eğitilmiş bir YOLO modeli için hazır sınıf var:

```python
from .yolo import YoloDetector
YoloDetector("UÇAK (YOLO)", MODELS_DIR / "airplane_c.pt")
```

---

## Bilinen sınırlar

- **Mesafe:** yüz ve el modelleri kameraya yakın hedefler içindir (yaklaşık 1,5–2 m'ye kadar). Uzakta küçük kalan hedef bulunamaz ve kamera olduğu yerde bekler.
- **Profil açısı:** el yandan (bıçak gibi), yüz profilden görülünce kaybolabilir.
- **Hedef kilidi:** "aynı hedef" sayılan mesafe görüntünün yaklaşık dörtte biri. Kilitli hedef bir an kaybolursa ve hemen yanında başka bir hedef varsa, kilit ona geçebilir.
- **Ölçek:** %150 arayüz ölçeğinde 1080p ekranda sol paneldeki satırlar sıkışıyor. %125 önerilir.
- **Firmware hız sınırı:** ESP'nin hız tavanı 75 °/s ve PID çıktısı bu tavanla sınırlanır. Kp belirli bir değerin üzerine çıkınca takip daha fazla hızlanmaz; bu tavan firmware'den değiştirilir.
- **Test platformu:** yalnızca Windows 11'de test edildi.

---

## Kullanılan kütüphaneler ve lisanslar

Projede ücretli ya da ticari lisanslı bir ürün kullanılmadı.

| Kütüphane | Kullanım | Lisans |
|---|---|---|
| PySide6 (Qt) | Arayüz | LGPL-3.0 |
| pyqtgraph | PID grafikleri | MIT |
| OpenCV | Stream okuma, görüntü işleme | Apache-2.0 |
| MediaPipe (+ BlazeFace, HandLandmarker modelleri) | Yüz ve el tespiti | Apache-2.0 |
| pyserial | Seri port | BSD-3-Clause |
| requests | `/status` sorgusu | Apache-2.0 |
| Ultralytics YOLO, PyTorch | Model denemeleri ([tools/test_model_a.py](tools/test_model_a.py)), ileride eğitilecek model | AGPL-3.0, BSD-3-Clause |
