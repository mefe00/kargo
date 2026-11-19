# 05 · Güvenlik ve Failsafe Mimarisi

> Bu bir öğrenci/girişim prototipidir; sertifikalı bir güvenlik sistemi değildir. İnsanların
> bulunduğu alanlarda kalıcı operasyondan önce risk analizi, ilgili standartların (ör. kişisel
> bakım/servis robotları için ISO 13482 gibi) ve yerel kuralların incelenmesi gerekir.
> Buradaki amaç: prototip aşamasında **hiçbir tekil yazılım hatasının aracı kontrolsüz hareket
> ettirememesi.**

## 1. Katmanlı savunma

```
 Katman 4  Görev mantığı        kargo_mission       → mantıksız görevi reddeder, zaman aşımları
 Katman 3  Navigasyon güvenliği Nav2 collision_monitor + costmap → engel önünde yavaşla/dur
 Katman 2  Sistem güvenliği     kargo_safety        → sağlık, durum makinesi, tek hareket kapısı
 Katman 1  Gömülü güvenlik      firmware timeout (bugün) / ECU MCU watchdog + ToF (ileride)
 Katman 0  Fiziksel             E-stop motor gücünü keser, mekanik kilit, hız sınırı (dişli/akım)
```

Her katman, **üstündeki tüm katmanlar başarısız olsa bile** aracı güvenli duruma getirebilmeli.
Örnek: Jetson'da tüm ROS süreçleri donarsa → motor firmware'i komut alamaz → kendi zaman aşımıyla durur.

## 2. Durum makineleri

### SystemState (kargo_safety/system_state)

| Durum | Anlam | Hareket |
|---|---|---|
| BOOT | Başlatılıyor, öz test | Yok |
| IDLE | Hazır, komut bekliyor | Yok |
| MANUAL | Teleop (deadman tuşu basılıyken) | Teleop, sınırlı hız |
| AUTONOMOUS | Görev/navigasyon | Nav/görev komutları |
| DEGRADED | Kritik olmayan arıza (ör. derinlik kamerası yok) | Düşük hız sınırıyla devam veya güvenli noktaya |
| FAULT | Kritik arıza | Yok; operatör müdahalesi |
| ESTOP | Acil durdurma | Yok; **mandallı**, yalnızca açık `reset` ile çıkılır |

Geçiş tablosu T-014'te koda ve birim testlerine birebir aktarılır; tabloda olmayan geçiş = hata.

### SafetyState (health_monitor çıktısı)

`OK` → `SLOW` (hız sınırı aktif) → `STOP` (geçici dur, koşul düzelince devam) → `ESTOP` (mandallı).

## 3. motion_arbiter şartnamesi

Girdi: `/cmd_vel/teleop`, `/cmd_vel/mission`, `/cmd_vel/nav` (TwistStamped), `/system/state`,
`/safety/state`, `/safety/speed_limit` (SpeedLimitRequest). Çıktı: `/platform/cmd_vel`.

