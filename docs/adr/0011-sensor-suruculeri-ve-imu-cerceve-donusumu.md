# 0011 · Sensör sürücüleri (`rplidar_ros`, `realsense2_camera` apt) ve IMU optik→REP-103 adaptörü

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-04
- **İlgili görevler:** T-016 (etkilenen: T-018, T-019, T-061)

## Bağlam
T-016'da RPLIDAR A1M8 ve Intel RealSense D435i'nin ROS 2 Jazzy + JetPack 7.2.1 (Jetson Orin Nano)
üzerinde sözleşme topic'lerine (`contracts/topics.yaml`) bağlanması için üç mimari karar gerekiyor:
1. RPLIDAR A1M8 için `rplidar_ros` mı yoksa `sllidar_ros2` mi kullanılacak?
2. RealSense (`librealsense2` + `realsense2_camera`) resmi `apt` paketinden mi yoksa CUDA etkin
   kaynak derlemesinden mi çalıştırılacak?
3. `realsense2_camera` birleşik IMU verisini kamera optik çerçevesinde (`camera_imu_optical_frame`:
   x sağ, y aşağı, z ileri; dururken `a_y ≈ -9.81 m/s²`) yayınlarken sözleşme `/sensors/imu/data`
   üzerinde `imu_link` (REP-103: x ileri, y sol, z yukarı; dururken `a_z ≈ +9.81 m/s²`) bekliyor.
   Bu çerçeve dönüşümü nerede ve nasıl yapılacak?

## Karar
1. **Lidar sürücüsü: `rplidar_ros` (Jazzy apt, `2.1.0`)** — `sensors.launch.py` içinde ayrı süreç
   (`rplidar_composition` düğümü) olarak başlatılır ve `scan` çıkışı `/sensors/lidar/scan`'e remap
   edilir. Kamera+IMU container'ından ayrı süreçte çalışması hata yalıtımı sağlar: seri bağlantı
   takılması veya zaman aşımı (`Q-14`) kamera ve IMU akışını kilitlemez ya da düşürmez (canlı Jetson
   denemesinde aynı container'da `rplidar_node` kurucusu takıldığında `realsense2_camera`'nın
   yüklenmesini engellediği gözlemlendi).
2. **RealSense kurulumu: `apt` (`ros-jazzy-librealsense2 2.59.1` + `ros-jazzy-realsense2-camera 4.59.1`)**
   — `sensors_container` (`rclcpp_components`) içinde `realsense2_camera::RealSenseNodeFactory`
   (`publish_tf: false`, `pointcloud.enable: false`, `align_depth.enable: false`, `*_qos: SENSOR_DATA`)
   olarak çalışır.
3. **IMU eksen dönüşümü: `kargo_drivers::ImuOpticalToRep103` composable düğümü** —
   `src/drivers/kargo_drivers` altında saf C++ dönüşüm fonksiyonu + `rclcpp_components` bileşeni
   olarak yazılır; `realsense2_camera` ile aynı `sensors_container` içinde intra-process (sıfır
   kopya) çalışır, `camera_imu_optical_frame` vektörlerini ve `3×3` kovaryans matrislerini
   `imu_link` (REP-103) eksenlerine çevirir ve `kargo_common::qos::sensor_imu()` ile
   `/sensors/imu/data` yayınlar.

## Gerekçe
- **`rplidar_ros` vs `sllidar_ros2`:** `ros-jazzy-sllidar-ros2` resmi ROS 2 Jazzy apt deposunda yok;
  kaynak derlemesi ve ek bakım yükü gerektirir. `ros-jazzy-rplidar-ros` (2.1.0) resmi Jazzy apt
  paketi, `tools/setup_jetson.sh` ile kurulu, `rplidar_ros::rplidar_node` bileşenini sunuyor ve
  A1M8 (`model 0x18`, `fw 1.29`) ile Jetson'da `~7.3 Hz`, `12.0 m` menzil ile doğrulandı.
