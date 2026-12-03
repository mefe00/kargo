# 02 · Donanım: Bugün, Yarın ve Yazılıma Etkisi

Bu doküman donanımın **yazılım açısından** ne anlama geldiğini anlatır. Elektriksel tasarım
kullanıcıda, mekanik ayrı ekipte. Yazılımın bildiği her donanım bilgisi bir **araç profilinde**
(`src/bringup/kargo_config/profiles/`) yaşar; buradaki tablolar profilin insan için açıklamasıdır.

## 1. Mevcut envanter (profil: `dev_proto_v0`)

| Bileşen | Yazılım açısından önemli özellikler | Kısıtlar / dikkat |
|---|---|---|
| **Jetson Orin Nano 8GB — Super devkit** | 6× Cortex-A78AE CPU, Ampere GPU (1024 CUDA / 32 Tensor çekirdeği), VIC, NVDEC. JetPack 7.2.x ile Ubuntu 24.04 + CUDA 13. Güç modları: 15W, 25W, MAXN SUPER (sınırsız) | **DLA yok, PVA yok, donanım video encoder (NVENC) yok.** Bellek CPU/GPU ortak. JetPack 7.2'de 25W/MAXN SUPER modlarının görünmemesi bildirildi → T-002'de `nvpmodel -q` ile doğrula |
| **RPLIDAR A1M8** | 360° 2D tarama, üçgenleme (triangulation) prensibi, ~8000 örnek/s, ~5.5 Hz tipik tarama (10 Hz'e kadar) | **İç mekân + güneş görmeyen dış mekân.** Doğrudan güneşe bakması ölçümü bozar, sensöre kalıcı zarar verebilir. Menzil revizyona bağlı: R5 ve sonrası 12 m, R4 ve öncesi 6 m (Q-02) |
| **Intel RealSense D435i** | Aktif IR stereo derinlik — **derinlik kameranın içindeki ASIC'te hesaplanır** (Jetson'a yük yok). RGB + dahili IMU (ivmeölçer + jiroskop) | USB 3 şart. Derinlik gürültüsü mesafeyle artar → costmap için ~3–4 m kullan. Stereo prensibi gün ışığında da çalışır. Minimum mesafe ~0.2–0.3 m (çözünürlüğe bağlı) |
| **2× hoverboard ana kartı** | Her kart 2 hub motor sürer → toplam 4 teker, skid-steer. Jetson'a USART + TTL dönüştürücü ile bağlı. Firmware: **EFeru hoverboard-firmware-hack-FOC** | Derleme ayarları (`config.h`) doğrulanmalı (T-010). Yalnızca hall sensörü → teker odometrisi kaba. Skid-steer dönüşte kayma yapar → IMU füzyonu şart |
| **4×4 matris keypad** | 8 GPIO (4 satır + 4 sütun), tarama + debounce yazılımda | Jetson 40-pin header GPIO'su 3.3 V |
| **12 V kilit tetik mekanizması** | Tek dijital çıkışla tetikleniyor (sürücü katı kullanıcıda, "elektriksel bağlantı OK") | Solenoid ise **maksimum açık kalma süresi** yazılımda ve mümkünse donanımda sınırlanmalı (ısınma) |

### Hoverboard firmware'i: IKA Tank v7 (EFeru FOC tabanlı — Q-03 ✔)
Kartlarda kullanıcının değiştirdiği **EFeru hoverboard-firmware-hack-FOC** sürümü ("IKA Tank v7")
var. Kaynak `firmware/hoverboard_foc/firmware_tank_v7/` altında; ayar özeti ve v8 önerileri
`firmware/hoverboard_foc/README.md`'de, protokol ve golden vector'ler
`docs/hardware/hoverboard_protokol.md`'de. Yazılım için en önemli noktalar:

- **Özel protokol:** komut 10 bayt (`0xABD2`), geri bildirim 24 bayt (`0xABD3`), 16-bit XOR checksum.
  Standart EFeru protokolü (`0xABCD`) **değil**.
- **Komut başına mod:** her komut `ctrlMod` alanında mod taşır (1=VLT, 2=SPD, 3=TRQ) + süzülme/fren
  bayrakları. Otonomi SPD (hız) modu gönderir; bayraksız sıfır komut = aktif sıfır hız tutuşu.
