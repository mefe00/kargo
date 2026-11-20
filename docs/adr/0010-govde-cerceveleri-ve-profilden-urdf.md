# 0010 · Gövde çerçeveleri: base_footprint tabanı, base_link aks hattında, URDF profilden üretilir

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-20
- **İlgili görevler:** T-006; etkilenen: T-011, T-016, T-019, T-020, T-030 (EKF), T-040 (Nav2)

## Bağlam
`contracts/tf_tree.yaml` iki şeyi açık bırakmıştı:
- Nav2'nin `robot_base_frame`'i `base_footprint` mı olacak, `base_link` mi?
- `base_link`'in yüksekliği ve profildeki sensör `mount` değerlerinin hangi çerçeveye göre
  yazıldığı tanımlı değildi.

URDF'in bütün ölçüleri profilden gelmek zorunda (CLAUDE.md §3.2). Gerçek araç ölçüleri henüz yok
(Q-07); kullanıcı tahmini değerleri değiştirilebilir profil değişkenleri olarak istiyor. Jetson'da GUI
olmadığı için görselleştirme Foxglove ile yapılıyor (ADR-0009). Foxglove'a giden köprüde parametre
yetkisi kapalı, bu yüzden model `/robot_description` topic'inden okunuyor.

## Karar
**Zemin düzlemindeki `base_footprint`, Nav2'nin, EKF'nin ve diff_drive_controller'ın taban
çerçevesidir. `base_link` dört tekerin ortasında, aks hattı yüksekliğindedir. Profildeki bütün montaj
konumları `base_link`'e göre yazılır. URDF, profilden saf bir Python fonksiyonuyla
(`kargo_config.description`) üretilen xacro argümanlarıyla oluşturulur.**

Ayrıntı:
1. `base_footprint → base_link` sabittir ve yalnızca `z = mechanics.wheel_radius_m` içerir.
   URDF'in kök link'i `base_footprint`'tir.