- **RealSense `apt` vs `kaynak+CUDA`:** D435i stereo derinlik haritasını kendi içindeki D4 ASIC'inde
  hesaplar (Jetson CPU/GPU yükü yok). `librealsense` içindeki CUDA hızlandırması yalnızca host
  tarafındaki `pointcloud` ve `align_depth` filtrelerini hızlandırır; bizim mimarimizde
  `dev_proto_v0` bu ikisini sürücüde kapalı tutar (`pointcloud: false`; seyreltilmiş bulut T-061'de
  `kargo_perception` tarafından üretilecek). `apt` paketi USB 3.0'da tam FPS ve düşük CPU ile
  çalıştığı için kaynak derlemesinin bakım/güncelleme riskini almaya gerek yok.
- **`kargo_drivers::ImuOpticalToRep103`:** `imu_transformer` (`ros-jazzy-imu-transformer`) çalışma
  zamanında `/tf_static` ağacına (`tf2_ros::MessageFilter`) bağımlıdır; araç ölçüleri henüz `TBD`
  iken (`bench` modu, URDF yokken) çalışmaz ve ek üçüncü parti paket bağımlılığı getirir. D435i'nin
  `camera_imu_optical_frame → camera_imu_frame (= imu_link)` dönüşümü montaj açısından bağımsız,
  sabit eksen permütasyonudur (`x = z_opt, y = -x_opt, z = -y_opt`). Aynı container içinde saf C++
  bileşen olarak çalışmak sıfır kopya, 200 Hz'de ihmal edilebilir CPU, sıfır TF bağımlılığı ve
  `kargo_common::qos::sensor_imu()` sözleşme garantisi sağlar.

## Değerlendirilen alternatifler
1. **`sllidar_ros2` kaynak derlemesi** — Resmi Jazzy apt paketi yok; CI ve Jetson'a üçüncü parti
   kaynak bakım yükü ekler. `rplidar_ros` A1M8'de doğrudan çalıştığı için reddedildi.
2. **`librealsense2` CUDA kaynak derlemesi** — Derinlik ASIC'te, `pointcloud`/`align_depth` kapalı;
   JetPack/ROS güncellemelerinde kırılma ve uzun derleme maliyeti gereksiz. İleride sürücü içinde
   `align_depth` veya yoğun `pointcloud` açılırsa yeniden değerlendirilir.
3. **`ros-jazzy-imu-transformer` + geçici statik TF** — `bench` modunda URDF olmadan çalışmaz;
   geçici statik TF eklemek `contracts/tf_tree.yaml` ("her dönüşümün tek yayıncısı URDF") kuralıyla
   çakışma riski doğurur.

## Sonuçlar
- **Kazandıklarımız:** Tek `sensors_container` içinde sıfır kopya sensör hattı, sıfır ek üçüncü
  parti kaynak bağımlılığı, `bench` modunda URDF olmadan bile REP-103 uyumlu `/sensors/imu/data`,
  CI'da donanımsız derlenip birim testi koşulan C++ IMU dönüştürücüsü.
- **Kaybettiklerimiz / riskler:** `rplidar_ros` 2.1.0 dahili `LaserScan` yayıncısının QoS politikası
  sürücüde sabittir; sözleşmeyle fark varsa `T-016` notlarında belgelenir (abonelerimiz
  `BEST_EFFORT` olduğu için her iki tarafla uyumludur). `Q-14` (RPLIDAR motor açıkken seri TX
  komut kaybı) donanım/besleme kaynağı olarak açık kalır ve sürüş öncesi donanımda çözülmelidir.
- **Etkilenen dosyalar/paketler:** `contracts/packages.yaml`, `contracts/plugin_interfaces.yaml`,
  `src/drivers/kargo_drivers`, `src/bringup/kargo_config`, `src/bringup/kargo_bringup`.

## Geri dönüş maliyeti
Düşük — lidar sürücüsü, RealSense kurulumu veya IMU adaptörü profil ve `sensors.launch.py`
değişikliğiyle tüketici düğümlere dokunmadan değiştirilebilir.
