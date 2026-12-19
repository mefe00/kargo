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

## Üst seviye anahtarlar (şema özeti — tam şema: `kargo_config/profile_schema.py`)

| Anahtar | İçerik |
|---|---|
| `profile` | `id`, `description`, `status` |
| `clock` | `use_sim_time` — gerçek donanım eklentisiyle `false`, Gazebo ile `true` zorunlu (donmuş `/clock` watchdog'ları durdurur) |
| `compute` | Modül, JetPack, güç modu, hızlandırıcı listesi, `cuda` |
| `mechanics` | Sürüş tipi, teker yarıçapı/genişliği, iz genişliği, dingil mesafesi, gövde kutusu (`body_size_m`, `body_center_x_m`, `body_ground_clearance_m`), kütle, footprint |
| `limits` | Hız/ivme üst sınırları |
| `drive` | Donanım eklentisi, controller, kontrol frekansı, teker joint'leri, kart/bus/düğüm eşlemesi, firmware ayarları, odometri çarpanları |
| `sensors` | `lidar`, `depth_camera`, `imu`, `gnss`, `range_sensors` — her biri `enabled`, `driver/model`, bağlantı, `frame_id`, `mount` (`imu.mount` yalnızca ayrı kartlı IMU için) |
| `perception` | Tespit backend'i, model, frekans |
| `compartment` | `mount` + `size_m` (hazne geometrisi, `compartment_link`), `lock` ve `lid_sensor` backend'leri ve parametreleri |
| `access` | Kimlik sağlayıcıları listesi, PIN uzunluğu, deneme sınırı |
| `hmi` | Keypad, ekran, buzzer |
| `safety` | E-stop, komut zaman aşımı, heartbeat, topic watchdog'ları (`timeout_s`, `recovery_s`, `reaction` üçü de zorunlu), degraded limitleri |
| `mcu_link` | (P8) MCU, taşıyıcı, heartbeat |
| `connectivity` | Wi-Fi/LTE, uzak izleme, filo bağlantısı |

## Doğrulama (T-005)

Launch'tan önce profil × saha × mod birleşimi kontrol edilir; hata varsa başlatma reddedilir (F-17).

```bash
ros2 run kargo_config validate --profile dev_proto_v0 --site lab --mode bench
ros2 run kargo_config validate --profile dev_proto_v0 --mode bench --checklist   # TBD → hangi modu blokluyor
ros2 run kargo_config validate --profile sim --site sim_campus --mode teleop --print-params
ros2 run kargo_config validate_all --config-dir src/bringup/kargo_config            # CI kapısı: tüm profil × saha × mod (T-007)
```

Çıkış kodu: `0` geçerli, `1` reddedildi, `2` hatalı komut satırı. Her hata alan yolunu ve değerin
geldiği dosyayı yazar: `ERROR sensors.lidar.driver: is TBD; mode 'bench' needs it (...) [profiles/dev_proto_v0.yaml]`.

`--checklist` "donanım gelince doldurulacaklar" listesidir: her `TBD` alanı ve onun yüzünden
başlayamayan modlar.

### Mod → alt sistem → zorunlu alanlar (`kargo_config/modes.py`)

| Mod | Alt sistemler | Bu modda TBD olamayanlar (özet) |
|---|---|---|
| `bench` | platform, sensors, safety, diagnostics | `drive.*` + seçili sürüş eklentisinin alanları, açık sensörlerin sürücüsü, tüm `limits` ve `safety` alanları, E-stop algılama eklentisinin alanları, `clock` |
| `teleop` | bench + teleop | + kinematik: `wheel_radius_m`, `track_width_m`, `drive.odometry` |
| `mapping` | teleop + estimation + slam | + lidar açık olmalı; `lidar.revision`, `lidar.mount`, `lidar.range_m`, `footprint_m`; **saha** |
| `navigation` | bench + estimation + localization + navigation | + kinematik, lidar geometrisi, `footprint_m`, derinlik kamerası `mount`, açıksa dedektör; sahada **kayıtlı harita dosyası** |
| `mission` | navigation + compartment + access + mission | + kilit ve kapak eklentileri, kimlik sağlayıcıları, keypad; sahada istasyon pozları, en az bir `base` ve bir `dropoff` |

Bench'te kinematik istenmez (kural 2): tekerlekler havadayken teker ölçüsü bilinmeden test yapılabilir.
Bu yüzden `diff_drive_controller` parametreleri bench'te üretilmez.

### Eklenti kayıt defteri (`kargo_config/plugins.py`)

Her eklenti (`HoverboardUartSystem`, `JetsonGpioLock`, `rplidar_ros`, ...) kendi zorunlu alanlarını
ve çapraz kurallarını (ör. kartlar her tekeri tam bir kez sürmeli; kilit darbesi `max_on_ms`'i
aşamaz) burada bildirir. Yalnızca **seçili ve o modda çalışan** eklentinin alanları zorunludur;
bu sayede `sim`, `dev_proto_v0`'dan miras kalan `compartment.lock.gpio_chip: TBD`'ye rağmen
`MockLock` ile geçerlidir. Yeni eklenti: `PLUGINS` listesine ekle, `contracts/plugin_interfaces.yaml`'a
yaz (test ikisini karşılaştırır), sim/mock karşılığını ver.

### Güvenlik politikası (`params/validation_policy.yaml`)

Araç değeri değil, "bunun dışı güvenlik katmanını fiilen kapatır" sınırları. Dosyanın kendisi de
doğrulanır: NaN/inf, bilinmeyen anahtar veya profilde olmayan bir alana sınır → doğrulayıcı hiç
çalışmaz (sessizce kapanan bir kontrol olmasın).

- `bounds`: alan → aralık. Örn. `safety.cmd_timeout_s ≤ 0.5`, `safety.heartbeat_hz ≥ 20` ve
  `drive.control_rate_hz ≥ 20` (sözleşmedeki `rate_hz.min`, testle karşılaştırılır),
  `limits.max_linear_mps ≤ 1.5`, `limits.max_angular_rps ≤ 1.2`.
- `cmd_timeout_min_heartbeat_periods: 3`: tek gecikmiş mesaj aracı dur-kalk yaptırmasın.
- `watchdog_bounds`: her watchdog için `timeout_s ≤ 1.0`, `recovery_s ≤ 5.0`.
- `required_watchdogs`: hata matrisinin istediği watchdog'lar (F-01 lidar `stop`, `timeout ≤ 0.5`,
  `recovery ≥ 2.0`; F-02 derinlik `degraded`; F-03 odometri `fault`). Alt profil bunları silemez
  veya gevşetemez; daha sıkı tepki serbest (`degraded < stop < fault`).

