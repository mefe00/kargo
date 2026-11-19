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
