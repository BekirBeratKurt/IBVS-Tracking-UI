# UIPLAN — IBVS TrackBot PC Kontrol Arayüzü

> Bu dosya, PC tarafı projesinde çalışacak yapay zeka asistanını bilgilendirmek için yazıldı. Projenin ne olduğunu, kullanıcının nasıl çalışmak istediğini ve arayüzden beklentilerini anlatır. Cihazla haberleşmenin teknik ayrıntıları **`PC_INTERFACE.md`** dosyasındadır; bu dosya onunla birlikte okunmalıdır.

---

## 1. Proje Nedir

- Görüntü işleme dersi proje ödevi: **IBVS (Image-Based Visual Servoing)** tabanlı nesne takip prototipi.
- Donanım: 2 eksenli (pan / tilt) robot bilek, ucunda **ESP32-CAM**. Servolar ESP'ye bağlıdır.
- Görev dağılımı:
  - **ESP32-CAM (ayrı repo, hazır ve test edildi):** görüntüyü Wi-Fi üzerinden MJPEG stream olarak yayınlar, UART'tan gelen hatayla **PID'i kendisi çalıştırır** ve servoları sürer.
  - **PC (bu proje):** stream'i okur, hedefi bulur, normalize hatayı `(ex, ey)` UART üzerinden ESP'ye gönderir. Ayrıca kullanıcıya bir **kontrol arayüzü** sunar.
