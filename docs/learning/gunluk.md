# Öğrenme Günlüğü

Her görevin sonunda Claude Code buraya kısa bir "Ne öğrendik?" notu ekler (en yeni üstte).

Şablon:

```
## YYYY-MM-DD · T-xxx — <görev başlığı>
- Kavram: ...
- Neden bu yol: ... (alternatif: ...)
- Alıştırma: `komut` → beklenen gözlem
```

---

## 2026-12-19 · T-018, T-020, T-021, T-043 — Sağlık ve simülasyon
- İzleyici ölçüm zamanı ile alınma anını ayrı tutar. Gecikmeli paket saat sıçraması sayılmamalı.
- Kısa süreli eğim olayı zamanlayıcıyı beklemeden bildirilir. ESTOP mandalını system_state tutar.
- Gazebo gerçek zaman oranı, simülasyonda geçen sürenin duvar saatindeki süreye bölümüdür.
- Beş koşuda komut kesilince hakem çıkışının ve teker hızının sıfıra dönmesi sınandı.
- İstasyon aksiyonu iptali alt Nav2 hedefine kadar gitmeli. Sahte sunucu bu zinciri sınar.
- Alıştırma olarak test_health_monitor.py içinde LiDAR geri geldikten sonra iki saniyelik
  toparlanma ile operatör sıfırlaması gerektiren odometri kaybını karşılaştır.

## 2026-12-19 · T-018 — LiDAR komut ve veri yönleri
- LiDAR taramaları 7,37 Hz gelirken aynı cihazın sağlık sorguları ayrı testte 34/60 kaldı.
- Sorgu aralığına yanıt bekleme süresi de girer. Her çevrimde yalnızca kalan süre kadar bekledik.
- Ortalama hız kısa kesintileri gizleyebilir. Bu nedenle en uzun aralığı da ölçtük.
- Tanı aracı sürüşe izin vermez ve STOP üretmez. Bu sorumluluk health_monitor ve arbiter zincirinde.
- Alıştırma olarak yayıncı olmayan bir ROS alanında sensor_check.py çıktısındaki altı hatayı incele.

## 2026-12-19 · T-017 — Giriş ve kilit zamanlaması
- Basış ve bırakma ayrı ayrı kararlı olmalı. Tekrar eden tarama aynı basışı çoğaltmamalı.
- Birden fazla tuş görülünce yeniden giriş için önce kararlı boş matris beklenir.
- Kilit modelinde tekrarlanan istek darbe süresini uzatmaz.
- Yazılımın geciktiği durumdaki fiziksel akım kesimini sahte saat kanıtlayamaz.
- Alıştırma olarak ChordRequiresStableEmptyScanBeforeRearming testinde boş taramanın zamanını izle.

## 2026-12-19 · T-013 — Manuel sürüş girişi
- DDS keşfi bitmeden gönderilen ilk bırakma mesajı kaybolabilir. Test önce bağlantıları bekler.
- Deadman düğmesi basılı kaldığı sürece hareket komutuna izin verir.
- Başlangıçta ve veri kesintisinden sonra önce bırakma örneği gerekir.
- Dönüştürücü yeni zaman damgası üretebilir. Komutun yaşı ilk girdiden hesaplanır.
- Yayın kesilince arbiter komut süresi dolduğunda sıfırı hedefler. Yavaşlama da zaman alır.
- Alıştırma olarak `test_reconnect_held_is_denied` testinde kesinti sonrası bırakma ve tekrar basma sırasını incele.

