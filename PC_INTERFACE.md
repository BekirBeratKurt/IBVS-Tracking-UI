# ESP-IBVS-TrackBot — PC Tarafı Arayüz Sözleşmesi

Bu dosya, PC tarafındaki kontrol arayüzünün (Python / OpenCV / model) ESP32-CAM firmware'i hakkında bilmesi gereken her şeyi tek yerde toplar. PC tarafı firmware deposunun içini bilmeden, sadece bu dosyaya bakarak yazılabilmelidir.

- Firmware: ESP-IDF v5.4.2, AI-Thinker ESP32-CAM (OV2640) + 2× SG90 servo (pan / tilt)
- PC ↔ ESP iki ayrı kanaldan haberleşir:
  - **Wi-Fi (HTTP):** sadece görüntü (MJPEG stream) ve durum bilgisi
  - **UART (USB-TTL):** hata verisi, komutlar ve durum mesajları
- **PID kontrolcü ESP'de çalışır.** PC sadece görüntüdeki hedefin normalize hatasını gönderir; servo açısı hesaplamaz.

```
 ┌──────────── PC ─────────────┐   Wi-Fi: MJPEG    ┌──────── ESP32-CAM ────────┐
 │ cv2.VideoCapture(stream) ◄──┼───────────────────┼── kamera                  │
 │ hedef tespiti → (ex, ey)    │                   │                           │
 │ pyserial  $E,ex,ey ─────────┼──── UART ────────►│ uart_comm → tracker (PID) │
 │           ◄── $ST, $OK ...  │                   │            → servolar     │
 └─────────────────────────────┘                   └───────────────────────────┘
```

---

## 1. Görüntü (HTTP)