Profil içi tutarlılık: `degraded_max_linear_mps` ve `teleop_max_linear_mps` ≤ `max_linear_mps`
(her modda), fren ivmesi ≥ hızlanma ivmesi. `limits`, `safety` ve `clock` altında bilinmeyen anahtar
**hata**dır (ör. `max_liner_mps` yazım hatası ebeveynin değerini sessizce geçerli bırakmasın).

### Gerçek araç kuralları

Sürüş eklentisi gerçek donanımsa (`HoverboardUartSystem`, `CanFdMotorSystem`):
- Güvenlikle ilgili slotlarda (lidar, derinlik, IMU, E-stop algılama, kilit, kapak, keypad) mock/sim
  eklenti yasak: `MockLidSensor` kapak hep "kapalı" der. `mock` dedektör serbest (yalnızca öneri verir).
- `bench` dışındaki her modda araç zemindedir: `safety.estop.hardware` `none` veya `planned_*`
  olamaz (E-1: fiziksel E-stop ilk zemin sürüşünden önce), `safety.estop.sense` ve
  `sensors.imu.source` `none` olamaz (F-12, F-13).
- `clock.use_sim_time: false` zorunlu.

`diff_drive_controller`'ın `cmd_vel_timeout`'u bilerek `safety.cmd_timeout_s` ile aynıdır: arbiter
50 Hz sürekli yayınladığı için diff_drive'ın gördüğü mesaj yaşı ~20 ms'dir; bu zaman aşımı yalnızca
arbiter ölürse devreye giren ikinci savunma hattıdır. İvme sınırı diff_drive'a verilmez (rampa tek
yerde, arbiter'da; ADR-0004): verilseydi control_toolbox yavaşlamayı da hızlanma değerine eşitler ve
arbiter'ın fren rampasını yarıya indirirdi.