## 2026-11-19 · T-001 — Repo ve colcon çalışma alanı iskeleti
- Kavram: **colcon** bir derleme orkestratörüdür (make'i çağıran üst seviye bir "build script" gibi);
  `src/` altında `package.xml` olan her dizini paket sayar, bağımlılık sırasına göre derler.
  `firmware/COLCON_IGNORE` bu yüzden var: STM32 kodu colcon'un işi değil.
- Kavram: **ament_cmake** (C++/IDL, CMakeLists.txt) ve **ament_python** (setup.py) iki derleme türüdür.
  `package.xml` bağımlılık türleri: `buildtool_depend` (derleme aracı), `build_depend`/`exec_depend`
  (derleme/çalışma zamanı), `test_depend` (yalnızca test). Gömülü benzetme: linker'a giden kütüphane
  ile flash'a giden dosya arasındaki fark.
- Kavram: **ament_lint_auto** `test_depend`'deki linter'ları bulup otomatik test olarak ekler; lint de
  bir test olduğu için `colcon test` kırmızıysa kod "bitti" sayılmaz.
- Neden bu yol: Laptopta ROS yok → derleme geçici bir Jazzy Docker konteynerinde yapıldı (alternatif:
  önce T-002 devcontainer'ı; ama T-002, T-001'e bağımlı). Python için iki linter var (geliştiricide ruff,
  colcon test'te ament_flake8); bir prob dosyasıyla ikisinin çakıştığı yer (import sırası) bulunup düzeltildi.
- Alıştırma: `src/bringup/kargo_config/kargo_config/__init__.py` sonuna `x = "a"` ekle ve
  `.venv/bin/pre-commit run --all-files` çalıştır → ruff çift tırnağı tek tırnağa çevirir; sonra satırı sil.

## 2026-11-19 · T-002 (Jetson yarısı) — Jetson kurulum scripti ve ROS ortamı
- Kavram: **İdempotentlik.** "Kontrol et, yalnızca eksikse yap" deseni. Gömülü benzetmesiyle, her
  açılışta bir register'ı körlemesine yazmak yerine önce okuyup yalnızca farklıysa yazmak. Script
  ikinci çalıştırmada `0 change(s)` diyorsa makinenin durumu tarif edilenle aynı demektir; `--check`
  modu bunu root olmadan raporlar.
- Kavram: **rosdep**, `package.xml`'deki soyut bağımlılık adlarını (ör. `ament_cmake_clang_format`)
  dağıtımın gerçek paketine (`ros-jazzy-ament-cmake-clang-format`) çevirip kurar. Bu yüzden çalışma
  alanı bağımlılıkları elle listelenmez; elle tutulan liste (`tools/ros-packages.txt`) yalnızca
  çalışma alanının dışında kalan araçlar içindir.
- Kavram: **DDS keşfi ve `ROS_DOMAIN_ID`.** Domain ID, aynı ağdaki ROS sistemlerini ayıran bir kanal
  numarası (CAN'deki ID filtresi gibi). `ROS_AUTOMATIC_DISCOVERY_RANGE` ise keşif paketlerinin ne
  kadar uzağa gideceğini belirler: `LOCALHOST` yalnızca bu makine, `SUBNET` bütün yerel ağ.
- Neden bu yol: Önce "kullanıcının önceden ayarladığı değeri koru" mantığı yazıldı. Test çıktısında
  `SUBNET` görünce kaynağı arandı ve Jazzy'nin kendi `setup.bash`'inin boş değişkeni `SUBNET`
  yaptığı bulundu. Varsayılanı sessizce kaybetmek yerine değer artık her zaman ayarlanıyor; değiştirmek
  ancak açık bir `KARGO_*` değişkeniyle mümkün. Ders: konfigürasyonu varsaymadan **ölç** (`printenv`).
- Alıştırma: Yeni bir terminalde `source /opt/ros/jazzy/setup.bash; printenv ROS_AUTOMATIC_DISCOVERY_RANGE`
  → `SUBNET`. Ardından `source tools/env.sh; printenv ROS_AUTOMATIC_DISCOVERY_RANGE` → `LOCALHOST`
  ve `[kargo] note:` satırı. Son olarak iki terminalde `ros2 run demo_nodes_cpp talker` /
  `ros2 run demo_nodes_py listener` çalıştır, sonra birinde `KARGO_ROS_DOMAIN_ID=7 source tools/env.sh`
  yapıp listener'ı yeniden başlat → mesajlar kesilir, çünkü artık farklı "kanallardasınız".

## 2026-11-19 · T-003 — kargo_interfaces: msg/srv/action tanımları
- Kavram: **IDL ve rosidl.** `.msg/.srv/.action` dosyaları bir arayüz tanım dilidir (IDL); `rosidl` bunlardan
  C++ ve Python kodunu üretir. Gömülü benzetmesiyle: bir CAN DBC dosyasından C başlık dosyası üreten araç.
  Tanımı bir kez yazarsın, her dil aynı yapıyı kullanır.
- Kavram: **msg / srv / action farkı.** msg = yayın (CAN çerçevesi gibi, herkes dinleyebilir); srv = istek-cevap
  (Modbus sorgusu gibi, kısa sürer); action = uzun süren iş, ilerleme bildirimi ve iptal hakkıyla (ilerleme
  kesmesi veren ve durdurulabilen bir DMA aktarımı gibi). `GoToStation` dakikalar sürer, bu yüzden action.
- Kavram: **Güvenli varsayılan (fail-safe default).** Doldurulmamış mesajda her alan 0'dır. Bu yüzden her enum'da
  0 = `UNKNOWN` ve arbiter "izin listesi" kullanır: yalnızca OK/SLOW hareket eder, gerisi durur. Bir GPIO'nun
  reset değerinin motoru kapalı tutması gibi. Güvenlik incelemesi aynı hatanın iki gizli örneğini daha buldu:
  boş bir hız sınırı isteği "iptal" anlamına geliyordu, boş bir motor durumu "sağlıklı" görünüyordu.
- Neden bu yol: Kurallar yalnızca belgede kalsaydı zamanla unutulurdu; `test_interfaces.py` her tanım dosyasını
  tarar (yorum var mı, sabit uint8 mi, sıfırın adı UNKNOWN mı). Testin gerçekten işe yaradığını görmek için dosya
  bilerek bozuldu ve testin yakaladığı görüldü (mutasyon testi). Alternatif: kod incelemesine güvenmek.
- Alıştırma: İki terminal aç. Birinde `ros2 topic echo /demo_safety`, diğerinde
  `ros2 topic pub --once /demo_safety kargo_interfaces/msg/SafetyState "{}"` → `level: 0` (UNKNOWN) ve
  `speed_limit: 0.0` görürsün: boş mesaj "dur" demek. Sonra `"{level: 2, speed_limit: 0.3}"` ile SLOW gönder.
  Bonus: `ros2 interface show kargo_interfaces/action/GoToStation` ile goal/result/feedback bölümlerini incele.

## 2026-11-19 · T-004 — kargo_common: QoS presetleri, TopicWatchdog, yardımcılar
- Kavram: **QoS politikaları.** Reliability (kayıp kabul mü?), durability (geç bağlanan son mesajı
  alır mı?), history/depth (kuyrukta kaç mesaj?). Gömülü benzetmesiyle: UART alma tamponunun boyutu
  ve taşma politikası. İki taraf uyuşmazsa bağlantı hiç kurulmaz: hata yok, sadece sessizlik.
- Kavram: **Zamanı enjekte ederek test.** Bekçi çekirdeği saati parametre olarak alır; testte "sahte
  saat" ile 10 saniyelik senaryo mikrosaniyede, `sleep` olmadan ve her seferinde aynı sonuçla koşar.
  Gömülü dünyada `HAL_GetTick()`'i test için taklit etmek gibi.
- Kavram: **Header-only vs paylaşımlı kütüphane.** Header-only: kurulum basit, ABI derdi yok; bedeli
  her kullanan dosyada yeniden derleme. Küçük kütüphane için header-only seçildi; ROS'suz çekirdek
  ayrı bir CMake hedefi, böylece "ROS olmadan derlenir" iddiasını derleyici kanıtlıyor.
- Neden bu yol: Güvenlik incelemesi asıl hatayı buldu: `healthy()` saate bakmadan son kaydedilen
  cevabı veriyordu ("son baktığımda kapı kapalıydı"). Ders: güvenlik kararı her sorulduğunda güncel
  zamanla hesaplanır. Testlerin işe yaradığını mutasyonla (kodu bilerek bozarak) doğruladık.
- Alıştırma: İki terminal. Birinde
  `ros2 topic pub -r 2 --qos-reliability best_effort /qos_demo std_msgs/msg/String "{data: hi}"`.
  Diğerinde `ros2 topic echo --qos-reliability reliable /qos_demo std_msgs/msg/String` → hiçbir şey
  gelmez. Aynısını `--qos-reliability best_effort` ile dene → mesajlar gelir. Sebep: docs/04 §4'teki
  uyumluluk tablosu (BEST_EFFORT yayıncı + RELIABLE abone = bağlantı yok).

## 2026-11-19 · T-002b — Laptop: yalnızca Foxglove (SSH tüneli + foxglove_bridge)
- Kavram: **DDS keşfi vs WebSocket köprüsü.** DDS'te her düğüm ağdaki herkesi kendisi arar ve bulur;
  CAN hattındaki gibi herkes herkesi duyar. Köprü ise tek bir bağlantıdır, istemci hangi topic'i
  isterse yalnızca o gönderilir; iki ağ arasındaki bir gateway gibi. Jetson içi trafik yerel kalır.
- Kavram: **SSH tüneli (port yönlendirme).** Laptopta `localhost:8766`'ya giden trafik, şifreli SSH
  bağlantısının içinden Jetson'ın kendi `localhost:8766`'sına taşınır. Köprü dış ağa hiç açılmaz.
- Neden bu yol: Köprünün varsayılanı "tüm ağa açık + istemci yayın yapabilir". Kampüs Wi-Fi'sinde bu,
  herkesin araca komut gönderebilmesi demek. Aynı riskin canlı örneğini bulduk: eski bir servis motor
  API'sini 0.0.0.0:8765'te açık tutuyordu. Alternatif: laptopta ROS + RViz (DDS'i ağa açmak gerekirdi).
- Alıştırma: Foxglove açıkken laptoptaki tünel terminalinde `Ctrl+C` yap → Foxglove bağlantının
  koptuğunu gösterir. Tüneli yeniden aç (`ssh -N -L 8766:127.0.0.1:8766 mefe@<jetson-ip>`) → veri geri
  gelir. Bonus: Jetson'da `ss -tn state established '( sport = :8766 )'` ile açık bağlantıyı gör.

## 2026-11-20 · T-005 — Profil yükleyici ve doğrulayıcı (kargo_config)
- Kavram: **Launch'tan önce hata yakalama (F-17).** Bootloader'ın uygulamaya atlamadan önce
  option byte/CRC kontrolü gibi: profil × saha × mod birleşimi başlatmadan önce okunur, eksik ya da
  tehlikeli değer varsa sistem hiç kalkmaz ve mesaj alan yolunu söyler
  (`sensors.lidar.driver: is TBD; mode 'bench' needs it`).
- Kavram: **Konfigürasyon katmanları (`extends`).** `sim`, `dev_proto_v0`'ı devralır; sözlükler anahtar
  anahtar birleşir, listeler bütün olarak ezilir, `null` anahtarı siler. C'deki `#include` + `#undef`
  zinciri gibi; hata mesajı değerin hangi dosyadan geldiğini de yazar.
- Kavram: **TBD = donanım gelince doldurulacak boşluk.** Bir alan ancak onu kullanan alt sistem o
  modda çalışıyorsa zorunludur: teker yarıçapı bench'te gerekmez, teleop'ta gerekir. `--checklist`
  her TBD'nin hangi modları blokladığını listeler, yani entegrasyon = profili doldurmak, kod değil.
- Neden bu yol: jsonschema yerine projeye özel küçük bir şema dili yazıldı; "TBD her yerde olabilir",
  "moda göre zorunlu" ve "bilinmeyen anahtar = uyarı" kurallarında kütüphaneyle boğuşmak gerekiyordu.
  Güvenlik incelemesi asıl dersi verdi: doğrulayıcı yalnız "değer boş mu?" diye değil, "değer var
  ama tehlikeli mi?" diye de sormalı (E-stop `planned_*` yazılıyken zemin modu, politika dosyasında
  `.inf`, alt profilin lidar watchdog'unu silmesi). Her bulgu bir testle kilitlendi; kuralı bilerek
  kapatıp testin kırıldığını görerek (mutasyon) testlerin işe yaradığı doğrulandı.
- Kavram: **Tip tuzağı.** ROS 2'de `double` tanımlı parametreye YAML'dan `1` (tam sayı) gelirse düğüm
  başlamaz; `bool("false")` Python'da `True`'dur. Üreteç bu yüzden tipleri açıkça çevirir/reddeder.
- Alıştırma: `source tools/env.sh` sonra
  `ros2 run kargo_config validate --profile dev_proto_v0 --mode bench --checklist` çalıştır. Ardından
  `profiles/dev_proto_v0.yaml`'da `sensors.lidar.driver: TBD` satırını `rplidar_ros` yap, komutu
  tekrar çalıştır: hata listesinden o satırın düştüğünü gör (sonra geri al). Bonus:
  `limits:` altına `max_liner_mps: 0.3` yaz → yazım hatası **hata** olarak yakalanır.

## 2026-11-20 · T-006 — Profilden üretilen URDF ve TF (kargo_description)
- Kavram: **URDF = robotun mekanik "device tree"si, TF = ondan çıkan dönüşüm zinciri.** Device tree
  çevre birimlerinin adresini nasıl tarif ediyorsa, URDF her parçanın (teker, lidar, kamera) gövdeye
  göre yerini tarif eder. robot_state_publisher bunu okuyup her çerçevenin konumunu TF'e yazar.
  Sabit parçalar bir kez `/tf_static`'e, dönen tekerler sürekli `/tf`'e gider.
- Kavram: **Şablon + değişken.** xacro dosyasında hiç sayı yok; ölçüler profilde. PCB
  benzetmesiyle: şematik şablon, profil BOM ve ölçü tablosu, `sensor_models.yaml` de footprint
  kütüphanesi (D435i'nin IMU noktası gibi veri sayfası sabitleri). Gerçek ölçü gelince yalnızca
  `dev_proto_v0.yaml` doldurulur, kod değişmez.
- Kavram: **REP-103/105.**
  - Eksenler: x ileri, y sol, z yukarı. Kamera optik çerçevelerinde z ileri, x sağ, y aşağı.
  - Zincir: map → odom → base_footprint → base_link → sensörler.
  - base_footprint'i taban seçtik, çünkü 2B navigasyon zemin düzleminde düşünür: engel yüksekliği,
    footprint ve çarpışma poligonları "yerden" ölçülür.
  - base_link'i aks hattına koyduk, çünkü skid-steer'in dönme merkezi orası.
  - Alternatif base_link'i taban yapmaktı; reddettik, çünkü teker yarıçapı değişince engel filtresi
    eşikleri de değişmek zorunda kalırdı.
- Kavram: **Dönüşüm birleştirme.** IMU kameranın içinde; kameranın aracın neresinde ve ne kadar eğik
  durduğu ile IMU'nun kamera içindeki yeri çarpılınca `imu_link` bulunur. Bu yüzden imu_link de
  kamera gibi 15° eğik. Bunu bilmeyen bir eğim algılayıcısı düz zeminde 15° görür (güvenlik
  incelemesi, T-018 notu).
- Güvenlik incelemesinin dersi: **görüntüleme aracı da araca dokunabilir.**
  - Gerçek sürüş eklentisi URDF'e yalnızca tam doğrulanmış yapılandırmadan girer. Görüntüleme
    URDF'inde `<ros2_control>` bloğu hiç yok.
  - display, araç yığını çalışırken açılmayı reddeder; yoksa ikinci robot_state_publisher
    lidar'ın yerini sessizce değiştirebilirdi.
- Kavram: **Keşif (discovery) süresi.** DDS'te yeni bir düğüm diğerlerini anında görmez. Jetson'da
  çalışan bir düğümün görülmesi 0.23–3.03 s sürdü. "Kimse yok" demek için 3.5 s beklemek gerekti.
- Alıştırma:
  1. `ros2 launch kargo_bringup display.launch.py profile:=sim foxglove:=true` ile modeli Foxglove'da
     aç (ayarlar `src/platform/kargo_description/README.md`).
  2. `profiles/sim.yaml`'da `track_width_m: 0.50` değerini `0.60` yap, `colcon build
     --packages-select kargo_config` sonra launch'ı yeniden başlat. Tekerlerin dışa açıldığını gör,
     `ros2 run tf2_ros tf2_echo base_footprint wheel_front_left_link` ile y = 0.30'u doğrula.
  3. Değeri geri al.

## 2026-11-20 · T-007 — CI: GitHub Actions ile otomatik derleme ve test

- Kavram: **Sürekli entegrasyon (CI).** Her push'ta bulutta temiz bir Ubuntu 24.04 + Jazzy makinesi
  açılır, repoyu sıfırdan kurar, derler, testleri koşar. "Benim makinemde çalışıyordu" sorununu
  yakalar. Gömülü benzetmesi: her firmware commit'inden sonra kendiliğinden koşan bir test tezgâhı,
  ama donanım yerine mock var.
- Kavram: **"Henüz yok" ile "yanlış" farklı şeylerdir.**
  - dev_proto_v0'daki `TBD`'ler bir hata değil, donanım gelince doldurulacak listedir. CI onları
    kabul eder (WAITING).
  - `max_linear_mps: fast` gibi yanlış bir değer ise kusurdur (DEFECT). CI kırmızı olur.
  - Aracı başlatırken ikisi de reddedilir. Güvenlik kapısı gevşemedi, yalnızca CI'ın neye
    kızacağı netleşti.
- Neden container (`ros:jazzy-ros-base`)? ROS'un hazır kurulu olduğu resmi imaj kullanıldı. Böylece
  her koşu aynı başlangıçtan çıkıyor ve kurulum 1 dakikanın altında kalıyor. Alternatif
  `setup-ros` action'ıydı; daha fazla hareketli parça demekti.
- CI x86 üzerinde, Jetson arm64. İkisi farklı hataları yakalar: CI temiz kurulumu, Jetson gerçek
  mimariyi.
- clang-tidy ilk koşuda watchdog kodunda iki gereksiz kopya buldu. Statik analiz, testlerin
  göremediği şeyleri görür.
- Alıştırma:
  1. `ros2 run kargo_config validate_all --config-dir src/bringup/kargo_config` çalıştır, hangi
     modların WAITING olduğuna bak.
  2. `profiles/sim.yaml`'da `wheel_radius_m: 0.0825` değerini `TBD` yap ve komutu tekrar çalıştır:
     sim'in teleop satırı WAITING olur, sonuç yine OK. Sonra değeri `0.0825abc` yap: DEFECT ve
     çıkış kodu 1 olur (`echo $?`).
  3. Değeri geri al.

## 2026-12-04 · T-015 — udev kuralları ve kalıcı `/dev/kargo/*` cihaz isimleri

- Kavram: **udev (Linux çekirdek cihaz olay yöneticisi).** USB cihaz takıldığında çekirdek sırayla
  `/dev/ttyUSB0`, `/dev/ttyUSB1` numarası verir; iki cihazın takılma sırası değişirse numaralar yer
  değiştirir. Gömülü benzetmesi: sabit pin numarası yerine çalışma zamanında değişen DMA kanalı —
  udev kuralları donanımı her zaman aynı mantıksal ada (`/dev/kargo/lidar`) bağlar.
- Kavram: **Seri numarası vs USB port yolu (`ID_PATH`).** Ucuz CP2102 USB-UART köprülerinin çoğu
  aynı fabrika seri numarasını (`0001`) bildirir; üç adaptörü seri numarasıyla ayıramayız. Bu yüzden
  Jetson'ın fiziksel USB port yolunu (`platform-3610000.usb-usb-0:2.2:1.0`) eşledik. Alternatif her
  CP2102 EEPROM'una özel seri yazmaktı; port yolu hem geri dönülebilir hem yeni adaptörde hemen
  çalışır.
- Gizli tuzak: **`ModemManager` ve `ID_MM_DEVICE_IGNORE=1`.** Ubuntu'da `ModemManager` yeni takılan
  seri portlara hücresel modem sanıp `AT` komutları gönderir; bu baytlar lidar/motor protokolünü
  bozar. Kurala `ENV{ID_MM_DEVICE_IGNORE}="1"` ekleyerek bunu kestik.
- Alıştırma:
  1. `tools/udev/install.sh --inspect` çalıştırıp bağlı cihazların `id_path` değerlerini gör.
  2. `ls -la /dev/kargo/` ve `udevadm info -q property -n /dev/kargo/lidar | grep ID_MM` çıktısını
     kontrol et.

## 2026-12-04 · T-016 — Lidar + RealSense D435i, Composable Container ve Optik→REP-103 IMU

- Kavram: **Kamera optik çerçevesi vs REP-103 gövde çerçevesi.** Kameralar görüntüyü `z` ileri,
  `x` sağ, `y` aşağı (`optical_frame`) eksenlerinde üretir; robotik/EKF ise `x` ileri, `y` sol,
  `z` yukarı (REP-103) ister. D435i düz dururken optik çerçevede yerçekimi tepkisi `y = -9.81 m/s²`
  görünür; `kargo_drivers::ImuOpticalToRep103` düğümü vektörleri ve `3×3` kovaryans matrislerini
  `imu_link`'e (`z = +9.81 m/s²`) çevirir.
- Kavram: **Composable node (intra-process) vs süreç yalıtımı.** `realsense2_camera` ile 200 Hz
  IMU dönüştürücüsü aynı `sensors_container` sürecinde paylaşımlı bellek pointer'ıyla (sıfır kopya)
  konuşur. Ancak `rplidar_node` canlı testte `Q-14` seri takılması yaşayınca aynı container'daki
  kamerayı da blokladı — bu yüzden lidar'ı ayrı sürece aldık (gömülü benzetmesi: yüksek bantlı
  DMA hattı aynı çekirdekte paylaşılır, kararsız çevre birimi ise ayrı watchdog alanında yalıtılır).
- Kavram: **MCAP bag kaydı.** Sensörleri bir kez 60 sn kaydedip (`bags/20261204_T-016_sensors`)
  sonraki tüm SLAM/algılama/watchdog testlerini donanım bağlı olmadan tekrar oynatabiliriz.
- Alıştırma:
  1. `ros2 bag play bags/20261204_T-016_sensors` çalıştırıp başka bir terminalde
     `ros2 topic hz /sensors/imu/data` ve `ros2 topic echo --once /sensors/imu/data` ile kayıtlı
     verinin canlı sensör gibi aktığını gör.

## 2026-12-04 · T-014 — `kargo_safety` v0: Default-Deny, Saf Çekirdek ve İnce Düğüm Deseni

- Kavram: **Default-deny (varsayılan red) ve fail-closed.** Güvenlik katmanında bilinmeyen, eksik,
  bayat, gelecekten damgalı ya da `NaN` içeren her veri otomatik olarak **dur (`0.0 m/s`)** üretir.
  İstisna yalnızca güvenlik aleyhine değil lehine olabilir: örneğin zaman damgası kayık bir
  `LEVEL_ESTOP` paketi reddedilip görmezden gelinmez; tersine fail-closed olarak derhal freni çeker.
- Kavram: **Saf C++ çekirdek + ince ROS düğümü.** `ArbiterCore` ve `SystemStateMachine` hiçbir ROS
  başlığı içermez; tek işleri saat/girdi alıp çıktı üretmektir. Bu sayede 0..255 arası tüm geçersiz
  mod/seviye taramalarını, rampa eğimlerini ve saat kaymalarını ROS ağı kurmadan mikrosaniyeler
  içinde deterministik GTest'lerle doğrulayabiliyoruz; ROS düğümleri ise yalnızca yaşam döngüsü
  (`LifecycleNode`), kilit (`mutex`) ve abonelik/yayın bağlayıcısı olarak kalır.
- Kavram: **Sıcak yolda sıfır dinamik bellek tahsisi ve rampa sıfırlama.** 50 Hz çalışan arbiter
  döngüsünde `std::string`/`std::vector` ayırmamak için sabit boyutlu `std::array` yuvaları kullandık.
  Ayrıca bir yaşam döngüsü düğümü `deactivate → activate` olduğunda eski rampa hızı bellekte
  kalırsa araç yeniden etkinleştiği anda ani sıçrama yapabilir — bu yüzden `ArbiterCore::reset()`
  durumu tamamen sıfırlar.
- Ders (`safety-reviewer`): Güvenlik incelemesi, "birim testler geçti" demekle bitmeyen 11 kritik
  kenar durumunu (ör. `LEVEL_ESTOP` aktifken `REQUEST_RESET` reddi, `deactivate` öncesi güvenli
  durum yayını, `now()` çağrısının `mutex` içinde tutulması) yakaladı. İkinci göz olmadan güvenlik
  kodu bitmiş sayılmaz.
- Alıştırma:
  1. `src/safety/kargo_safety/test/arbiter_core_test.cpp` içindeki `SweepAll256ModesAndLevelsDefaultDeny`
     testine bak: izin verilen 3 mod (`MANUAL`, `AUTONOMOUS`, `DEGRADED`) ve 2 seviye (`OK`, `SLOW`)
     dışındaki 65.530 kombinasyonun tamamının nasıl `0.0` ürettiğini gör.
  2. `colcon test --packages-select kargo_safety --ctest-args -R arbiter_core_test` komutunu
     çalıştır ve `ArbiterCore`'un ROS olmadan kaç milisaniyede doğrulandığına bak.

## 2026-12-19 · Kampüste otonom teslimat

EKF, tekerlek ve IMU verisiyle aracın yerel hareketini izler.
AMCL, LiDAR taramalarını bilinen haritayla eşleştirerek biriken hatayı düzeltir.
SLAM ayrı bir harita kaydeder. Böylece iki düğüm aynı konum dönüşümünü yayınlamaz.
Varıştan sonra yeni hız komutunu ve tekerlek ölçümünü birlikte kontrol ettik.
Denemek için depo kökünde `bash tools/sim_autonomy.sh` çalıştır.

## 2026-12-19 · Kameradan Nav2 hız önerisine

YOLO işaretin kutusunu, SegFormer işaretin piksellerini tahmin eder.
Kırmızı malzemeyi Gazebo'da otomatik etiketleyerek iki ayrı kayıt aldık.
Kayıtları ayırmak komşu karelerin iki gruba birden düşmesini önler.
Bir tahminin sürüşe etkisini görmek için karardan sonra gelen Nav2 komutunu ölçtük.
Denemek için depo kökünde `bash tools/sim_vision.sh` çalıştır.

## 2026-12-19 · Deadman bırakınca açık sıfır komutu (T-013)

- Kavram: **açık durdurma ve zaman aşımı**. Önceden deadman bırakılınca teleop yalnızca susuyordu.
  Arbiter, sıfıra rampalamaya `cmd_timeout_s` (0.25 s) dolunca başlıyordu. 0.4 m/s'de bu yaklaşık
  10 cm kör ilerleme demek. Artık kapı tek bir damgalı sıfır gönderiyor, frenleme hemen başlıyor.
- Gömülü benzetme: motoru açıkça kapatmak ile watchdog'un resetlemesini beklemek arasındaki fark.
  İkisi de gerekli. Açık sıfır hızlı yol, zaman aşımı mesaj kaybolursa yedek katman.
- Neden tek mesaj? Boşta sürekli sıfır yayınlamak teleop kaynağını gereksiz yere "taze" tutardı.
  Kayıp durumunu arbiter zaman aşımı zaten kapsıyor.
- Kapanışta sıfır gönderebilmek için rclpy'nin Ctrl-C işleyicisi kapatıldı
  (`SignalHandlerOptions.NO`). Aksi halde context önce kapanır ve yayın yapılamaz.
- Alıştırma: `test_teleop_launch.py` içindeki `self.assertLess(braking[0] - released, ...)`
  satırının üstüne `print(braking[0] - released)` ekle. `colcon test --packages-select kargo_bringup
  --ctest-args -R teleop_launch --event-handlers console_direct+` ile bırakmadan frenlemeye
  kadar geçen gerçek süreyi gör ve 0.25 s ile karşılaştır.
