# 0001 · Platform: Ubuntu 24.04 + JetPack 7.2.x + ROS 2 Jazzy

- **Durum:** Kabul edildi. Laptop kısmı ("laptopta Jazzy devcontainer") [0009](0009-gelistirme-jetsonda-laptop-foxglove.md)
  ile değişti: geliştirme Jetson'da, laptop yalnızca Foxglove.
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-002

## Bağlam
Araç bilgisayarı bugün Jetson Orin Nano, ileride Orin NX. Uzun ömürlü (çok yıllık) bir yazılım
temeli gerekiyor. Orin ailesi uzun süre JetPack 6 (Ubuntu 22.04) üzerinde kaldı; bu da ROS 2'de
Humble'a bağlıyordu. JetPack 7.2 (Haziran 2026) ile Orin ailesi de Ubuntu 24.04, kernel 6.8 ve
CUDA 13 tabanlı JetPack 7 yazılım neslinde. Isaac ROS 4.6 (Ağustos 2026), Jetson Orin'i JetPack 7.2
ve ROS 2 Jazzy ile destekliyor. Geliştirme laptopu Ubuntu 26.04 ve NVIDIA GPU'su yok.

## Karar
Jetson'da **JetPack 7.2.x (Ubuntu 24.04) + ROS 2 Jazzy (native apt)**; Isaac ROS 4.6 yalnızca
gerektiğinde (P6) ve doğrulandıktan sonra; laptopta Jazzy **devcontainer**; simülasyon Gazebo Harmonic.

## Gerekçe
- Jazzy bir LTS dağıtımıdır (Mayıs 2029'a kadar destek), Ubuntu 24.04'ün resmi ROS 2 sürümüdür.
- Nav2, ros2_control, robot_localization, slam_toolbox Jazzy'de olgun ve apt ile gelir.
- Gazebo Harmonic, Jazzy'nin resmi eşleşen simülatörüdür.
- Orin Nano → Orin NX geçişinde aynı JetPack/ROS nesli korunur.

## Değerlendirilen alternatifler
1. **JetPack 6.2 + Humble** — kanıtlanmış ama Ubuntu 22.04 ömrünün sonuna yaklaşıyor; yeni
   projeyi eski nesle bağlamak geri dönüşü pahalı bir borç.
2. **ROS 2 Lyrical (2026 LTS)** — Ubuntu 26.04'ü hedefler; Jetson'da 26.04 tabanlı JetPack yok.
3. **Jetson'da her şeyi container'da çalıştırmak** — izolasyon iyi ama donanım erişimi (GPIO, seri,
   USB kamera) ve debug karmaşıklaşır; MVP hızını düşürür. Isaac ROS için ileride değerlendirilebilir.

## Sonuçlar
- JetPack 7.2.x yeni; üçüncü parti ekosistem (bazı container'lar, tekerlekler) gecikebilir →
  her bağımlılık T-002/T-016'da doğrulanır.
- TensorRT engine'leri JetPack 7.2 TensorRT sürümüyle hedefte yeniden üretilir.
- Laptop–Jetson farkı (x86/arm64, CUDA var/yok) CI ve mock backend'lerle yönetilir.

## Geri dönüş maliyeti
Orta — ROS API'leri Humble↔Jazzy arasında çoğunlukla uyumlu, ancak ros2_control/Nav2 parametre ve
imza farkları var; kurulum script'leri ve container'lar yeniden yazılır.
