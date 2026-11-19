---
name: new-driver
description: Yeni bir donanım sürücüsünü/eklentisini projenin "takılıp sökülebilir" desenine uygun şekilde iskeletler (arayüz seçimi, paket, profil anahtarı, sim/mock karşılığı, testler, dokümantasyon). Yeni sensör, motor sürücü, kilit, keypad, auth sağlayıcı vb. eklenirken kullan.
argument-hint: "<cihaz-adı> (ör. rplidar_s2, canfd_motor, reed_lid_switch)"
---

# Yeni sürücü/eklenti: $ARGUMENTS

Amaç: cihazı eklemek **yalnızca** (1) yeni bir eklenti paketi/sınıfı ve (2) profil dosyasında bir
değişiklik gerektirmeli. Tüketici düğümler değişmemeli.

## 1. Sınıflandır (kullanıcıya teyit ettir)
`contracts/plugin_interfaces.yaml`'dan uygun eklenti noktasını seç:
- Hareket (motor/teker) → `hardware_interface::SystemInterface` (`kargo_hardware`)
- Standart sensör (lidar, kamera, IMU, GNSS) → mevcut ROS sürücüsü + launch wrapper; çıkışları
  sözleşme topic'lerine remap. Kendi sürücümüzü ancak uygun sürücü yoksa yaz.
- Hazne kilidi → `kargo_drivers::LockBackend` (compartment_manager pluginlib ile yükler)
- Kapak/doluluk sensörü → `kargo_drivers::LidSensorBackend`
- Kimlik doğrulama → `kargo_compartment::AuthProvider`
- Keypad/buton/girdi → `kargo_drivers` girdi sürücüsü (`/hmi/keypad/key` sözleşmesi)
- Tespit modeli → `kargo_perception::DetectorBackend`
Uygun nokta yoksa **dur**: yeni bir eklenti noktası mimari karardır → `/adr`.

## 2. Sözleşmeyi kontrol et
- Cihazın üreteceği/tüketeceği topic'ler `contracts/topics.yaml`'da var mı? Yoksa ekle (ADR gerekir).
- Frame'ler `contracts/tf_tree.yaml`'da var mı?

## 3. İskelet
- Sınıf + pluginlib export XML + `CMakeLists.txt`/`package.xml` güncellemesi.
- Parametreler `generate_parameter_library` YAML'ı ile, doğrulama kurallarıyla (aralık, enum).
- Protokol/codec kodu ROS'tan bağımsız saf kütüphane olarak ayrılır.
- `diagnostic_updater` ile sağlık yayını.
- **Mock/sim karşılığı** (aynı arayüz, sahte veri) — CI bununla koşar.

## 4. Profil entegrasyonu
- `src/bringup/kargo_config/profiles/*.yaml`'a yeni anahtar(lar); `profiles/README.md` şemasını güncelle.
- Profil yükleyicinin doğrulama şemasına alanı ekle; eksik/yanlış değerde açık hata mesajı.
- `kargo_bringup` launch'ının profilden bu eklentiyi seçtiğini doğrula.

## 5. Test
- Codec için golden vector GoogleTest/pytest testleri.
- Mock ile launch_testing: topic çıkıyor mu, QoS ve frame sözleşmeye uygun mu?
- Gerçek donanım için `/bench-test $ARGUMENTS` prosedürü.

## 6. Dokümantasyon
- `contracts/plugin_interfaces.yaml` → `implementations` listesine ekle.
- `docs/02_donanim.md` envanter tablosuna satır.
- Gerekirse `docs/03_hesaplama_haritasi.md`'ye iş yükü satırı.