2. Montaj referansı `base_link`'tir (`tf_tree.yaml: mount_reference`). xyz [m], rpy [rad] (URDF
   sabit-eksen RPY). Ölçerken z = yerden yükseklik − teker yarıçapı. Kamera montajı `camera_link`
   içindir (D435i'de derinlik orijini).
3. `tf_tree.yaml`'a makinenin okuyacağı `robot_frames` (çocuk → ebeveyn) ve `planned_robot_frames`
   (P8) eklenir. Testler, profilden üretilen URDF'i bunlarla birebir karşılaştırır.
4. `imu_link` her zaman `base_link`'in çocuğudur:
   - IMU başka bir sensörün içindeyse (bugün D435i, sim'de onun ikizi), poz o sensörün IMU
     noktasından hesaplanır.
   - Ayrı bir kart ise (ECU, ileride Pixhawk vb.) poz `sensors.imu.mount`'tan gelir.
   - Kaynak, profilde değiştirilebilir bir eklentidir: MVP'de D435i kullanılır, nihai araçta ECU
     gelince kaynak sökülür.
5. Sensör modellerinin veri sayfası geometrisi (D435i iç çerçeveleri, gövde ölçüleri)
   `kargo_config/params/sensor_models.yaml`'dadır, kaynağıyla birlikte. Araç ölçüsü değildir, modelin
   sabitidir. Bu dosya PCB'deki footprint kütüphanesine benzer.
6. `contracts/topics.yaml`'a `/joint_states` (tek yayıncı: joint_state_broadcaster; yalnızca display
   launch'ında demo yayıncıları) ve `/robot_description` (`state_latched`) eklenir.
7. **Gerçek sürüş eklentisi yalnızca doğrulanmış yapılandırmadan URDF'e girer.**
   - `description_args(ValidatedConfig)` sürüş eklentisini içeren tam URDF'i üretir.
   - Görüntüleme yolu (`display_args`) `<ros2_control>` bloğunu hiç yazmaz. Böylece bir
     controller_manager, doğrulanmamış bir profilden donanım eklentisi yükleyemez (T-006 güvenlik
     incelemesi Ö-1).
8. Katman kuralı: kargo_description (platform) profili bilmez. Profil → argüman çevirisi kargo_config'de
   (bringup) yapılır; `display.launch.py` ikisini birleştiren kargo_bringup'tadır.

## Gerekçe
- **2B navigasyon zemin düzleminde yapılır.**
  - Nav2 footprint poligonu, costmap'teki engel yükseklik filtreleri (`min/max_obstacle_height`) ve
    collision monitor poligonları taban çerçevesinin z = 0 düzlemine göre yorumlanır.
  - Taban zeminde olunca "engel yüksekliği" doğrudan yerden yüksekliktir.
  - `base_link` (aks hattı, z = 8 cm) taban olsaydı zemin noktaları z = −0.08'de kalırdı. Filtre
    eşikleri teker yarıçapına bağımlı olurdu ve teker değişince sessizce kayardı.
- **REP-120, `base_footprint`'i** `base_link`'in zemin izdüşümü olarak tanımlar. Nav2 kurulum
  kılavuzları da yer araçları için `base_footprint` kullanır.
- EKF `two_d_mode` ile z = 0 düzleminde çalışır. `odom → base_footprint` ile tutarlıdır. T-005'te
  `diff_drive_controller` zaten `base_frame_id: base_footprint` üretiyor.
- **base_link aks hattında, dört tekerin ortasında**, çünkü:
  - Skid-steer'in yaklaşık dönme merkezi orasıdır; diff_drive kinematiği taban çerçevesini teker
    merkezlerinin ortasında varsayar.
  - Teker joint'leri `(±wheelbase/2, ±track/2, 0)` gibi yalın değerler alır.
  - Gövde hub motorlu akslara bağlı olduğu için sensörlerin aksa göre konumu teker değişiminden
    etkilenmez.
- **Montaj base_link'e göre**, çünkü ebeveyn çerçeve odur (URDF geleneği). Profil değeri joint
  `origin`'ine dönüşüm yapılmadan girer; hesap hatası ihtimali azalır.
- **Python üreteci (xacro'da hesap yerine):**
  - IMU pozu, kamera montajı ile sensör içi ofsetin birleşimidir (rpy dönüşümü).
  - TBD alanları adıyla raporlamak, kargo_config'in mevcut hata altyapısıyla (F-17) yapılır.
  - Saf fonksiyon pytest ile test edilir; xacro yalnızca şablon olarak kalır.

## Değerlendirilen alternatifler
1. **Nav2 tabanı = base_link** (daha kısa ağaç). Engel yüksekliği ve footprint aks yüksekliğine göre
   yorumlanırdı. Teker yarıçapı değişince filtre eşiklerinin de değişmesi gerekirdi. Reddedildi.
2. **base_link gövde kutusunun geometrik merkezinde.** Gövde ölçüsü (yükseklik, yerden açıklık)
   değişince bütün sensör montajları kayardı. Teker joint'leri de ek bir ofset isterdi. Reddedildi.
3. **Montaj base_footprint'e göre** (z = yerden yükseklik, ölçmesi en kolay). URDF'te ebeveyn
   `base_link` olduğu için her değerden teker yarıçapı çıkarılırdı. Teker değişince yerden yükseklikler
   de değiştiğinden avantaj kalmıyor. Ölçüm ipucu dokümana yazıldı. Reddedildi.
4. **xacro profil YAML'ını doğrudan okusun** (`xacro.load_yaml`). `extends` zincirini ve TBD
   kontrolünü xacro yapamaz; doğrulama iki yerde olurdu. Reddedildi.
5. **realsense2_description makrosu.** Kendi çerçeve adlarını üretiyor (`camera_bottom_screw_frame`,
   `camera_accel_frame`, `camera_gyro_frame`). Sözleşmedeki `camera_imu_frame` onda yok. Paket de
   Jetson'da kurulu değil. Nominal değerleri alındı (kaynak `sensor_models.yaml`'da), makrosu
   alınmadı.

## Sonuçlar
- **Kazandıklarımız:**
  - Profil değişince URDF değişir; kodda ölçü yok.
  - Ölçüler gelince yalnızca `dev_proto_v0` doldurulur.
  - Çerçeve sözleşmesi testle korunur.
  - Nav2 ve EKF taban kararı kapandı.
- **Kaybettiklerimiz / riskler:**
  - `base_footprint → base_link` sabit olduğu için rampada eğim TF'e yansımaz. MVP iç mekân için kabul
    edilebilir (ADR-0007). Eğim gerekirse ayrı bir ADR açılır.
  - D435i sürücüsü IMU'yu `camera_imu_optical_frame`'de yayınlar. `/sensors/imu/data` sözleşmesi
    `imu_link` istiyor: optik → gövde ekseni çevirisi T-016/T-018'de çözülmeli.
  - URDF üretmek için geometri TBD olmamalı. `dev_proto_v0` ölçülene kadar URDF üretilemez; bench
    modunun buna nasıl davranacağı T-019'da karar verilecek.
- **Etkilenen dosyalar:**
  - `contracts/tf_tree.yaml`, `contracts/topics.yaml` (`/joint_states`, `/robot_description`,
    `conventions.frames`), `contracts/packages.yaml` (kargo_description ve kargo_config sorumluluk metni),
    `contracts/plugin_interfaces.yaml` (teker işaret kuralı, Pixhawk IMU seçeneği)
  - `kargo_config` (`description.py`, şema, `modes.py`, `plugins.py`, profiller,
    `params/sensor_models.yaml`, `params/foxglove_bridge.yaml`)
  - `kargo_description` (urdf, rviz, wheel_spin_demo), `kargo_bringup` (`display.launch.py`)

## Geri dönüş maliyeti
**Düşük–orta.** Taban çerçevesi değişirse Nav2, EKF ve diff_drive parametrelerinde tek sabit
(`params.BASE_FRAME`) ve `tf_tree.yaml` değişir. base_link yüksekliği değişirse profillerdeki bütün
`mount` z değerleri yeniden yazılır. Bu yüzden ölçümler girilmeden önce karar verilmeliydi.
