# Öğrenme Rehberi — Gömülü Sistemciden Robotik Yazılımcıya

Bu proje bir yandan da öğrenme yolculuğu. Burada: (1) sözlük, (2) hangi görevin hangi kavramı
öğrettiği, (3) kaynaklar. Her görevin sonunda Claude Code `gunluk.md`'ye "Ne öğrendik?" notu ekler.

## 1. Sözlük: bildiğin şeyle eşleştir

| ROS 2 / robotik kavramı | Gömülü sistem benzetmesi | Benzetmenin bozulduğu yer |
|---|---|---|
| Node (düğüm) | RTOS task'ı | Ayrı süreçte de olabilir; ağ üzerinden haberleşir |
| Topic + pub/sub | Mesaj kuyruğu / CAN broadcast | Çoklu yayıncı-abone, ağ şeffaf |
| QoS | Kuyruk/buffer politikası (taşınca eskiyi at mı, bekle mi?) | Uyumsuz QoS'ta bağlantı hiç kurulmaz |
| Service | Senkron RPC / komut-cevap | Callback içinde senkron çağırma = kilitlenme riski |
| Action | Uzun süren iş + ilerleme bildirimi + iptal | "Git şuraya" gibi saniyeler süren hedefler |
| Parameter | Konfigürasyon register'ları / EEPROM ayarları | Çalışırken değiştirilebilir, doğrulama ister |
| Lifecycle node | Sürücü durum makinesi (init → config → enable) | Standart durumlar; dışarıdan yönetilir |
| Executor | RTOS scheduler | Önceliksiz, iş birliğine dayalı; bloklama tüm düğümü durdurur |
| Component / intra-process | Aynı adres uzayında paylaşılan tampon (DMA gibi sıfır kopya) | — |
| URDF | Robotun mekanik "device tree"si | Kütle, atalet, çarpışma geometrisi de içerir |
| TF | Koordinat dönüşüm zinciri (sensör → gövde → dünya) | Zamana bağlıdır: "o andaki" dönüşüm sorulur |
| xacro | URDF için makro önişlemcisi (C ön-işlemcisi + `#define` gibi) | KARGO'da şablon sayı içermez; argümanları profilden gelir (ADR-0010) |
| robot_state_publisher | URDF + joint açıları → TF yayınlayan düğüm ("pin mux tablosundan register'ları dolduran init kodu" gibi) | Sabit joint'ler `/tf_static`'e, dönen joint'ler `/tf`'e gider |
| base_footprint / base_link | Aracın zemindeki izdüşümü / gövde (aks hattı) referansı | Nav2 ve EKF taban çerçevesi base_footprint (REP-105, REP-120) |
| ros2_control `SystemInterface` | HAL (donanım soyutlama katmanı) | — |
| Controller (diff_drive) | Kontrol döngüsü task'ı (kinematik + odometri) | — |
| Odometri | Encoder/hall'dan konum entegrasyonu | Kayma ve entegrasyon hatası birikir |
| EKF | Sensör füzyonu (IMU + encoder) — kullandığın Kalman'ın genelleştirilmişi | Doğrusal olmayan model, kovaryans ayarı kritik |
| SLAM | Harita çıkarırken aynı anda konumlanma | — |
| AMCL | Hazır haritada parçacık filtresiyle konumlanma | — |
| Costmap | Engel ızgarası (her hücre: boş/dolu/bilinmiyor + şişirme) | — |
| Planner / Controller (Nav2) | Global rota planlayıcı / yerel yörünge takipçisi | — |
| Behavior Tree | Hiyerarşik, yeniden kullanılabilir görev mantığı | FSM'den farklı: her tick'te ağaç yeniden değerlendirilir |
| rosbag2 / MCAP | Lojik analizör kaydı — sonra tekrar oynatılabilir | — |

## 2. Görev → kavram haritası

| Görev | Öğreneceğin kavramlar |
|---|---|
| T-001–T-005 | colcon, ament_cmake, paket yapısı, msg/srv/action tanımlama, QoS, parametre doğrulama |
| T-006 | URDF/xacro, TF ağacı, robot_state_publisher, REP-103/105, Foxglove 3D (RViz yerine) |
| T-010–T-012 | Seri protokol tasarımı, ros2_control mimarisi, diff-drive kinematiği, odometri kalibrasyonu |
| T-014, T-018 | Güvenlik mimarisi, watchdog, durum makinesi, diagnostics |
| T-016 | Sensör sürücüleri, remap, QoS uyumluluğu, statik TF |
| T-020 | Simülasyon, dijital ikiz, sim zamanı |
| T-030 | EKF (tahmin/düzeltme), kovaryans ayarı, sensör füzyonu |
| T-031–T-033 | SLAM, harita formatları, AMCL, lokalizasyon sağlığı |
| T-040–T-044 | Nav2 mimarisi: costmap katmanları, planlayıcı, MPPI kontrolcü, BT, collision monitor |
| T-050–T-053 | Aksiyonlar, FSM tasarımı, uçtan uca test |
| T-060–T-064 | GPU hattı, TensorRT, NITROS, gecikme ölçümü, profil çıkarma |
| T-080–T-082 | Protokol tasarımı (COBS, CRC), MCU–Linux entegrasyonu, SocketCAN |

## 3. Kaynaklar (resmi olanlar öncelikli)

- **ROS 2 Jazzy dokümantasyonu** — "Beginner: CLI tools" ve "Beginner: Client libraries" eğitimleri,
  "Concepts" bölümü (QoS, executors, lifecycle).
- **Nav2 dokümantasyonu** (docs.nav2.org) — "Getting Started", "Setting Up the Robot" serisi
  (URDF, odometri, sensörler, footprint), "Tuning Guide".
- **ros2_control dokümantasyonu** (control.ros.org, Jazzy sürümü) — "Writing a Hardware Component",
  `diff_drive_controller` sayfası.
- **robot_localization dokümantasyonu** — EKF yapılandırması, `navsat_transform`.
- **Articulated Robotics** (YouTube serisi) — sıfırdan mobil robot + ROS 2, gömülü sistemciye çok uygun.
- Kitaplar: *Probabilistic Robotics* (Thrun, Burgard, Fox) — EKF, parçacık filtresi, SLAM'in teorisi;
  *Modern Robotics* (Lynch & Park) — kinematik.