### Montaj referansı ve URDF (`kargo_config/description.py`, ADR-0010)

Bütün `mount` değerleri **base_link'e göredir**:
- base_link dört tekerin ortasında, aks hattındadır.
- `xyz` metre, `rpy` radyan (URDF sabit eksen roll-pitch-yaw).
- Ölçerken: **z = yerden yükseklik − `wheel_radius_m`**.
- Kamera montajı `camera_link` içindir (D435i'de derinlik orijini).

URDF bir şablondur; ölçüleri bu profilden alır:
- `load_description_args(profile)` xacro argümanlarını üretir.
- Geometri alanlarından biri TBD ise hepsini tek listede reddeder.
- Sensörün kendi iç geometrisi (D435i IMU noktası, gövde ölçüsü) `params/sensor_models.yaml`'dadır.
  Bunlar veri sayfası sabitleridir, araç ölçüsü değildir.

IMU kaynağı değiştirilebilir:
- Kamera içindeki IMU (`depth_camera`, sim'de `gazebo_imu`) için `imu_link` pozu kameradan hesaplanır.
- Ayrı bir kart (`ecu`, ileride Pixhawk) `sensors.imu.mount` ister.

Bu geometri alanları `mapping`/`navigation`/`mission`'da zorunludur (`modes.ROBOT_DESCRIPTION`):
TF'i EKF, tarama eşleme ve costmap kullanır. `sim.yaml`'daki NOMİNAL değerler tahmindir.
Gerçek ölçüler `dev_proto_v0`'a girilince o satırlar silinir.

```bash
ros2 launch kargo_bringup display.launch.py profile:=sim foxglove:=true   # kargo_description/README.md
```

### Parametre üretimi (`kargo_config/params.py`)

Saf fonksiyonlar: `controllers_params` (controller_manager + diff_drive_controller),
`lidar_params`, `depth_camera_params`, `motion_arbiter_params`. Hepsi birden: `all_params(config)`;
yalnızca `load_validated()`/`ensure_valid()` dönüşü (`ValidatedConfig`) kabul edilir, böylece
launch doğrulanmamış veya taslak bir profil için parametre üretemez.
Eksik/TBD/NaN/bool girdi varsayılan değerle doldurulmaz, `ConfigError` fırlatır. Ondalık değerler
her zaman `float` üretilir (rclcpp, double parametreye tam sayı verilirse düğümü başlatmaz).
`TBD` büyük/küçük harf duyarsızdır (`tbd` de TBD sayılır).

### T-018 sağlık izleme

`safety.health` kart ve işlemci sıcaklık sınırlarını, sıkışma süresini, akım ve
teker hız eşiklerini ve milisantigrat sıcaklık dosyasını seçer. Simülasyonun
sıkışma değerleri yalnız hata enjeksiyonu içindir. Gerçek profilde ölçülmeyen
değerler TBD kalır. `health_monitor_params` eksik veya tanınmayan izleyici
girdilerini reddeder. IMU montajı URDF ile aynı geometri hesabından gelir.
`fault:` önekli SafetyState tetikleyicileri system_state içinde FAULT mandalını
etkinleştirir. Operatör sıfırlaması gereklidir.