### Adresler
Cihaz mDNS ile `trackbot.local` adını yayınlar (hostname firmware'de `CONFIG_WIFI_HOSTNAME`). mDNS çalışmayan ağlarda ESP'nin açılış log'unda yazan IP adresi kullanılır.

| Adres | Port | İçerik |
|---|---|---|
| `http://trackbot.local:81/stream` | 81 | **MJPEG stream** (`multipart/x-mixed-replace`), takip için kullanılacak olan bu |
| `http://trackbot.local/capture` | 80 | Tek JPEG kare (debug / veri seti toplama) |
| `http://trackbot.local/status` | 80 | Durum JSON'u (aşağıda) |
| `http://trackbot.local/` | 80 | Tarayıcıda stream + durum gösteren test sayfası |

### Önemli kısıtlar
- **Stream aynı anda tek istemciye hizmet verir.** Tarayıcıda stream açıkken OpenCV bağlanamaz ya da bekler; test sayfasını kapatıp öyle bağlanın.
- Stream ve kontrol ayrı portlarda olduğu için stream açıkken `/status` ve `/capture` cevap vermeye devam eder.
- Kamera her zaman **en güncel kareyi** verir (`CAMERA_GRAB_LATEST`). Gecikmeyi PC tarafında da biriktirmemek gerekir (§1.2).
- Bir istemci `/stream`'e bağlıyken ESP üzerindeki beyaz LED (GPIO4) yanar.
- Bazı Windows ağlarında `.local` çözümlemesi yavaş olabilir. Bağlantı gecikirse IP adresini kullanın.

### Kare boyutu
- Çözünürlük firmware'de Kconfig'den seçilir (QQVGA 160×120, QVGA 320×240, HVGA 480×320, VGA 640×480, SVGA 800×600). Şu anki ayar **SVGA 800×600**.
- **PC kodu çözünürlüğü sabit yazmamalı**, her karede `frame.shape` ile almalı. Normalize hata çözünürlükten bağımsızdır (§2.3).
- Görüntü firmware'de çevrilmez ya da aynalanmaz (`CAMERA_VFLIP` / `CAMERA_HMIRROR` kapalı). PC ekranda göstermek için görüntüyü çevirirse, hatayı **çevrilmemiş** görüntü üzerinden hesaplamalı; aksi halde eksen yönleri ters döner.

### 1.1 `/status` JSON
```json
{
  "error_mask": 0,
  "streaming": true,
  "stream_fps": 18.4,
  "frame_size": "SVGA",
  "ip": "192.168.1.42",
  "rssi": -54,
  "free_heap": 123456,
  "free_psram": 3456789,
  "uptime_s": 321
}
```
| Alan | Anlamı |
|---|---|
| `error_mask` | Hata bitmask'i (§4), ondalık sayı olarak |
| `streaming` | Şu an bir istemci stream alıyor mu |
| `stream_fps` | ESP'nin gönderdiği stream FPS'i (5 s'lik ortalama) |
| `frame_size` | `QQVGA` / `QVGA` / `HVGA` / `VGA` / `SVGA` |
| `rssi` | Wi-Fi sinyal gücü (dBm); −70'ten kötüyse FPS düşer |

### 1.2 Düşük gecikmeli okuma (öneri)
OpenCV kendi içinde kare tamponlar; görüntü işleme kare hızından yavaşsa eski kareler birikir ve gecikme artar. En güncel kareyi kullanmak için stream'i ayrı bir thread'de sürekli okuyup sadece son kareyi tutun:

```python
import threading, cv2

class LatestFrame:
    def __init__(self, url):
        self.cap = cv2.VideoCapture(url)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.frame, self.lock, self.running = None, threading.Lock(), True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame = f

    def get(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

stream = LatestFrame("http://trackbot.local:81/stream")
```

---

## 2. UART Protokolü

### 2.1 Fiziksel hat
| Özellik | Değer |
|---|---|
| Bağlantı | USB-TTL ↔ ESP32 UART0 (GPIO1 TX / GPIO3 RX) |
| Ayar | **115200 baud**, 8N1, akış kontrolü yok |
| Satır sonu | PC → ESP: `\n` (`\r` ve `\r\n` de kabul edilir). ESP → PC: `\n` |

- **Bu hat aynı zamanda flash ve log hattıdır.** ESP log satırları ve protokol mesajları aynı kablodan gelir. **Protokol mesajları her zaman `$` ile başlar**; `$` ile başlamayan satırlar log'dur, gösterilebilir ya da atlanabilir.
- Log satırları UTF-8 Türkçe karakter ve ANSI renk kodları içerebilir. `decode("utf-8", errors="replace")` kullanın.
- **Seri port aynı anda tek programca açılabilir.** PC arayüzü çalışırken `idf.py monitor` açık olmamalı. Flash için de önce arayüz portu bırakmalı.
- **Port açarken DTR/RTS kapalı tutulmalı.** Bazı USB-TTL / ESP32-CAM-MB kartlarında bu hatlar reset ve boot pinine bağlıdır; açık kalırsa port açılınca kart resetlenir ya da download moduna girer:

```python
import serial
ser = serial.Serial()
ser.port, ser.baudrate, ser.timeout = "COM5", 115200, 0.1
ser.dtr = False
ser.rts = False
ser.open()
```

### 2.2 Mesaj formatı (ASCII, NMEA benzeri)
```
$<komut>[,<alan>...][*<checksum>]\n
```
- **Checksum:** `$` ile `*` arasındaki byte'ların XOR'u, 2 haneli büyük harf hex.
  - PC → ESP yönünde **opsiyoneldir**: varsa doğrulanır ve tutmazsa mesaj atılır (`$ERR,CHECKSUM`), yoksa mesaj kabul edilir. **PC kodu her zaman göndermelidir.**
  - ESP → PC mesajlarında her zaman vardır.
- Alan ayırıcı `,`. Sayılar ondalık nokta ile yazılır (`0.125`), virgül ile yazılmaz.
- En uzun satır 95 karakter, en fazla 6 alan (komut dahil).

```python
def checksum(body: str) -> int:
    cs = 0
    for b in body.encode("ascii"):
        cs ^= b
    return cs

def build(body: str) -> bytes:
    return f"${body}*{checksum(body):02X}\n".encode("ascii")

# build("E,0.125,-0.340") == b"$E,0.125,-0.340*69\n"
```

### 2.3 Hata hesabı (normalize)
```
ex = (cx - W/2) / (W/2)    # -1 = en sol,  0 = merkez, +1 = en sağ
ey = (cy - H/2) / (H/2)    # -1 = en üst,  0 = merkez, +1 = en alt
```
- `(cx, cy)`: hedefin görüntüdeki merkezi (piksel), `W × H`: kare boyutu.
- Değerler **[-1, 1]** aralığında olmalı; dışındaysa ESP `$ERR,RANGE` döner ve mesajı uygulamaz. Göndermeden önce kırpın.
- 3 ondalık hane yeterli (`f"{ex:.3f}"`).
- Görüntü y ekseni aşağı doğru artar; `ey > 0` hedefin merkezin **altında** olduğunu gösterir.
- Eksen yönlerini (hedef sağdaysa hangi yöne döneceği) ESP bilir. PC sadece hatayı gönderir, işaret çevirmez.

### 2.4 PC → ESP komutları

| Komut | Örnek | Anlamı | ESP cevabı |
|---|---|---|---|
| `E` | `$E,0.125,-0.340` | Hedef görüldü, normalize hata | Yok |
| `N` | `$N` | Hedef görünmüyor | Yok |
| `A` | `$A,45,120` | Manuel açı (pan, tilt; derece, 0–180). Takibi durdurur, mod MANUAL olur | `$OK,A` |
| `H` | `$H` | Başlangıç konumu (90° / 90°). Takibi durdurur, mod HOME olur | `$OK,H` |
| `T` | `$T` | Takip moduna geç (TRACK) | `$OK,T` |
| `S` | `$S` | Durum iste | `$ST,...` |
| `P` | `$P,X,40,0,0` | Pan (`X`) ya da tilt (`Y`) PID kazançlarını ayarla: `kp,ki,kd`. Hemen uygulanır ve ESP flash'ına kaydedilir | `$OK,P` |
| `P` | `$P,X` | Eksenin kazançlarını sor | `$PV,X,<kp>,<ki>,<kd>` |
| `P` | `$P,D` | Kayıtlı kazançları sil, firmware varsayılanlarına dön | `$OK,P` |

Notlar:
- Komut harfleri büyük harftir. `$P` eksen harfi (`X` / `Y` / `D`) küçük harf de kabul edilir.
- `A` açıları 0–180 aralığında kabul edilir, sonra mekanik limitlere kırpılır: pan 0–180, **tilt 10–140**. Örneğin `$A,90,170` tilt'i 140°'ye götürür.
- `$P` kazançları **0–1000** aralığında olmalı. Birimler ESP'deki kontrol moduna bağlıdır (§3.4). `$OK,P` cevabı ESP kazancı uygulayıp kaydettikten sonra gelir (tipik < 50 ms).
- Açılışta ESP **TRACK** modundadır; ayrıca `$T` göndermek gerekmez. Ama `A` ya da `H` sonrası takibe dönmek için `$T` şarttır.
- MANUAL / HOME modundayken gelen `E` / `N` mesajları hata vermez, sadece servolara uygulanmaz.

### 2.5 ESP → PC mesajları

| Mesaj | Örnek | Anlamı |
|---|---|---|
| `ST` | `$ST,00,1,87.4,92.0*xx` | Durum: `<hata bitmask hex>,<mod>,<pan°>,<tilt°>` |
| `OK` | `$OK,A*xx` | Komut kabul edildi |
| `PV` | `$PV,X,40.000,0.000,0.000*xx` | `$P,X` / `$P,Y` sorgusunun cevabı |
| `ERR` | `$ERR,RANGE*xx` | Mesaj reddedildi, sebebi aşağıda |

**`$ST` ne zaman gelir:** bitmask ya da mod değiştiğinde hemen, değişmese de **saniyede 1 kez**, ayrıca `$S` istendiğinde.

**`$ST` mod alanı:**

| Değer | Mod | Anlamı |
|---|---|---|
| `0` | MANUAL | `$A` ile verilen açıda |
| `1` | TRACK | Takip modunda, `E` / `N` mesajları uygulanıyor |
| `2` | HOME | `$H` ile başlangıç konumunda |
| `3` | TIMEOUT | Takip modundaydı ama PC'den bir süredir `E` / `N` gelmedi (§3.2) |

- `pan` / `tilt`: servolara **o an uygulanan** açılar (derece, 1 ondalık). Hız sınırı yüzünden komut verilen açıya kademeli ulaşır.
- Pan 0° = mekanizmanın kendi sağı, 180° = solu. Tilt 10° = en yukarı, 140° = en aşağı. 90° / 90° = düz ileri.

**`$ERR` sebepleri:**

| Sebep | Ne zaman |
|---|---|
| `FORMAT` | `$` ile başlamıyor, alan sayısı yanlış, sayı okunamadı, satır çok uzun |
| `CHECKSUM` | Checksum tutmadı |
| `UNKNOWN` | Bilinmeyen komut |
| `RANGE` | Değer aralık dışı (`E` için ±1, `A` için 0–180, `P` için 0–1000) |
| `BUSY` | ESP `$P` komutunu 500 ms içinde uygulayamadı (normalde olmaz) |

Ayrıştırma örneği:
```python
def parse(line: str):
    """'$BODY*CS' → (alanlar, checksum_ok). $ ile başlamayan satır log'dur."""
    body, _, cs = line[1:].partition("*")
    ok = (cs == "") or (cs.upper() == f"{checksum(body):02X}")
    return body.split(","), ok
```

---

## 3. ESP'nin Davranışı (PC'nin bilmesi gerekenler)

### 3.1 Mesaj gönderme sıklığı
- **İşlenen her kare için tam olarak bir mesaj gönderin:** hedef bulunduysa `$E`, bulunamadıysa `$N`.
- ESP varsayılan olarak **hız tabanlı** kontrol yapar: son `E` mesajındaki hatayı 50 Hz'te uygular. **Son `E` 150 ms'den eskiyse eksen durur.** Yani PC en az **~7 Hz** (tercihen 15 Hz ve üstü) `E` göndermelidir; daha yavaşsa hareket kesik kesik olur.
- Tespitten sonra mesajı hemen gönderin; bir sonraki kareyi bekletmeyin. Gecikme, kontrolün kararlılığını doğrudan bozar.
- 115200 baud'da bir `E` mesajı ~25 byte ≈ 2 ms; 30 Hz bile hattın küçük bir kısmını kullanır.

### 3.2 Timeout ve hedef kaybı
| Durum | ESP ne yapar |
|---|---|
| `$E` geliyor | PID çalışır, kamera hedefi takip eder |
| `$N` geliyor | Kamera **son konumda bekler** |
| TRACK modunda **1000 ms** boyunca hiç `E` / `N` gelmezse | Mod **TIMEOUT** olur (`$ST` mod = 3), kamera son konumda bekler. Bu bir durumdur, hata değildir |
| TIMEOUT'tayken yeni `E` / `N` gelirse | Otomatik olarak TRACK'e döner; `$T` gerekmez |
| Hedef **son görüldükten 5 s** sonra (`$N` ya da TIMEOUT) | Kamera başlangıç konumuna (90° / 90°) **30 °/s** ile yavaşça döner. Hedef tekrar görülürse takip oradan devam eder |

- PC tarafı kapanırken ya da takibi durdururken `$H` göndermek kamerayı düzgün şekilde başlangıca alır.
- Timeout süresi (varsayılan 1000 ms, 0–5000, 0 = kapalı) ve 5 s'lik dönüş gecikmesi firmware Kconfig'inden değişir.

### 3.3 Hız ve limitler
- Tüm hareketlerde (takip, `A`, `H`) en fazla **75 °/s**; başlangıca dönüşte 30 °/s.
- Hata **0.03**'ün altındaysa (deadband) o eksen hareket etmez. Bu, merkez civarında titremeyi önler.
- Mekanik limitler: pan 0–180°, tilt 10–140°. Limite dayanan eksen orada kalır.

### 3.4 PID ve kazançlar
- Kontrol modu firmware'de Kconfig'den seçilir. **Varsayılan hız tabanlıdır.**

| Mod | PID çıktısı | Kazanç birimi | Varsayılan Kp pan / tilt |
|---|---|---|---|
| Hız tabanlı (varsayılan) | Açı hızı | °/s, e = 1 başına | 40 / 30 |
| Konum tabanlı | Açı farkı (her yeni `E`'de bir kez) | °, e = 1 başına | 15 / 12 |

- Varsayılan Ki = Kd = 0.
- Her iki modun kazançları ESP flash'ında ayrı kaydedilir. `$P` ile verilen kazançlar reset sonrası da kalır; `$P,D` firmware varsayılanlarına döndürür.
- Kazanç değişince ESP integrali sıfırlar.
- Arayüzde PID ayarı için öneri: `$P,X,kp,ki,kd` gönderen bir slider veya giriş alanı, açılışta `$P,X` ve `$P,Y` ile mevcut değerleri okuma.

---

## 4. Hata Bitmask'i (`$ST` ve `/status`)

| Bit | Değer | Hata | Anlamı |
|---|---|---|---|
| 0 | `0x01` | `WIFI_ERROR` | Wi-Fi bağlantısı yok / koptu |
| 1 | `0x02` | `GOT_IP_ERROR` | Bağlı ama IP alınamadı |
| 2 | `0x04` | `SERVER_ERROR` | HTTP sunucuları başlatılamadı |
| 3 | `0x08` | `CAMERA_INIT_ERROR` | Kamera başlatılamadı |
| 4 | `0x10` | `UART_INIT_ERROR` | UART kurulamadı. Bu durumda `$ST` hiç gelmez; sadece ESP üzerindeki LED ile görülür |
| 5 | `0x20` | `PAN_SERVO_INIT_ERROR` | Pan servo başlatılamadı |
| 6 | `0x40` | `TILT_SERVO_INIT_ERROR` | Tilt servo başlatılamadı |
| 7 | `0x80` | *(rezerve)* | — |

- `00` = her şey yolunda.
- Wi-Fi ESP'de açılışta arka planda bağlanır. İlk saniyelerde `0x03` görmek normaldir; bağlantı kurulunca temizlenir.

```python
ERROR_BITS = {0x01: "WIFI", 0x02: "GOT_IP", 0x04: "SERVER", 0x08: "CAMERA_INIT",
              0x10: "UART_INIT", 0x20: "PAN_SERVO_INIT", 0x40: "TILT_SERVO_INIT"}
```

---

## 5. Örnek Ana Döngü (iskelet)

```python
stream = LatestFrame("http://trackbot.local:81/stream")   # §1.2
ser = open_serial("COM5")                                  # §2.1, DTR/RTS kapalı

ser.write(build("T"))
try:
    while True:
        frame = stream.get()
        if frame is None:
            continue
        H, W = frame.shape[:2]
        target = detect(frame)              # (cx, cy) ya da None
        if target is None:
            ser.write(build("N"))
        else:
            cx, cy = target
            ex = max(-1.0, min(1.0, (cx - W / 2) / (W / 2)))
            ey = max(-1.0, min(1.0, (cy - H / 2) / (H / 2)))
            ser.write(build(f"E,{ex:.3f},{ey:.3f}"))
        # ayrı bir thread: ser.readline() → '$' ile başlıyorsa parse(), değilse log
finally:
    ser.write(build("H"))
    ser.close()
```

- Seri porttan okumayı ayrı bir thread'de yapın; `$ST` saniyede bir gelir ve log satırları da aynı hattan akar.
- Aynı `Serial` nesnesine birden fazla thread yazıyorsa yazma işlemlerini bir kilitle koruyun.

---

## 6. Hızlı Test Listesi

1. `/status` açılıyor ve `error_mask` 0 mı?
2. `cv2.VideoCapture("http://trackbot.local:81/stream")` kare veriyor mu? (Tarayıcıdaki stream kapalı olmalı.)
3. Seri port açılınca `$ST` satırları saniyede bir geliyor mu? (Kart resetlenmiyorsa DTR/RTS doğru.)
4. `$S` → `$ST`, `$A,45,120` → `$OK,A` ve yumuşak hareket, `$H` → başlangıç.
5. `$T` sonrası hedef sağdayken kamera sağa, hedef aşağıdayken kamera aşağı dönüyor mu?
6. Hedef kaybolunca kamera bekliyor ve 5 s sonra başlangıca dönüyor mu?