- PC servo açısı hesaplamaz; sadece "hedef görüntü merkezinden ne kadar uzakta" bilgisini gönderir.
- Haberleşme sözleşmesi (adresler, protokol, komutlar, hata bitleri, ESP'nin davranışı): **`PC_INTERFACE.md`**. Bu dosyada yazanlar ESP firmware'inde uygulanmış durumdadır; PC tarafı ona uymalıdır, değiştirmemelidir. Protokolde değişiklik gerekiyorsa önce kullanıcıya sorulmalıdır, çünkü firmware tarafında da değişiklik gerekir.

### Hedef türleri (aşamalı)
Kullanıcı hedefi kolaydan zora doğru değiştirmeyi planlıyor:

1. Renkli nesne / ping-pong topu (renk eşikleme)
2. Daireler (şekil tespiti)
3. Yüzler
4. Savaş uçakları (askeri tema)

Tespit yöntemi değiştirilebilir bir yapıda olmalı. Arayüz ve haberleşme kodu, hangi tespit yöntemi kullanılırsa kullanılsın aynı kalmalıdır.

---

## 2. Çalışma Şekli (kullanıcının kuralları — önemli)

- **Adım adım ilerle.** İşi aşamalara böl, her aşamanın sonunda kullanıcıdan onay al, onay gelmeden sonraki aşamaya geçme. **Her şeyi tek seferde yazma.**
- **Önce plan, sonra kod.** Yeni bir aşamaya başlamadan önce ne yapacağını anlat. Kullanıcı "kodlamaya geçme, önce anlat" derse sadece açıkla.
- **Kullanıcı arayüzü kendisi tarif edecek.** Bu dosyadaki istekler temel çerçevedir; ayrıntıları kullanıcı konuştukça verecek. Belirsiz bir noktada varsayım yapıp kodlamak yerine sor.
- Kararlar ve plan bu repodaki bir plan dosyasına (örn. `PLAN.md`) yazılmalı ve güncel tutulmalı.
- Kullanıcı Türkçe konuşuyor; açıklamalar Türkçe olmalı.

---

## 3. Model ve Veri Seti

Hedef türlerinden bazıları (özellikle yüz ve savaş uçağı) için öğrenme tabanlı bir model gerekebilir. Bu konuda şu sıra izlenmeli:

1. **Önce araştır:** model eğitmeden önce, o hedef için
   - hazır, eğitilmiş bir model (ör. yüz tespiti için hazır dedektörler) ve
   - kullanılabilir hazır veri setleri
   olup olmadığını araştır.
2. **Kullanıcıya rapor ver:** bulunanları seçeneklerle sun:
   - kaynak ve lisans,
   - boyut,
   - beklenen doğruluk,
   - PC'de gerçek zamanlı çalışıp çalışmayacağı.
   Hangisinin kullanılacağına kullanıcı karar verir.
3. **Gerekirse eğit:** hazır model yoksa ya da yetersizse, hazır veri seti üzerinde eğitim (ince ayar) planı çıkar. Veri seti yoksa veri toplama yöntemini öner. ESP'nin `/capture` adresi tek kare aldığı için veri toplamada kullanılabilir.
4. **Gerçek zamanlılık şartı:** tespit, kontrol döngüsünü yavaşlatmamalı. ESP en az ~7 Hz, tercihen 15 Hz ve üstü hata mesajı bekler (`PC_INTERFACE.md` §3.1). Kare başına tespit süresi ölçülmeli ve arayüzde gösterilmeli.
5. Büyük dosyalar (veri seti, model ağırlıkları, sanal ortam) git'e eklenmemeli; `.gitignore` en baştan hazırlanmalı.

---

## 4. Arayüz İstekleri

### 4.1 Genel
- **Tek ana sayfa**, **tam ekran**, **1920×1080** hedef çözünürlük. Ana sayfada kaydırma çubuğu olmamalı; her şey tek ekrana sığmalı.
- **Askeri görünümlü tasarım:** komuta / kontrol ekranı, nişangah / HUD hissi. Keskin hatlar, ince çerçeveler, monospace yazı tipleri, koordinat ve sayısal göstergeler.
- **Renk temasında koyu bordo bulunmalı**, koyu bir zemin üzerinde vurgu rengi olarak.
  - Uyarı ve hata renkleri temayla uyumlu ama birbirinden ayırt edilebilir olmalı.
  - Bordo ile kırmızı hata rengi karışmamalı.
- **Ek sayfalar ve paneller:**
  - **PID Settings sayfası** (§4.3)
  - **Seçenekler paneli:** basit erişilebilirlik ayarları (§4.4)

### 4.2 Ana sayfa yerleşimi

```
┌──────────────────────────────────────────────────────────────────────┐
│ Başlık / bağlantı durumu (Wi-Fi stream, seri port)   [PID] [⚙]       │
├──────────────┬────────────────────────────────────┬──────────────────┤
│ CİHAZ        │                                    │ HATA BİTLERİ     │
│ BİLGİLERİ    │        CANLI GÖRÜNTÜ (ortada)      │ WIFI       ●     │
│ mod, pan,    │   + merkez nişangahı               │ GOT_IP     ●     │
│ tilt, FPS,   │   + hedef kutusu / hata vektörü    │ ...              │
│ RSSI, ...    │                                    │ TILT_SERVO ●     │
├──────────────┴────────────────────────────────────┴──────────────────┤
│ LOG AKIŞI (ESP log + protokol mesajları)                             │
│ > komut satırı                                                       │
└──────────────────────────────────────────────────────────────────────┘
```
Bu çizim sadece kabaca bir fikirdir; kesin yerleşimi kullanıcı belirleyecek.

**Canlı görüntü (ortada, en büyük alan):**
- ESP'nin MJPEG stream'i.
- Üstüne çizilecekler:
  - görüntü merkezi nişangahı,
  - tespit edilen hedefin kutusu / merkezi,
  - merkezden hedefe hata vektörü,
  - sayısal `ex`, `ey`.
- Hedef yokken açıkça "hedef yok" durumu görünmeli.

**Log ve komut bölümü:**
- Seri porttan gelen ESP log satırları ve protokol mesajları (`$ST`, `$OK`, `$ERR`, `$PV`) akar.
- Protokol mesajları log satırlarından görsel olarak ayrılmalı.
- Komut satırından kullanıcı komut girebilir (`T`, `H`, `A 45 120`, `S` vb.).
- PC'nin gönderdiği mesajlar da akışta görünür.
- Saniyede onlarca `$E` mesajı akışı boğabilir; gönderilen `$E` mesajlarını gizleme / gösterme seçeneği olmalı.

**Cihaz bilgileri (göstergeler):**
- `$ST`'den:
  - mod (MANUAL / TRACK / HOME / TIMEOUT),
  - anlık pan / tilt açıları.
- `/status`'tan:
  - stream FPS,
  - çözünürlük,
  - IP,
  - RSSI,
  - boş bellek,
  - çalışma süresi.
- PC tarafı:
  - tespit süresi,
  - gönderilen hata mesajı hızı (Hz),
  - seri port / stream bağlantı durumu.
- Pan / tilt açıları için görsel gösterge önerilir (ör. açı ibresi veya yatay / dikey ölçek).

**Hata durum bitleri:**
- 7 bitin her biri için ayrı bir gösterge (`PC_INTERFACE.md` §4).
- Gösterge rengin yanında metin veya ikonla da durum belirtmeli (§4.4).

**Öneriler (kullanıcıya sorulacak, kendiliğinden eklenmeyecek):**
- Hızlı komut butonları (TRACK, HOME, manuel açı).
- Hedef türü / tespit yöntemi seçici.
- Takibi başlat / durdur.

### 4.3 PID Settings sayfası
- Pan (`X`) ve tilt (`Y`) için ayrı ayrı `kp`, `ki`, `kd` girişi: `$P,X,kp,ki,kd`.
- Sayfa açılınca mevcut değerler ESP'den okunur: `$P,X` ve `$P,Y` → `$PV`.
- "Uygula" sonrası ESP'nin `$OK,P` / `$ERR` cevabı kullanıcıya gösterilir.
  - ESP değerleri kendi flash'ına kaydeder; ayrıca "kaydet" adımı gerekmez.
- "Varsayılanlara dön" butonu: `$P,D`.
- Kazanç aralığı 0–1000. Birimler ESP'deki kontrol moduna bağlıdır (varsayılan hız tabanlı: °/s, `PC_INTERFACE.md` §3.4); sayfada açıklama olarak yazmalı.
- Ayar yaparken etkiyi görmek için öneri: bu sayfada da küçük bir canlı görüntü ve/veya zamana göre `ex`, `ey` ve pan / tilt grafiği.

### 4.4 Seçenekler paneli (basit erişilebilirlik)
Önerilen başlangıç seti; kullanıcı ekleyip çıkarabilir:
- Yazı / arayüz ölçeği (ör. %100, %125, %150)
- Yüksek kontrast modu
- Renk körlüğüne uygun durum göstergeleri: durum renge ek olarak şekil, ikon veya metinle de gösterilsin
- Yanıp sönme ve animasyonları azaltma
- Log yazı boyutu

Ayarlar kalıcı olmalı (ör. yerel bir ayar dosyasında) ve uygulama yeniden açıldığında korunmalı.

---

## 5. Teknik Notlar

- **Teknoloji seçimi henüz yapılmadı.** Python tabanlı olması bekleniyor: görüntü işleme Python / OpenCV ile yapılacak.
- Arayüz kütüphanesini kullanıcıya **seçenekler ve artı / eksileriyle** sun, karar kullanıcının. Değerlendirilecek noktalar:
  - Tam ekran 1920×1080 desteği
  - Video gösteriminde FPS ve gecikme
  - Özel (askeri) tema yapılabilirliği
  - Thread'lerle çalışma kolaylığı
- **Görüntü, tespit ve seri port arayüzü dondurmamalı.** Stream okuma, tespit ve seri port okuma ayrı thread'lerde (ya da süreçlerde) olmalı. Arayüz sadece son sonucu göstermeli.
- **Kontrol döngüsü arayüzden bağımsız olmalı:** arayüz yavaşlasa bile `$E` / `$N` gönderimi düzenli sürmeli.
- `PC_INTERFACE.md`'deki önemli kısıtlar:
  - Stream aynı anda tek istemciye açık.
  - Seri port aynı anda tek programca açılabilir; arayüz açıkken `idf.py monitor` kullanılamaz.
  - Port açarken DTR/RTS kapalı tutulmalı.
  - Hata, çevrilmemiş görüntü üzerinden hesaplanmalı.
- Uygulama kapanırken ESP'ye `$H` gönderilip port düzgün kapatılmalı.
