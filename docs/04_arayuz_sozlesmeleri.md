# 04 · Arayüz Sözleşmeleri

`contracts/` dizini mimarinin **çekirdeğidir**: düğümler birbirini değil, bu sözleşmeleri tanır.
Bu doküman o YAML dosyalarının nasıl okunacağını ve kurallarını anlatır.

| Dosya | İçerik |
|---|---|
| `contracts/topics.yaml` | Her topic/servis/aksiyon: ad, tip, QoS preset, frekans, frame, üretici, tüketiciler, kararlılık |
| `contracts/tf_tree.yaml` | Koordinat çerçeveleri ağacı ve her dönüşümü **kimin** yayınladığı |
| `contracts/qos_profiles.yaml` | İsimlendirilmiş QoS presetleri (kodda `kargo_common::qos::*`) |
| `contracts/plugin_interfaces.yaml` | Eklenti noktaları, temel sınıflar, mevcut/gelecek implementasyonlar |
| `contracts/packages.yaml` | Paketler, sorumlulukları, dil, bağımlılık yönü |

## 1. Topic isimlendirme

```
/sensors/<tür>/...        ham veya sürücü seviyesi sensör verisi      (/sensors/lidar/scan)
/platform/...             hareket donanımı, odometri, motor durumu   (/platform/odom/wheel)
/estimation/...           füzyon çıktıları                            (/estimation/odom/local)
/perception/...           algılama çıktıları                          (/perception/detections)
/cmd_vel/<kaynak>         arbiter'a giden hız istekleri               (/cmd_vel/nav)
/safety/...               güvenlik durumu ve olayları                 (/safety/state)
/system/...               sistem modu, sağlık                         (/system/state)
/compartment/...          hazne durumu ve servisleri
/access/...               kimlik bilgisi girişleri                    (/access/credential)
/mission/...              görev durumu ve aksiyonları
/hmi/...                  insan-makine arayüzü girdileri/çıktıları    (/hmi/keypad/key)
```

- Üçüncü parti düğümlerin varsayılan topic'leri (ör. RealSense'in `/camera/camera/...`)
  **launch'ta remap edilerek** sözleşme adlarına bağlanır. Kaynak kod değiştirilmez.
