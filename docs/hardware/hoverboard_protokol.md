# Hoverboard Kartı Protokolü — IKA Tank v7 (EFeru FOC tabanlı)

> Kaynak: kullanıcının `firmware/hoverboard_foc/firmware_tank_v7/` firmware'i (`Inc/rover_profile.h`,
> `Inc/rover_stream.h`, `Inc/util.h`, `Src/util.c`, `Src/main.c`, `Inc/config.h`).
> Bu doküman **kaynak koddan çıkarıldı**. "Doğrula" ile işaretli maddeler T-010'da kartla teyit edilir.
> `kargo_hardware` codec'i (T-011) bu dokümana göre yazılır; golden vector'ler §6'da.
>
> **Durum:** v7 henüz kartlara yüklenmedi (kartlarda v6 veya öncesi var; başlıkları farklı).
> Bu protokol T-010a ile v7 yüklendikten sonra geçerlidir. v6 protokolü hedeflenmez.

## 1. Fiziksel katman

| Özellik | Değer |
|---|---|
| Kart üzerindeki port | USART2 — **sol (uzun) sensör kablosu** (`CONTROL_SERIAL_USART2`, `FEEDBACK_SERIAL_USART2`) |
| Ayar | 115200 baud, 8N1 |
| Bayt sırası | Little-endian |
| Kart sayısı | 2 (her biri bağımsız port: `/dev/kargo/motor_front`, `/dev/kargo/motor_rear`) |
| Geri bildirim periyodu | Ana döngüde, DMA boşaldıkça (döngü ~5 ms) — gerçek frekansı doğrula |

## 2. Komut çerçevesi (Jetson → kart), 10 bayt

```c
typedef struct {
  uint16_t start;     // 0xABD2  (ROVER_COMMAND_START)
  int16_t  steer;     // ±2000 (ROVER_UART_MAX ile kırpılır)
  int16_t  speed;     // ±2000; fren bayrağında: hedef azalış hızı [rpm/s], 1..2000
  int16_t  ctrlMod;   // bit[1:0] mod, bit4 süzülme, bit5 fren (bkz. §2.1)
  uint16_t checksum;  // start ^ steer ^ speed ^ ctrlMod  (16-bit XOR)
} SerialCommand;      // Python: struct.pack('<HhhhH', ...)
```

Firmware çerçeveyi bayt bayt kayan pencereyle arar (`rover_stream_push`): başlık + checksum tutmazsa
bir bayt kaydırıp yeniden dener → yarım/bozuk çerçeveden kendiliğinden toparlanır.

### 2.1 `ctrlMod` alanı

| Bit | Anlam |
|---|---|
| `[1:0]` | Kontrol modu: `1` = VLT (voltaj), `2` = **SPD (hız)**, `3` = TRQ (tork). `0` = geçersiz |
| `0x10` | **Süzülme (coast)**: steer/speed yok sayılır, PWM ana çıkışı kapatılır (serbest dönüş) |
| `0x20` | **Fren**: `speed` alanı hedef azalış hızıdır [rpm/s, 1..2000]; firmware her motorun ölçülen hızından sıfıra doğru rampa yapar |
| `0x30` birlikte, tanımsız bit veya mod=0 | **Nötr güvenlik tutuşu** (komut sıfırlanır) |

### 2.2 Davranış semantiği (otonomi açısından önemli)

| Gönderilen | Firmware davranışı | Bizim kullanımımız |
|---|---|---|
| Bayraksız, `steer = speed = 0` | **Aktif sıfır hız tutuşu** (standstill hold → cruise hedefi 0 rpm) — rampada kaymaz | Arbiter sıfır hız istediğinde ve `on_deactivate`'te |
| Bayraksız, sıfırdan farklı | Seçili modda (SPD) hedef | Normal sürüş |
| `0x10` süzülme | Serbest dönüş | **Kullanılmaz** (otonomide aracı kontrolsüz bırakır) |
| `0x20` fren | Ölçülen hızdan rampalı yavaşlama | v1'de kullanılmaz; ileride kontrollü acil yavaşlama adayı |
| **Komut gelmezse** | `SERIAL_TIMEOUT` = 160 döngü (≈0.8 s) sonra **OPEN_MODE** → motor gücü kontrollü olarak 0, yani **serbest dönüş**; 3 bip | F-05: Jetson/ROS çökerse araç ≈0.8 s son komutla gider, sonra serbest yuvarlanır → v8'de kısaltılması önerilir |