1. Sabit frekansta (ör. 50 Hz) çalışır; girdi gelmese de çıkış üretir (gerekirse sıfır).
2. Kaynak seçimi: SystemState=MANUAL → yalnızca teleop; AUTONOMOUS → mission > nav.
3. Seçilen kaynağın son mesajı `cmd_timeout` (varsayılan 0.25 s) içinde değilse → sıfır.
4. SafetyState ∈ {STOP, ESTOP} veya SystemState ∉ {MANUAL, AUTONOMOUS, DEGRADED} → sıfır.
5. Hız sınırı = min(profil limiti, saha bölge limiti, DEGRADED limiti, geçerli SpeedLimitRequest'ler).
6. İvme sınırı (rampa) uygulanır; **durma** yönünde rampa daha diktir (fren önceliği).
7. Her çevrimde heartbeat yayınlar (ileride ECU MCU izler).
8. Döngü içinde dinamik bellek yok, istisna yok; tüm mantık saf fonksiyon olarak birim testli.

## 4. Hata matrisi (FMEA-lite)

Her satır için test zorunlu (unit / launch_testing / sim / bench). `Test` sütunu görevlerde doldurulur.

| # | Arıza | Tespit | Tepki | Geri dönüş | Test |
|---|---|---|---|---|---|
| F-01 | Lidar verisi kesildi | Topic watchdog: > 0.5 s mesaj yok | STOP | Veri 2 s kesintisiz gelince OK | T-018 |
| F-02 | Derinlik kamerası kesildi | Watchdog: > 0.5 s | DEGRADED (hız ≤ 0.3 m/s, yalnız lidar) | Veri gelince OK | T-018 |
| F-03 | Teker odometrisi/motor geri bildirimi kesildi | ros2_control donanım hatası / watchdog | STOP + FAULT | Operatör reset | T-011, T-018 |
| F-04 | Komut kaynağı sustu | Arbiter `cmd_timeout` | Sıfır hız | Yeni komutla | T-014 |
| F-05 | Jetson/ROS çöktü | Motor firmware seri timeout (v7: ≈0.8 s → OPEN_MODE = serbest dönüş; v8 hedefi ≈0.2 s) (ileride MCU heartbeat) | Motor gücü kesilir, araç serbest yuvarlanarak durur | Yeniden başlatma | Bench (T-010, T-010b) |
| F-06 | Lokalizasyon kayboldu | Kovaryans eşiği / tarama eşleşme skoru | STOP, yeniden lokalizasyon denemesi, bildirim | Skor düzelince | T-033 |
| F-07 | Yol tıkalı | Nav2 ilerleme yok > T_block | Bekle → yeniden planla → operatöre bildir | Yol açılınca | T-042 |
| F-08 | Batarya düşük | BatteryState eşiği | < %25 yeni görev yok; < %15 üsse dön; < %8 güvenli dur | Şarj | T-051 |
| F-09 | Aşırı sıcaklık (Jetson/motor kartı) | tegrastats / kart geri bildirimi `boardTemp` (kart 65 °C'de kendini kapatır) | 55 °C SLOW, 60 °C STOP | Soğuyunca | T-018 |
| F-10 | Kapak hareket hâlinde açıldı | Kapak sensörü | STOP + alarm | Kapak kapanınca + operatör onayı | T-050 |
| F-11 | Kilit açık kaldı (solenoid) | Sürücü max on-time | Zorla kapat, hata bildir | — | T-017 |
| F-12 | E-stop basıldı | Donanım motor gücünü keser; butonun ikinci (NC) kontağı `/safety/estop_hw` ile anında bildirir; yedek olarak motor geri bildirim kaybı | ESTOP (mandallı) | Buton bırakılır + reset | T-017, Bench |
| F-13 | Devrilme/çarpma | IMU ivme/eğim eşiği | ESTOP | Operatör | T-018 |
| F-14 | Wi-Fi koptu | foxglove/backend bağlantısı yok | Görev güvenliyse devam; teleop devre dışı; kayıt | Bağlantı gelince | T-052 |
| F-15 | Algılama süreci çöktü | Lifecycle bond / watchdog | DEGRADED (geometrik engel algılama devam) | Yeniden başlat | T-062 |
| F-16 | Saat/zaman damgası bozuk (gelecekten/geçmişten) | Tazelik kontrolü | Mesaj elenir, sayaç artar | — | T-014 |
| F-17 | Konfigürasyon hatası (eksik/yanlış profil) | Profil doğrulayıcı başlangıçta | Başlatmayı reddet, açık hata | Düzelt | T-005 |
| F-18 | Teker sıkıştı / motor zorlanıyor (firmware'de bloke rotor hatası kapalı) | Komut ≠ 0, ölçülen hız ≈ 0 ve DC akım yüksek > 1 s; status motor hata kodu ≠ 0 | STOP + FAULT, olay kaydı | Operatör | T-018 |
| F-19 | Motor kartı kendini kapattı (8 dk inaktivite, aşırı sıcaklık, düşük batarya) | Geri bildirim kesildi + son status/batarya/sıcaklık değerleri | FAULT, operatöre "kartları aç" bildirimi; görev kabul edilmez | Kart gücü + reset | T-018, T-010b |

## 5. Hazne (compartment) kilitleri

- Kilit **yalnızca** araç duruyorken (|v| < eşik, ≥ 1 s) ve FSM LOADING/UNLOADING durumundayken açılır.
- Kapak açıkken SystemState AUTONOMOUS'a geçemez; hareket hâlinde kapak açılırsa F-10.
- Kapak sensörü gelene kadar (MVP): "kapalı" bilgisi kurye/alıcının keypad'de **D** onayından gelir
  (`AssumedClosed` + `confirm_key`). Bu bir insan beyanıdır, sensör değildir → F-10 bu dönemde
  algılanamaz; kalan risk test kartlarında not edilir.
- Solenoid: darbe süresi profilden, **maksimum açık kalma süresi** sürücüde zorlanır.
- Yanlış kod: 3 hatalı denemeden sonra 60 s bekleme (kaba kuvvete karşı), olay kaydı.
- Kodlar loglara düz metin yazılmaz.

## 6. Hız politikası

| Bağlam | Varsayılan sınır |
|---|---|
| Profil (donanım sınırı, MVP) | 0.6 m/s |
| İç mekân / koridor (saha bölgesi) | 0.5 m/s |
| Teleop | 0.4 m/s |
| DEGRADED | 0.3 m/s |
| Collision monitor "slowdown" poligonu | %30–50 azaltma |
| Kişi tespiti yakın (algılama önerisi) | 0.3 m/s (yalnızca **öneri**; durdurma geometrik sensörden) |

## 7. Kayıt ve olay analizi

- Her `SafetyEvent` kara kutu kaydını tetikler: olaydan önceki/sonraki N saniye MCAP olarak saklanır (T-070).
- `/safety/events` ve `/system/state` her zaman kayıttadır.

## 8. Değişiklik süreci

Güvenlikle ilgili her değişiklik: hata matrisine satır → test → kod → `safety-reviewer` → ilk
denemeler tekerlekler havadayken (`/bench-test`) → düşük hızda zeminde → normal hız.