- Düğüme özel, dışarıya söz verilmeyen topic'ler private ad kullanır: `~/debug/...`.
- Nav2'nin kendi iç topic'leri (costmap'ler, planlar) Nav2 adlarıyla kalır; sözleşmeye yalnızca
  dış dünyaya açılanlar yazılır.

## 2. Çerçeveler ve birimler

- **REP-103**: SI birimleri (m, s, rad, rad/s, m/s²), sağ el kuralı; gövde çerçevesinde x ileri,
  y sol, z yukarı. Optik çerçevelerde (`*_optical_frame`) z ileri, x sağ, y aşağı.
- **REP-105**: `map → odom → base_footprint → base_link`. Her dönüşümün **tek** yayıncısı vardır:
  - `map → odom`: lokalizasyon (AMCL veya SLAM Toolbox; ileride global EKF)
  - `odom → base_footprint`: local EKF (diff_drive_controller'ın `enable_odom_tf` = **false**)
  - `base_footprint → base_link → sensörler`: `robot_state_publisher` (URDF'ten, statik)
- Ayrıntı: `contracts/tf_tree.yaml`.

## 3. Hız komutları

- Tüm hız komutları `geometry_msgs/msg/TwistStamped`. (Jazzy'de `diff_drive_controller`
  stamped girdi bekler; Nav2'de `enable_stamped_cmd_vel: true` — sürüm parametresini doğrula.)
- Zaman damgası **komutun üretildiği an**dır; arbiter bayat komutları buna göre eler.

## 4. QoS presetleri ve uyumluluk

| Preset | Güvenilirlik | Dayanıklılık | Geçmiş | Kullanım |
|---|---|---|---|---|
| `sensor_image` | BEST_EFFORT | VOLATILE | KEEP_LAST 1 | Kamera, derinlik görüntüsü, nokta bulutu |
| `sensor_scan` | BEST_EFFORT | VOLATILE | KEEP_LAST 5 | Lidar taraması, tespitler |
| `sensor_imu` | BEST_EFFORT | VOLATILE | KEEP_LAST 10 | IMU, GNSS, mesafe sensörleri |
| `command` | RELIABLE | VOLATILE | KEEP_LAST 1 | `/cmd_vel/*`, `/platform/cmd_vel` |
| `state_latched` | RELIABLE | TRANSIENT_LOCAL | KEEP_LAST 1 | Durumlar (`/safety/state`, `/system/state`), harita, statik bilgi |
| `events` | RELIABLE | VOLATILE | KEEP_LAST 50 | Tuş basımları, güvenlik olayları, kimlik girişleri |
| `default` | RELIABLE | VOLATILE | KEEP_LAST 10 | Diğer |

**Uyumluluk tuzakları** (en sık yaşanan "topic var ama veri gelmiyor" nedeni):

| Yayıncı | Abone | Sonuç |
|---|---|---|
| RELIABLE | BEST_EFFORT | ✅ çalışır |
| BEST_EFFORT | RELIABLE | ❌ **bağlantı kurulmaz** (ör. RViz'de varsayılan RELIABLE ile görüntü gelmez) |
| TRANSIENT_LOCAL | VOLATILE | ✅ çalışır (geç gelen abone eski mesajı almaz) |
| VOLATILE | TRANSIENT_LOCAL | ❌ bağlantı kurulmaz |

Teşhis: `ros2 topic info -v <topic>` her iki tarafın QoS'unu gösterir.

**Pratik kural:** Sensör verisine abone olan kendi düğümlerimiz BEST_EFFORT abone olur — bu hem
RELIABLE hem BEST_EFFORT yayıncıyla uyumludur. Üçüncü parti üreticilerin (RealSense, lidar sürücüsü,
diff_drive_controller) gerçek QoS'u sözleşmede yazandan farklı olabilir; `contract_test` doğrular.

Neden sensörde KEEP_LAST(1)/BEST_EFFORT? Tüketici yavaşsa eski kareler kuyrukta birikip gecikme
yaratmasın; sistem her zaman **en yeni** veriyi işlesin. Komutlarda ise kayıp kabul edilmez ama
kuyruk da istenmez (KEEP_LAST 1, RELIABLE).

## 5. Projeye özgü arayüzler (`kargo_interfaces`)

Standart mesaj varsa **onu kullan** (`sensor_msgs`, `nav_msgs`, `vision_msgs`, `diagnostic_msgs`,
`sensor_msgs/BatteryState` …). Özel tanımlar yalnızca standart karşılığı olmayanlar içindir:

| Tür | Ad | Amaç |
|---|---|---|
| msg | `SystemState` | Mod (BOOT, IDLE, MANUAL, AUTONOMOUS, DEGRADED, FAULT, ESTOP) + neden |
| msg | `SafetyState` | Seviye (OK, SLOW, STOP, ESTOP), aktif hız sınırı, tetikleyen kaynaklar |
| msg | `SafetyEvent` | Zaman, kaynak, tür, açıklama (kara kutu tetikleyicisi) |
| msg | `SpeedLimitRequest` | Kaynak, önerilen sınır (m/s), geçerlilik süresi |
| msg | `MotorState` / `MotorStateArray` | Teker başına hız, (varsa) akım, sıcaklık, hata bayrakları |
| msg | `KeyEvent` | Tuş, basıldı/bırakıldı, zaman |
| msg | `Credential` | Kaynak (keypad, qr, remote), değer (hash'lenebilir), zaman |
| msg | `CompartmentState` | Kapak (açık/kapalı/bilinmiyor), kilit (kilitli/açık/hata), doluluk (ileride) |
| msg | `DeliveryStatus` | Görev id, FSM durumu, hedef istasyon, kalan süre/mesafe, hata |
| srv | `SetSystemMode` | Operatör mod isteği (MANUAL/AUTONOMOUS/reset) |
| srv | `RequestCompartmentOpen` | Görev katmanının hazne açma isteği (güvenlik kilitleriyle) |
| srv | `SetExpectedCredential` | Görev katmanının o anki geçerli kodu bildirmesi |
| action | `GoToStation` | İstasyon id → Nav2 hedefi (istasyon çözümleme + bekleme davranışı) |
| action | `ExecuteDelivery` | Uçtan uca teslimat: alış istasyonu, teslim istasyonu, kodlar, zaman aşımları |

Değişiklik kuralları: alan **ekleme** geriye uyumludur ama tüm paketler yeniden derlenir; alan
**silme/yeniden adlandırma** ADR gerektirir.