- **Firmware karıştırıcısı açık** (`TANK_STEERING` kapalı, katsayılar 1.0) → codec teker bazlı hızı
  `speed = (L+R)/2`, `steer = (L−R)/2` ile ters karıştırır. Manuel sürüş kodu da bozulmaz.
- **Dikkat edilecekler:** seri zaman aşımı ≈0.8 s ve sonrasında serbest dönüş (F-05); 8 dk komutsuz
  kalınca kart kendini kapatır (F-19); 65 °C'de kart kapanır (F-09); bloke rotor hatası kapalı (F-18).
  Üçü için v8 önerileri hazır.
- Geri bildirimde teker başına rpm, DC akım, batarya gerilimi, kart sıcaklığı ve durum bitleri
  (zaman aşımı, aşırı akım, motor hata kodları) var → `/platform/motor_states`, `/platform/battery`.

## 2. MVP öncesi eksikler (öneri — güvenlik için)

| # | Eksik | Neden gerekli | Öncelik |
|---|---|---|---|
| E-1 | **Fiziksel E-stop** (mantar buton, motor gücünü keser) — *eklenecek* | Yazılımdan bağımsız son savunma. Yere inen ilk sürüşten önce. **Öneri:** iki kontaklı buton; biri motor gücünü keser, ikinci (NC) kontak Jetson GPIO'suna gider → yazılım ESTOP'u geri bildirim kaybından çıkarmak yerine anında bilir (F-12) | **Zorunlu** |
| E-2 | **Kapak kapalı sensörü** (reed veya mikro switch) | Kapak mekanizması sona ertelendi (Q-05). O zamana kadar kurye/alıcı kapağı kapattığını keypad'de **D** tuşuyla onaylar (`AssumedClosed` + `confirm_key`). Sensör gelince yalnızca profil değişir | Ertelendi |
| E-3 | Uzaktan durdurma (saha testleri için) | Araç senden uzaklaşınca E-stop'a yetişemezsin | Güçlü öneri |
| E-4 | Buzzer + durum LED'i | Yayalara uyarı, kurye/alıcıya geri bildirim (PIN doğru/yanlış) | Öneri |
| E-5 | Kilidin güç kesintisi davranışı (fail-secure / fail-safe) | Güvenlik ↔ elektrik kesilince paketi çıkarabilme dengesi; manuel anahtar yedeği | Karar gerekli (Q-06) |

## 3. Nihai araç: özel ECU (profil taslağı: `ecu_v1`)

