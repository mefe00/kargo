# Hoverboard FOC Firmware — IKA Tank v7

Geliştirme prototipindeki iki hoverboard ana kartında çalışan firmware. Açık kaynak
**EFeru hoverboard-firmware-hack-FOC** tabanlı; kullanıcı tarafından değiştirilmiş sürüm ("IKA Tank v7").
Protokol ve davranış ayrıntıları: [`docs/hardware/hoverboard_protokol.md`](../../docs/hardware/hoverboard_protokol.md).

> **Durum (2026-11-19):** v7 kaynağı hazır ama **kartlara henüz yüklenmedi** (kaynak: `README_TR.md`).
> Kartlarda eski sürüm (v6 veya öncesi) var; v7'nin çerçeve başlıkları eski kartlarla eşleşmez.
> Yazılım v7 protokolünü hedefler → ilk iş T-010a (v7 derle + yükle).

## Derleme ve yükleme (T-010a)

ARM GNU derleyicisi STM32CubeCLT ile birlikte gelir (kullanıcının laptopunda kurulu):

```bash
ls /opt/st/                                   # stm32cubeclt_<sürüm> klasörünü bul
export ARM_GCC_BIN=/opt/st/stm32cubeclt_1.22.0/GNU-tools-for-STM32/bin   # yolu ls çıktısına göre düzelt
python3 firmware_tank_v7/test_firmware_host.py        # host testleri (GCC)
python3 firmware_tank_v7/build_firmware.py            # → firmware_tank_v7/build/IKA_TANK_V7_STM32F103RC.{elf,hex,bin}
```

Yükleme (ST-Link, SWD) — v6'yı hangi yöntemle yüklediysen onunla. Örnek (CubeCLT):

```bash
STM32_Programmer_CLI -c port=SWD -w firmware_tank_v7/build/IKA_TANK_V7_STM32F103RC.hex -v -rst
```

Kartta GD32 klonu varsa ST araçları bağlanmayı reddedebilir; o durumda `st-flash` veya OpenOCD.
İki kart da v7 olmalı; yükleme sonrası `build/YUKLEME_SHA256.json` notlara eklenir.

## Kaynağın yeri

```
firmware/hoverboard_foc/
├── README.md              ← bu dosya
└── firmware_tank_v7/      ← kullanıcının teslim klasörü (README_TR.md, build_firmware.py,
                              test_firmware_host.py, KAYNAK_SHA256.json, firmware/)
```

- Klasör büyük (açılmış ~90 MB; çoğu STM32 HAL/CMSIS sürücüleri ve PDF dokümanlar).
  **Önerilen:** firmware'i kendi git reposunda tut, buraya `git submodule` olarak ekle.
  Doğrudan kopyalanacaksa PDF/PPTX dosyaları için Git LFS kullan.
- Sürüm düzeni (kullanıcının mevcut alışkanlığı korunur): her sürüm ayrı klasör (`firmware_tank_v7`,
  `firmware_tank_v8` …), eski sürüm değiştirilmez, `KAYNAK_SHA256.json` ile kaynak özetleri tutulur.
- Lisans: EFeru firmware'i GPLv3. Bu kartlar yalnızca geliştirme donanımı; ürünle dağıtılırsa kaynak
  paylaşma yükümlülüğü doğar.

## v7 ayar özeti (kaynak: `firmware_tank_v7/firmware/Inc/config.h`, `Inc/rover_profile.h`)

| Ayar | v7 değeri | Yazılıma etkisi |
|---|---|---|
| Varyant | `VARIANT_USART` (platformio.ini) | Seri kontrol |
| Port | USART2 (sol/uzun kablo), 115200 8N1, kontrol + geri bildirim | Profil `drive.boards[*]` |
| Protokol | TX 10 B `0xABD2`, RX 24 B `0xABD3`, XOR checksum | Codec (T-011) |
| Kontrol tipi | FOC | — |
| Varsayılan mod | VLT; komut başına `ctrlMod` ile 1=VLT 2=SPD 3=TRQ | Otonomi SPD gönderir |
| Girdi aralığı | ±2000 | `command_range` |
| `TANK_STEERING` | Kapalı; karıştırıcı katsayıları 1.0 | Codec ters karıştırma yapar (`mixing: firmware_mixer`) |
| `N_MOT_MAX` | 1000 (SPD nominal ölçeği) | 1 birim ≈ 1 rpm varsayımı |
| `I_MOT_MAX` / `I_DC_MAX` | 25 A / 35 A | Status bitleri |
| `SERIAL_TIMEOUT` | 160 döngü ≈ 0.8 s → OPEN_MODE (serbest dönüş) | F-05 |
| `INACTIVITY_TIMEOUT` | 8 dk → kart kendini kapatır | F-19 |
| Aşırı sıcaklık | 60 °C bip, 65 °C kapanma | F-09 |
| Batarya | 10S, 3.37 V/hücre kapanma | F-08 |
| `STANDSTILL_HOLD_ENABLE` | Açık — bayraksız sıfır komut = aktif tutuş | Sıfır hız = fren |
| `ENABLE_ODOMETRY` | Kapalı | Odometri rpm entegrasyonuyla (kaba) |
| Bloke rotor hatası | Kapalı | Yazılımda takılma tespiti (F-18) |

## Otonomi için v8 önerileri

Kullanıcı onayıyla, **v7'ye dokunmadan** yeni `firmware_tank_v8/` klasöründe. Öncelik sırasıyla:

1. **`SERIAL_TIMEOUT` 160 → 40** (≈0.2 s). Jetson çökerse araç 0.8 s yerine 0.2 s sonra güç keser.
2. **İnaktivite kapanmasını otonomiye uygun hâle getir.** Seçenek A: geçerli seri komut geldikçe
   inaktivite sayacını sıfırla (Jetson yaşıyorsa kart kapanmaz; Jetson ölürse 8 dk sonra yine kapanır).
   Seçenek B: süreyi çok uzat. A önerilir.
3. **`ENABLE_ODOMETRY` aç** → geri bildirime hall sayaçları eklenir (28 bayt). Tur başına ~90 adım
   çözünürlük, rpm entegrasyonundan çok daha iyi odometri. Codec iki düzeni de destekler
   (`feedback_layout: v7_24 | v7_odom_28`).
4. (Opsiyonel) Geri bildirim periyodunu sabitle (ör. her 4 döngüde bir = 50 Hz) — Jetson tarafında
   zamanlama öngörülebilir olur.

`TANK_STEERING` açmaya **gerek yok**: karıştırıcı katsayıları 1.0 olduğu için ters karıştırma tam ve
mevcut manuel sürüş kodu bozulmaz.

## Claude Code kuralları (bu klasör için)

- Firmware'i **sen yüklemezsin**. Derleme: `python3 firmware_tank_vX/build_firmware.py --toolchain <ARM-GNU/bin>`;
  yükleme (ST-Link) kullanıcıdadır.
- Değişiklik = yeni sürüm klasörü + `README_TR.md`'de değişiklik listesi + `test_firmware_host.py`
  güncellemesi + `KAYNAK_SHA256.json`. Eski sürüm klasörü değiştirilmez.
- Protokolü değiştiren her firmware değişikliği aynı commit'te `docs/hardware/hoverboard_protokol.md`,
  codec golden vector'leri ve profil `drive.firmware.protocol` ile birlikte güncellenir.
- `hover_diag.py` / `hover_mode_switch.py` eski protokoldedir (0xABCD); referans alma.
