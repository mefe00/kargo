# src/platform — Hareket donanımı ve robot tanımı kuralları

Bu dizinde: `kargo_description` (URDF/xacro, TF) ve `kargo_hardware` (ros2_control donanım eklentileri).
Bu kod motorları sürer → hata = fiziksel risk. Kök `AGENTS.md` §3'e ek olarak:

## Donanım eklentisi (`hardware_interface::SystemInterface`) kuralları
- Hedef API **ROS 2 Jazzy**'deki ros2_control'dür (`on_init(const HardwareInfo&)` imzası).
  Kilted/Rolling örneklerini kopyalama; imzalar farklı.
- `read()` / `write()` controller_manager döngüsünde çağrılır (hedef 50 Hz → 20 ms bütçe).
  İçlerinde **bloklayan I/O yok**: seri port non-blocking veya ayrı bir I/O thread'i + kilitsiz/
  kısa kilitli tampon. Tek `read()`+`write()` süresi < 1 ms hedefi.
- Döngü içinde `new`/`malloc`/`std::vector::push_back` yok; tamponlar `on_configure`'da ayrılır.
- Birim dönüşümü **sınırda** yapılır: ROS tarafı her zaman SI (rad/s, m, s). Firmware birimleri
  (ör. hoverboard komut birimi) yalnızca codec katmanında görünür; ölçek katsayısı profilden gelir.
- `on_deactivate()` ve `on_error()` → motorlara **sıfır hız** gönder, sonra portu bırak.
- Bağlantı koparsa: `diagnostics` ERROR, state interface'ler son değerde dondurulmaz → hız 0 raporla,
  yeniden bağlanmayı backoff ile dene. Asla eski komutu tekrar tekrar göndermeye devam etme.
- Protokol kodu (çerçeve kodlama/çözme, checksum) **saf C++ kütüphanesi** olarak ayrılır, ROS'a
  bağımlı olmaz → GoogleTest ile golden vector testleri yazılır.
- Taşıyıcı (transport) soyutlanır: `ITransport` (serial, ileride SPI/UDP/CAN-FD). Codec taşıyıcıyı bilmez.

## URDF kuralları
- Tüm ölçüler `kargo_config` profilinden xacro argümanı/YAML ile gelir. Sabit sayı yok.
- Frame adları `contracts/tf_tree.yaml` ile birebir aynı.
- `<ros2_control>` bloğundaki `<plugin>` profil `drive.hardware_plugin` alanından seçilir
  (gerçek / `gz_ros2_control/GazeboSimSystem` / `mock_components/GenericSystem`).

## Değişiklik sonrası
- Commit öncesi `safety-review` becerisini (`research` alt ajanıyla) çalıştır.
- Hız/ivme limiti veya timeout değiştiyse `docs/05_guvenlik.md` ile tutarlılığı kontrol et.