## 3. Karıştırma (mixer) ve teker eşlemesi

`TANK_STEERING` **kapalı**; firmware karıştırıcısı katsayı 1.0 ile (`SPEED_COEFFICIENT` =
`STEER_COEFFICIENT` = 16384) çalışır:

```
cmdL = speed + steer        (±2000 kırpılır)
cmdR = speed − steer
pwml = +cmdL ,  pwmr = −cmdR      (USART varyantında INVERT_* tanımlı değil)
```

**Codec'in yapacağı ters karıştırma** (teker bazlı hız → steer/speed):

```
speed = (L + R) / 2
steer = (L − R) / 2
```
L ve R aynı paritede değilse ±0.5 birim yuvarlama olur (önemsiz). Böylece kartın ayarı
değişmeden ros2_control her tekeri ayrı sürer; mevcut manuel Jetson kodu da bozulmaz.

**Yön işaretleri:** Tank v7 README'sine göre manuel sürüşte aynı ileri hareket için ön karta
`steer`, arka karta `speed` gönderiliyor. Bu, ön karttaki iki motorun firmware kanallarında **zıt
işaret**, arka kartta **aynı işaret** istediği anlamına gelir → profilde kart başına
`invert` ayarı (çıkarım; doğrula). Geri bildirimde sağ motor hızının (`speedR_meas`) işareti
`pwmr = −cmdR` nedeniyle komutun tersi olabilir → profilde `feedback_sign_vs_cmd` (doğrula).

## 4. Geri bildirim çerçevesi (kart → Jetson), 24 bayt

```c
typedef struct {
  uint16_t start;        // 0xABD3  (ROVER_FEEDBACK_START)
  int16_t  cmd1;         // kartın uyguladığı girdi 1 (steer)
  int16_t  cmd2;         // kartın uyguladığı girdi 2 (speed)
  int16_t  speedR_meas;  // sağ motor ölçülen hız [rpm]
  int16_t  speedL_meas;  // sol motor ölçülen hız [rpm]
  // ENABLE_ODOMETRY açılırsa burada: int16 wheelR_cnt, wheelL_cnt → çerçeve 28 bayt olur
  int16_t  dcCurrR;      // sağ DC bara akımı [A × 100]
  int16_t  dcCurrL;      // sol DC bara akımı [A × 100]
  int16_t  batVoltage;   // kalibre batarya gerilimi [V × 100] (doğrula)
  int16_t  boardTemp;    // kart sıcaklığı [°C × 10]
  uint16_t cmdLed;       // yan kart LED'leri (bizim için anlamsız)
  uint16_t status;       // bit alanı, §4.1
  uint16_t checksum;     // önceki tüm alanların 16-bit XOR'u
} SerialFeedback;        // Python: struct.unpack('<Hhhhhhhhh HHH'.replace(' ', ''), ...)
```

### 4.1 `status` bitleri

| Bit | Anlam |
|---|---|
| 0 | `enable` — motorlar etkin |
| 1 | Cruise/hold etkin (sol) |
| 2 | **Seri zaman aşımı** (`timeoutFlgSerial`) |
| 3 | Genel/ADC zaman aşımı |
| 4 | Sol DC aşırı akım (`I_DC_MAX` = 35 A aşıldı; kesme olayları da mandallanır) |
| 5 | Sağ DC aşırı akım |
| 6–7 | Etkin kontrol modu (`ctrlModReq & 3`) |
| 8–10 | Sol motor hata kodu (`z_errCode`, ≠ 0 → arıza) |
| 11–13 | Sağ motor hata kodu |
| 14–15 | Her zaman `1` (0xC000 işareti — çerçeve sürüm kontrolü için kullanılabilir) |

## 5. Kart üzerindeki korumalar (yazılımın bilmesi gerekenler)

