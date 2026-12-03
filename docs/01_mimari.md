# 01 · Yazılım Mimarisi

> **30 saniyelik anlatım:** Sistem sabit bir **çekirdek** (sözleşmeler + ortak kütüphane + güvenlik
> katmanı + başlatma düzeni) ve bu çekirdeğe takılan **eklentilerden** (sürücüler, algılama
> backend'leri, kimlik doğrulama sağlayıcıları) oluşur. Hangi eklentilerin çalışacağını bir **araç
> profili** (YAML) seçer; nerede çalışılacağını bir **saha dosyası**, ne yapılacağını bir **mod**
> belirler. Donanım değişince kod değil profil değişir. Motorlara tek bir kapıdan (motion arbiter)
> komut gider ve o kapı varsayılan olarak kapalıdır.

## 1. Tasarım hedefleri (kullanıcı gereksinimlerinden)

| # | Hedef | Mimarideki karşılığı |
|---|---|---|
| H1 | Modül sök-tak, mimariyi baştan yazmadan büyüme | Sözleşme odaklı tasarım + eklenti noktaları + araç profili (§3, §5) |
| H2 | Donanım hâkimiyeti, cihazlardan maksimum verim | Hesaplama haritası, GPU/VIC/DLA ataması, QoS ve composable node kuralları (`03`) |
| H3 | Düzenli dosya yapısı | Katman = dizin; her paketin tek sorumluluğu (`contracts/packages.yaml`) |
| H4 | Failsafe için ayrı yer | `src/safety` + katmanlı güvenlik + hata matrisi (`05`) |
| H5 | Sürücüler ayrı yerde, kolay ekleme/çıkarma | `src/platform/kargo_hardware`, `src/drivers`, `/new-driver` skill'i |
| H6 | Başkasına / başka bir AI'a kolay anlatım | Bu doküman, ADR'ler, makinece okunur `contracts/` ve `backlog.yaml` |
| H7 | Hızlı MVP | MVP kapsamı iç mekân + mevcut donanım; gelecek yalnızca **arayüz** olarak tasarlandı |

## 2. Katmanlar

```
 L6  Görev        kargo_mission (teslimat FSM)  ·  kargo_compartment (hazne + kimlik doğrulama)
 L5  Navigasyon   kargo_navigation (Nav2: planlayıcı, kontrolcü, costmap, BT, istasyonlar)
 L4  Algılama     kargo_perception (derinlik → engel, tespit, QR)          ← GPU/VIC
 L3  Kestirim     kargo_localization (EKF, AMCL / SLAM Toolbox, ileride GNSS)
 L2  Platform     kargo_description (URDF/TF) · kargo_hardware (ros2_control) · kargo_drivers
 L1  Taşıma       UART / USB / GPIO / (ileride) SPI · Ethernet · CAN-FD — protokol codec'leri
 L0  Firmware     hoverboard FOC firmware'i (bugün) · STM32 ECU + BLDC sürücüler (ileride)
 ───────────────────────────────────────────────────────────────────────────────────────────
 Dikey (her katmanı kesen):
   GÜVENLİK   kargo_safety (motion_arbiter, health_monitor, system_state)  ← kendi sürecinde
   ÇEKİRDEK   contracts/ · kargo_interfaces · kargo_common
   DÜZEN      kargo_bringup (launch, lifecycle) · kargo_config (profil × saha × mod)
   İKİZ       kargo_sim (Gazebo Harmonic) — her donanımın sim/mock karşılığı
```

**Bağımlılık yönü tek yönlüdür:** üst katman alt katmana bağımlı olabilir, tersi asla.
`kargo_safety` yalnızca çekirdeğe bağımlıdır; navigasyon veya algılama çökse bile çalışır.

## 3. Çekirdek ve eklentiler

### Çekirdek (nadiren değişir, değişirse ADR)
- `contracts/topics.yaml`, `tf_tree.yaml`, `qos_profiles.yaml`, `plugin_interfaces.yaml`, `packages.yaml`
- `kargo_interfaces` — projeye özgü msg/srv/action tanımları
- `kargo_common` — QoS presetleri, topic watchdog, parametre/birim yardımcıları
- `kargo_safety` — hareket yetkisi ve sistem durumu
- `kargo_bringup` + `kargo_config` — profil/saha/mod ile sistemi birleştiren düzen

### İki tür eklenti noktası

| Tür | Nasıl takılır | Örnekler |
|---|---|---|
| **Düğüm seviyesi** (topic sözleşmesi) | Sözleşme topic'ini üreten herhangi bir düğüm. Profil hangi düğümün başlatılacağını seçer. Dil bağımsız. | Lidar sürücüsü, IMU kaynağı, kimlik bilgisi sağlayıcıları (keypad PIN, QR okuyucu) |
| **Sınıf seviyesi** (pluginlib) | Aynı süreç içinde, ortak bir C++ temel sınıfın implementasyonu. Profil sınıf adını verir. | ros2_control donanımı, Nav2 planlayıcı/kontrolcü/costmap katmanları, `LockBackend`, `DetectorBackend` |

Tam liste ve mevcut/gelecek implementasyonlar: `contracts/plugin_interfaces.yaml`.

**Örnek — lidar değişimi:** RPLIDAR A1M8 yerine dış mekân lidarı gelirse: yeni sürücü düğümü
`/sensors/lidar/scan` sözleşmesine remap edilir, profilde `sensors.lidar.driver` değişir. Nav2,
AMCL, collision monitor, health monitor **hiç değişmez**. Nihai araçta lidar yerine yalnızca kamera
seçilirse, derinlikten üretilen sanal tarama da aynı sözleşmeyi besleyebilir.

**Örnek — motor sürücü değişimi:** Hoverboard kartları → kendi CAN-FD BLDC sürücüleriniz:
`kargo_hardware/HoverboardUartSystem` yerine `kargo_hardware/CanFdMotorSystem` (aynı
`SystemInterface`). `diff_drive_controller` ve üstündeki her şey aynı kalır.

## 4. Veri akışı

```mermaid
flowchart LR
  subgraph SENS[Sensörler]
    LID[Lidar sürücüsü] -->|/sensors/lidar/scan| X1(( ))
    RS[RealSense D435i] -->|/sensors/depth/*\n/sensors/color/*\n/sensors/imu/data| X2(( ))
  end
  subgraph PLAT[Platform - ros2_control]
    HW[HoverboardUartSystem] <--> DDC[diff_drive_controller]
    DDC -->|/platform/odom/wheel| X3(( ))
  end
  X3 --> EKF[EKF local]
  X2 --> EKF
  EKF -->|TF odom→base_footprint| LOC
  X1 --> LOC[AMCL / SLAM Toolbox]
  LOC -->|TF map→odom| NAV
  X1 --> NAV[Nav2]
  X2 --> PER[kargo_perception] -->|engeller, kişiler| NAV
  NAV -->|/cmd_vel/nav| ARB
  TEL[teleop] -->|/cmd_vel/teleop| ARB
  MIS[kargo_mission] -->|NavigateToPose / GoToStation| NAV
  MIS <-->|hazne servisleri| CMP[kargo_compartment]
  HM[health_monitor] -->|/safety/state| ARB
  ARB[motion_arbiter] -->|/platform/cmd_vel| DDC
```

### Hareket komut zinciri (tek yol)

```
Nav2 controller_server → velocity_smoother → collision_monitor ──► /cmd_vel/nav ─────┐
teleop_twist_joy (deadman tuşlu) ─────────────────────────────────► /cmd_vel/teleop ──┤
kargo_mission (hassas yanaşma vb.) ───────────────────────────────► /cmd_vel/mission ─┤
                                                                                       ▼
        kargo_safety/motion_arbiter
          1) öncelik (aktif moda göre, ADR-0012): MANUAL → yalnızca teleop; AUTONOMOUS / DEGRADED → mission > nav
          2) tazelik: kaynağın son mesajı < cmd_timeout ise geçerli (gelecek damga reddedilir, F-16)
          3) durum kapısı: SystemState ∈ {MANUAL, AUTONOMOUS, DEGRADED} ve SafetyState ∈ {OK, SLOW} (tazelik < state_timeout_s, F-20)
          4) hız sınırı: min(profil, saha bölgesi, mod/degraded, SafetyState, /safety/speed_limit ≥ taban); açısal hız orantılı sınırlanır
          5) rampa: ivme sınırı (fren daha dik; ESTOP'ta anında sıfır)
          6) heartbeat yayını (ileride MCU bu heartbeat'i izler)
                                                                                       ▼
                                                         /platform/cmd_vel (TwistStamped)
                                                                                       ▼
        diff_drive_controller (4 teker, skid-steer: her tarafta 2 teker) → teker hızları (rad/s)
                                                                                       ▼
        HoverboardUartSystem::write() → codec → UART ×2 → hoverboard kartları (firmware timeout'lu)
```

Neden böyle? Güvenlik kararını tek bir küçük, test edilebilir düğümde toplamak; "kim motoru
sürüyor?" sorusunun her zaman tek cevabı olması. Ayrıntı: ADR-0004, `05_guvenlik.md`.

## 5. Konfigürasyon modeli: Profil × Saha × Mod

```bash
ros2 launch kargo_bringup robot.launch.py profile:=dev_proto_v0 site:=lab mode:=mission
```

| Eksen | Soru | Dosya | Örnek |
|---|---|---|---|
| **Profil** | Araçta *ne* var, nasıl bağlı? | `kargo_config/profiles/<id>.yaml` | `dev_proto_v0`, `sim`, `ecu_v1` |
| **Saha** | *Nerede* çalışıyoruz? | `kargo_config/sites/<id>/site.yaml` (+ haritalar, maskeler) | `lab`, `marmara_maltepe` |
| **Mod** | *Ne* yapıyoruz? | launch argümanı | `bench`, `teleop`, `mapping`, `navigation`, `mission` |

Parametre birleştirme sırası (sonraki öncekini ezer):
`kargo_config/params/base/*.yaml` → profilden türetilen parametreler → saha üzerine yazmaları → launch argümanları.

| Mod | Başlatılan alt sistemler |
|---|---|
| `bench` | platform (ros2_control) + sensörler + güvenlik + diagnostics |
| `teleop` | bench + teleop |
| `mapping` | teleop + local EKF + SLAM Toolbox (mapping) |
| `navigation` | bench + local EKF + lokalizasyon (kayıtlı harita) + Nav2 |
| `mission` | navigation + kargo_compartment + kimlik sağlayıcıları + kargo_mission |

## 6. Süreç ve yürütme modeli

Hata izolasyonu ve performans dengesi için başlangıç gruplaması (ölçümle revize edilir):

| Süreç | İçerik | Neden ayrı |
|---|---|---|
| `controller_manager` (ros2_control_node) | Donanım eklentisi + controller'lar | Kontrol döngüsü kendi thread'inde, (ileride) RT öncelikli |
| `sensors_container` (component container) | RealSense + derinlik işleme + (composable ise) lidar | Intra-process ile sıfır kopya görüntü aktarımı |
| `nav2_container` | Nav2 sunucuları (`use_composition`) + AMCL | Nav2'nin önerdiği yapı, daha az süreç |
| `estimation` | robot_localization EKF | Basit, hafif |
| `safety` | motion_arbiter + health_monitor + system_state | **Ağır süreçlerden izole**: algılama çökse bile çalışır |
| `perception_container` | Tespit backend'i (GPU) | Ağır ve çökebilir; güvenliği etkilememeli |
| `mission` | mission_manager (Python), compartment_manager (C++), kimlik sağlayıcıları | Yavaş değişen iş mantığı |

- **Lifecycle:** Sürücüler ve çekirdek düğümler `rclcpp_lifecycle` düğümüdür (unconfigured →
  inactive → active). Başlatma sırası ve "biri çökerse" tespiti `nav2_lifecycle_manager`
  örnekleriyle yönetilir (platform, navigation, mission için ayrı yöneticiler).
- **Executor:** Varsayılan `MultiThreadedExecutor` + callback grupları. `EventsExecutor` ölçümle
  denenecek optimizasyon adayıdır, varsayılan değildir.
- **Ağ:** DDS keşfi araç içinde yerel tutulur (`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`).
  Uzaktan izleme Wi-Fi üzerinden **foxglove_bridge** (WebSocket) ile yapılır. (ADR-0006)

## 7. Kestirim (lokalizasyon) stratejisi

| Faz | odom → base_footprint | map → odom | Harita |
|---|---|---|---|
| MVP (iç mekân / gölgeli alan) | Local EKF: teker odometrisi + IMU jiroskop (D435i) | AMCL (temel) veya SLAM Toolbox lokalizasyon modu — bag üzerinde A/B testiyle seçilir (T-032) | SLAM Toolbox ile çıkarılan 2D harita |
| İleri (dış mekân) | Local EKF (+ görsel odometri adayı: Isaac ROS cuVSLAM) | Global EKF + `navsat_transform` (RTK GNSS) | Bölge bazlı haritalar + rota grafiği |
| Bölge geçişi | — | Bölge yöneticisi: bina içi harita ↔ dış mekân GNSS | `site.yaml` → `zones` |

Neden MVP'de dış mekân yok? RPLIDAR A1M8 doğrudan güneş ışığında güvenilir çalışmaz ve açık
alanda 12 m menzil SLAM için yetersiz kalır; elimizde GNSS de yok. (ADR-0007)

## 8. Görev katmanı

Navigasyon seviyesinde **Nav2 Behavior Tree** (yaya ortamına uygun: agresif kurtarma yerine
bekle-yeniden planla), görev seviyesinde **açık sonlu durum makinesi** (ADR-0005):

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> LOADING: görev atandı + kurye doğruladı
  LOADING --> DEPARTING: kapak kapalı ∧ kilitli
  LOADING --> IDLE: zaman aşımı / iptal
  DEPARTING --> EN_ROUTE
  EN_ROUTE --> AWAITING_PICKUP: hedefe varıldı
  EN_ROUTE --> BLOCKED: yol tıkalı > T_block
  BLOCKED --> EN_ROUTE: yol açıldı / yeni rota
  BLOCKED --> RETURNING: operatör kararı
  AWAITING_PICKUP --> UNLOADING: alıcı doğruladı
  AWAITING_PICKUP --> RETURNING: zaman aşımı (paket içeride)
  UNLOADING --> RETURNING: kapak kapalı ∧ kilitli
  RETURNING --> IDLE: üsse varıldı
  EN_ROUTE --> FAULT: güvenlik olayı
  FAULT --> IDLE: operatör reset
```

Görev katmanı **asla doğrudan motor sürmez**; Nav2 aksiyonları ve hazne servisleri üzerinden
çalışır. Güvenlik katmanı her durumda görev katmanını ezebilir.

## 9. Gözlemlenebilirlik

- `diagnostics` (her sürücü `diagnostic_updater` ile) → `diagnostic_aggregator` → health_monitor.
- Kayıt: rosbag2 + MCAP. "Kara kutu": son N saniyeyi tutan döngüsel kayıt, güvenlik olayında diske
  yazılır (T-070).
- Canlı izleme: Foxglove (uzak), RViz2 (geliştirme makinesinde).
- Performans: tegrastats, ros2_tracing, Nsight Systems; bütçeler `params/budgets.yaml`.

## 10. Genişletme tarifleri

**Yeni sensör eklemek** → `/new-driver <ad>`:
1. Sözleşmede uygun topic var mı? Yoksa ekle (ADR).
2. Sürücüyü yaz veya mevcut ROS sürücüsünü wrapper launch ile sözleşmeye remap et.
3. Profil şemasına anahtar ekle, mock/sim karşılığını yaz.
4. Tüketiciler (Nav2 costmap kaynakları vb.) gerekiyorsa **parametreyle** yeni topic'i dinler.

**Bir donanımı sökmek** → profilde `enabled: false`. Bağımlı alt sistemler profil yükleyicinin
yetenek kontrolüyle (ör. "lokalizasyon lidar istiyor") başlangıçta açık hata verir; sessizce
eksik çalışmaz.

## 11. MVP → nihai araç geçişi

| Bileşen | MVP (dev_proto_v0) | Nihai (ecu_v1) | Yazılımda değişen |
|---|---|---|---|
| Bilgisayar | Orin Nano devkit | Orin NX modülü, özel ECU üzerinde | Profil `compute`; DLA/NVENC backend'leri açılır |
| Motor sürme | 2× hoverboard kartı (UART) | 4× kendi BLDC sürücünüz (CAN-FD) | Yeni `SystemInterface` eklentisi |
| Gerçek zamanlı güvenlik | Firmware seri timeout + Jetson | STM32 ECU: heartbeat watchdog, ToF, E-stop algılama | `kargo_link` köprüsü + ECU firmware'i |
| IMU | D435i dahili IMU | ECU üzerinde 2× IMU | Profil `sensors.imu.source` |
| GNSS | Yok | RTK GNSS | Global EKF + navsat_transform eklenir |
| Lidar/kamera | A1M8 + D435i | Lidar **veya** kamera (karar açık) | Sözleşme aynı; sürücü değişir |
| Kimlik doğrulama | Keypad PIN | QR (ekran/kamera) + PIN | Yeni kimlik sağlayıcı düğümü |
| Haberleşme | Wi-Fi + Foxglove | Wi-Fi/LTE + backend | `kargo_connectivity` eklenir |

Tablodaki hiçbir satır `kargo_navigation`, `kargo_mission` veya `kargo_safety`'nin yeniden
yazılmasını gerektirmez — mimarinin asıl testi budur.
