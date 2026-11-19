# Araç Profilleri

Bir profil, **bir aracın donanım gerçeğini** tanımlar. Bringup, profili okuyup hangi eklentilerin
hangi parametrelerle başlatılacağına karar verir. Donanım değişince **kod değil profil** değişir.

| Profil | Durum | Ne |
|---|---|---|
| `dev_proto_v0.yaml` | active | Bugünkü prototip (Orin Nano, A1M8, D435i, 2× hoverboard, keypad, 12 V kilit) |
| `sim.yaml` | active | Gazebo ikizi; `extends: dev_proto_v0` |
| `ecu_v1.yaml` | draft | Nihai araç taslağı (özel ECU, CAN-FD sürücüler, RTK) |

## Kurallar

1. **`extends`**: Bir profil başka bir profili genişletebilir; derin birleştirme yapılır, listeler
   tamamen ezilir (birleştirilmez), `null` verilen anahtar miras alınan değeri siler.
2. **`TBD`**: Bilinmeyen değer. Yükleyici, seçilen **mod** için gerekli bir alanda `TBD` görürse
   başlatmayı açık bir hata ile reddeder (ör. `mode:=navigation` için `wheel_radius_m` zorunlu;
   `mode:=bench` için `wheel_radius_m` henüz gerekmez ama `drive.boards[*].port` gerekir).
3. **`status: draft`** profiller başlatılamaz.
4. **Yetenek kontrolü**: Mod gereksinimleri profilden doğrulanır (ör. `mapping` → lidar `enabled`;
   `mission` → `compartment.lock` tanımlı). Eksikse sessizce eksik çalışmak yerine hata.
5. Birimler alan adında: `_m`, `_mps`, `_rps`, `_s`, `_ms`, `_hz`, `_deg`, `_kg`.
6. **Eklentiye özgü alanlar** yalnızca o eklenti seçiliyse doğrulanır: ör. `drive.firmware` ve
   `drive.boards` yalnızca `HoverboardUartSystem` için, `compartment.lock.gpio_chip/line` yalnızca
   `JetsonGpioLock` için zorunludur. Her eklenti kendi alt şemasını yükleyiciye kaydeder.

## Üst seviye anahtarlar (şema özeti — tam şema T-005'te kod olarak yazılır)

| Anahtar | İçerik |
|---|---|
| `profile` | `id`, `description`, `status` |
| `compute` | Modül, JetPack, güç modu, hızlandırıcı listesi, `cuda` |
| `mechanics` | Sürüş tipi, teker yarıçapı, iz genişliği, dingil mesafesi, kütle, footprint |
| `limits` | Hız/ivme üst sınırları |
| `drive` | Donanım eklentisi, controller, kontrol frekansı, teker joint'leri, kart/bus/düğüm eşlemesi, firmware ayarları, odometri çarpanları |
| `sensors` | `lidar`, `depth_camera`, `imu`, `gnss`, `range_sensors` — her biri `enabled`, `driver/model`, bağlantı, `frame_id`, `mount` |
| `perception` | Tespit backend'i, model, frekans |
| `compartment` | `lock` ve `lid_sensor` backend'leri ve parametreleri |
| `access` | Kimlik sağlayıcıları listesi, PIN uzunluğu, deneme sınırı |
| `hmi` | Keypad, ekran, buzzer |
| `safety` | E-stop, komut zaman aşımı, heartbeat, topic watchdog'ları, degraded limitleri |
| `mcu_link` | (P8) MCU, taşıyıcı, heartbeat |
| `connectivity` | Wi-Fi/LTE, uzak izleme, filo bağlantısı |