| Koruma | Değer (v7 `config.h`) | Etkisi |
|---|---|---|
| Faz akımı sınırı | `I_MOT_MAX` = 25 A | Tork sınırı |
| DC bara kesme | `I_DC_MAX` = 35 A | Status bit 4/5 |
| Aşırı sıcaklık | 60 °C bip, **65 °C'de her hızda kapanma** | health_monitor 55 °C'de SLOW/uyarı (F-09) |
| Düşük batarya | 10S; 3.60 V/hücre bip, 3.37 V/hücrede (dururken) kapanma | `/platform/battery` + görev politikası (F-08) |
| **İnaktivite** | `INACTIVITY_TIMEOUT` = 8 dk: \|cmdL\|,\|cmdR\| ≤ 50 iken sayaç artar → **kart kendini kapatır** | İstasyonda kurye beklerken kartlar kapanır → F-19 |
| Bloke rotor hatası | `ROVER_BLOCKED_ROTOR_FAULT_ENABLE` = 0 (kapalı) | Teker sıkışırsa firmware arıza vermez → yazılımda takılma tespiti (F-18) |
| Alan zayıflatma | Kapalı | — |

## 6. Golden vector'ler (codec testleri için)

Kaynak koddaki checksum kuralıyla hesaplandı. Fiziksel yön, kart montajına bağlıdır (§3).

| Açıklama | steer | speed | ctrlMod | Baytlar (hex, sırayla) |
|---|---|---|---|---|
| Nötr tutuş, SPD modu (aktif sıfır hız) | 0 | 0 | 0x0002 | `D2 AB 00 00 00 00 02 00 D0 AB` |
| SPD, firmware kanalları cmdL = cmdR = +100 | 0 | 100 | 0x0002 | `D2 AB 00 00 64 00 02 00 B4 AB` |
| SPD teker bazlı L = +150, R = +50 → speed = 100, steer = 50 | 50 | 100 | 0x0002 | `D2 AB 32 00 64 00 02 00 86 AB` |
| SPD, cmdL = cmdR = −300 | 0 | −300 | 0x0002 | `D2 AB 00 00 D4 FE 02 00 04 55` |
| Süzülme bayrağı (SPD) | 0 | 0 | 0x0012 | `D2 AB 00 00 00 00 12 00 C0 AB` |
| Fren, hedef azalış 300 rpm/s (SPD) | 0 | 300 | 0x0022 | `D2 AB 00 00 2C 01 22 00 DC AA` |
| Geçersiz (mod = 0) → firmware nötr tutuşa geçer | 0 | 0 | 0x0000 | `D2 AB 00 00 00 00 00 00 D2 AB` |

Sentetik geri bildirim örneği — cmd1 = 0, cmd2 = 100, speedR = −98, speedL = 101 rpm, dcCurrR = 1.20 A,
dcCurrL = 1.35 A, batarya 38.50 V, sıcaklık 35.2 °C, cmdLed = 0, status = 0xC081 (enable + SPD):

```
D3 AB 00 00 64 00 9E FF 65 00 78 00 87 00 0A 0F 60 01 00 00 81 C0 58 9A
```

T-010'da kartlardan **gerçek** çerçeveler yakalanıp bu tabloya eklenir (sentetik olanların yerini almaz,
yanına eklenir).

## 7. Birim dönüşümleri (profilden)

- SPD modunda `N_MOT_MAX` = 1000 nominal ölçek → **1 komut birimi ≈ 1 rpm** varsayımı:
  `komut = ω [rad/s] × 60 / (2π) ≈ 9.549 × ω`. T-010'da tekerlek havada ölçülerek düzeltilir
  (`drive.firmware.command_units_per_rad_s`).
- Geri bildirim: `ω = speed_meas [rpm] × 2π / 60`, işaret `feedback_sign_vs_cmd` ve `invert` ile.
- Hız çözünürlüğü (bilgi): hub motorunda 15 kutup çifti varsayımıyla tur başına 90 hall geçişi.
  MVP hızında (0.6 m/s ≈ 70 rpm, 6.5" teker) saniyede ~100 geçiş — hız modu için yeterli.

## 8. Uyumsuz eski araçlar

`firmware_tank_v7/firmware/hover_diag.py` ve `firmware_tank_v7/firmware/hover_mode_switch.py` **eski protokolü** kullanıyor
(`0xABCD`, 22 bayt geri bildirim) → v7 kartlarla çalışmaz. Yerine `tools/hoverboard_probe.py` (T-010).