| ECU bileşeni (kullanıcı planı) | Yazılıma etkisi / öneri |
|---|---|
| "DDR4 soket" (Orin Nano/NX için) | Doğru terim: **260-pin SO-DIMM konnektörü** (mekanik olarak DDR4 SODIMM'e benzer, elektriksel olarak DDR4 değildir). Orin Nano ve Orin NX aynı konnektörü ve form faktörünü kullanır → ikisi de aynı ECU'ya takılabilir |
| STM32N veya H serisi ana MCU | Deterministik görevler: heartbeat watchdog, E-stop algılama, ToF mesafe sensörleri, kapak/kilit, IMU'lar, ortam sensörü. Jetson ile `kargo_link` protokolü (ADR-0008). ROS/micro-ROS yok |
| Ayrı G serisi motor MCU'su | **Açık soru (Q-08):** Kendi BLDC sürücünüz zaten her motorda bir STM32G431 ve CAN-FD içeriyor. Bu durumda ECU'daki ana MCU (veya doğrudan Jetson) CAN-FD master olabilir ve merkezî G serisi MCU gereksizleşebilir. Hazır sürücü (akıllı olmayan) kullanılırsa G serisi anlamlı |
| 2× IMU | Yedeklilik + titreşim analizi. EKF'ye biri ana, diğeri çapraz kontrol |
| Sıcaklık/basınç/nem | Gövde içi sağlık izleme (diagnostics); lokalizasyona katkısı yok |
| RTK GNSS | **Öneri:** alıcıyı Jetson'a doğrudan bağla (UART/USB) — NTRIP düzeltmelerini (RTCM) Jetson ağdan alıp alıcıya basar, mevcut ROS sürücüleri kullanılır. PPS hattını hem Jetson'a hem MCU'ya ver (zaman senkronu) |
| 4× opsiyonel mesafe (ToF/ultrasonik) | MCU okur, hem MCU kendi refleks durdurmasında kullanır hem `/sensors/range/*` sözleşmesiyle Jetson'a iletir (collision monitor kaynağı) |
| Ekran (QR için) | HMI kararı ileride (Qt/QML veya web kiosk, ADR). Ekran QR **gösterir** (kurye telefonla okur) veya kamera telefondaki QR'ı **okur** — iki yol da kimlik sağlayıcı düğümü olarak eklenir |
| Çift Gigabit Ethernet | Biri araç içi (Ethernet sensör, MCU-UDP), biri servis/debug. MCU–Jetson için UDP adayı |
| USB 3.0 | RealSense ve benzeri kameralar için zorunlu |
| MIPI-CSI | GMSL/CSI kameralar ileride; ISP kullanımı (Jetson'ın görüntü işlemcisi) |
| CAN / CAN-FD | Motor sürücüleri. Not: Orin modüllerinde dahili CAN denetleyicisi bulunur; transceiver ile Jetson doğrudan SocketCAN üzerinden bus'a bağlanabilir (ECU tasarımında doğrula) |
| EtherCAT | Kendi sürücünüz CAN-FD'ye geçtiği için opsiyonel; üçüncü parti sürücü/aktüatör için. Jetson'da EtherCAT master yazılımı gerekir |
| RS485 | Endüstriyel sensör/aktüatörler; Modbus RTU adayı |
| LTE (belki) | `kargo_connectivity` arkasında; otonomi asla bağlantıya bağımlı olmaz |

### MCU ↔ Jetson bağlantı seçenekleri (T-080 için)

| Taşıyıcı | Artı | Eksi | Ne zaman |
|---|---|---|---|
| USB-CDC | Hazır, hızlı geliştirme | USB yığını, kablo/konnektör güvenilirliği | ECU-lite (Nucleo) aşaması |
| UART | Basit, deterministik | Bant genişliği sınırlı | Düşük veri hızlı kontrol mesajları |
| SPI | Düşük gecikme, deterministik, Jetson master | Ek kesme hattı, Linux tarafında sürücü işi | Yüksek frekanslı IMU/kontrol |
| Ethernet (UDP) | Yüksek bant, izolasyon, ağ araçlarıyla debug | MCU'da LwIP yığını | Nihai ECU için güçlü aday |
| CAN-FD | Zaten motorlar için var, sağlam | 64 bayt çerçeve, bant paylaşımı | Motor + basit durum mesajları |

`kargo_link` protokolü taşıyıcıdan bağımsız tasarlanır: aynı mesajlar USB-CDC'den Ethernet'e
geçerken ROS tarafında yalnızca `ITransport` implementasyonu değişir.

## 4. Açık sorular

| ID | Soru | Etkilediği | Durum |
|---|---|---|---|
| Q-01 | Jetson Orin Nano 4GB mı 8GB mı, "Super" devkit mi? Depolama NVMe mi microSD mi? | Bellek bütçesi, güç modu, model boyutu | ✔ 8GB + Super devkit; depolama NVMe 256 GB (kök dosya sistemi NVMe'de, T-002'de doğrulandı) |
| Q-02 | RPLIDAR A1M8 revizyonu (R4 ve öncesi: 6 m, R5+: 12 m)? | Costmap/AMCL menzil parametreleri | Açık. Cihazdan okunan: model 0x18 (A1M8), firmware 1.29, hardware_rev 7 (iç sürüm; etiketteki R numarası değil) → alttaki etiket okunacak |
| Q-03 | Hoverboard kartlarındaki firmware ve derleme ayarları? Kartlar ön/arka mı, sol/sağ mı bağlı? | `kargo_hardware` codec ve teker eşlemesi | ✔ IKA Tank v7 (EFeru FOC tabanlı); ayarlar ve protokol kaynak koddan belgelendi. v7 henüz yüklenmedi → T-010a. Kart yerleşimi ve yönler: T-010 |
| Q-04 | Fiziksel E-stop var mı, neyi kesiyor? | Güvenlik, ilk sürüş izni | Eklenecek. Kesme noktası ve GPIO algılama hattı: açık |
| Q-05 | Kapak nasıl kapanıyor (yay + kilit mandalı mı, motorlu mu)? Kapak sensörü eklenebilir mi? | Hazne durum makinesi | Ertelendi (en son iş); MVP'de D tuşu onayı |
| Q-06 | Kilit fail-secure mı fail-safe mi? Manuel anahtar yedeği var mı? | Güvenlik, kurtarma prosedürü | Açık |
| Q-07 | Teker çapı ve genişliği, iz genişliği (track), dingil mesafesi, araç kütlesi, gövde kutusu (boy/en/yükseklik, merkez x, yerden açıklık), hazne merkezi ve iç ölçüsü, sensör montaj konumları (base_link'e göre: z = yerden yükseklik − teker yarıçapı)? | URDF, odometri, footprint | Ölçülecek. sim profilinde NOMİNAL tahminler var (T-006); `validate --checklist` eksikleri listeler |
| Q-08 | Nihai ECU'da merkezî G serisi MCU gerekli mi (akıllı CAN-FD sürücüler varken)? | ECU mimarisi | Açık |
| Q-09 | Batarya: kimya, gerilim, kapasite, BMS haberleşmesi (CAN/SMBus)? | Batarya durumu, menzil, görev kabulü | Açık |
| Q-10 | Kurye QR akışı: araç ekranı QR mı gösterecek, kamera telefondaki QR'ı mı okuyacak? | Kimlik sağlayıcı tasarımı (P8) | Açık |
| Q-11 | Nihai araçta lidar mı kamera mı (ikisi birden mi)? | Algılama mimarisi, maliyet | Açık |
| Q-12 | Araç–backend haberleşmesi (Wi-Fi/LTE, protokol)? | `kargo_connectivity` (P8) | Ayrıca konuşulacak |
| Q-13 | Jetson'da `nvidia-jetpack` meta-paketi kurulu değil; CUDA 13.2, cuDNN 9.20, TensorRT 10.16 ve VPI 4.1 kurulu. Meta-paketin getireceği eksikler (nsight-systems, nvidia-container, cuPVA, NVIDIA OpenCV) gerekli mi? | Algılama/GPU görevleri, profil ölçümü | T-016 için gerekmedi (RealSense `apt` %22.9 tek çekirdek CPU ile çalıştı, ADR-0011). Nsight/VPI gerekirse P6'da (T-060+) yeniden değerlendirilir |
| Q-14 | RPLIDAR: Jetson→lidar komutları aralıklı olarak kayboluyor; lidar→Jetson veri akışı sağlam. 2026-12-04 tekrarı: motor kapalı `112/112`, motor açık `13/38`. `rplidar_ros` başlatılınca `7.37 Hz`, `12.0 m` tarama veriyor ancak başlangıç el sıkışmasında zaman zaman takılabiliyor (ADR-0011 ile ayrı süreçte yalıtıldı). Sebep: kablo/besleme/toprak. Kontrol: `python3 tools/diag/rplidar_link_check.py /dev/kargo/lidar` | Lidar başlangıç güvenilirliği; sürüş öncesi donanımda çözülmeli | Açık (2026-12-04: ADR-0011 ile kamera/IMU'dan yalıtıldı, ancak saha sürüşü öncesi donanımda çözülecek) |
| Q-15 | Kilit solenoidinin izin verilen en uzun enerjili kalma süresi (termal sınır, veri sayfası)? Profilde `compartment.lock.max_on_ms: 2000` var ama doğrulayıcının buna üst sınır koyabilmesi için gerçek değer gerekir (aksi hâlde profil F-11 korumasını fiilen kapatabilir) | `validation_policy.yaml` `bounds.compartment.lock.max_on_ms`, T-017 | Açık → T-017'de solenoid seçilince (T-005 güvenlik incelemesi N1) |
| Q-16 | IMU kaynağı: MVP'de D435i dahili IMU mu, Pixhawk uçuş kontrolcüsündeki IMU mu? (Nihai araçta ECU sağlayacak) | `sensors.imu.source`, EKF, eğim algılama (F-13) | MVP: D435i (2026-11-20 kararı). Pixhawk seçenek olarak açık; seçilirse `imu` eklentisi + `sensors.imu.mount` eklenir, kod değişmez |
