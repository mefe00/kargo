# 0009 · Geliştirme Jetson'da (SSH + tmux), laptop yalnızca Foxglove

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-002a, T-002b, T-052; etkilenen: T-006, T-016, T-020
- **Değiştirdiği karar:** ADR-0001'in laptop kısmı ("laptopta Jazzy devcontainer")

## Bağlam
ADR-0001 laptopta (Ubuntu 26.04, NVIDIA GPU yok) bir Jazzy devcontainer'ı öngörüyordu. Pratikte:
- Jetson'da native Jazzy + Nav2 + ros2_control kuruldu ve doğrulandı (T-002a); sensörler (lidar,
  RealSense) ve GPU zaten Jetson'da.
- Laptoptan SSH + tmux ile Jetson'a bağlanıp Claude Code'u Jetson'da çalıştırmak kampüs Wi-Fi'sinde
  sorunsuz çalıştı; Jetson'a ekran/klavye bağlamak kablo karmaşası yaratıyordu.
- İki ayrı ortam (laptop container + Jetson native) "orada çalıştı, burada çalışmadı" farkları ve
  bakım yükü getirir.

## Karar
**Geliştirme makinesi Jetson'dır** (laptoptan SSH + tmux; Claude Code, derleme ve testler Jetson'da).
**Laptopta ROS kurulmaz; yalnızca Foxglove** ile uzaktan izleme yapılır.

Ayrıntı:
- Foxglove bağlantısı ADR-0006'daki gibi `foxglove_bridge` (WebSocket) üzerinden olur; DDS ağa açılmaz.
- Köprü yalnızca `127.0.0.1`'i dinler, laptop **SSH tüneliyle** bağlanır; kampüs ağına port açılmaz.
- Köprü varsayılan olarak **salt izleme** yetkisiyle çalışır (`capabilities: [connectionGraph, assets]`):
  istemciden yayın, servis çağrısı ve parametre değişikliği kapalıdır. Teleop gibi yazma yetkileri
  ancak T-052'de deadman/zaman aşımı ile açılır. PIN taşıyan topic'ler `topic_whitelist` dışında
  kalır (docs/05 §5).

## Gerekçe
- Tek ortam: sensör, GPU ve ROS aynı makinede; derlenen ve test edilen şey çalışan şeydir.
- Devcontainer bakımı (imaj, GPU/X11 geçişi, Ubuntu 26.04 uyumu) ortadan kalkar.
- ADR-0006 ile uyumlu: araç içi DDS yerel kalır, izleme tek bir WebSocket bağlantısıyla yapılır.
- SSH tüneli + localhost bağlama, köprünün varsayılanı olan "tüm ağa açık + tüm yetkiler"
  yapılandırmasının kampüs ağında araca komut verme riskini kaldırır.

## Değerlendirilen alternatifler
1. **Laptopta devcontainer (ADR-0001'in orijinal planı)** — bakım yükü ve iki ortam farkı; sensör ve
   GPU işleri zaten Jetson'da doğrulanmak zorunda. Simülasyon için ileride gerekirse yeniden açılır.
2. **Laptopta ROS + RViz, DDS'i ağa açmak (`SUBNET`)** — ADR-0006 ile çelişir; kampüs Wi-Fi'sinde
   multicast keşif kırılgan.
3. **Köprüyü tüm ağa açmak (`0.0.0.0`)** — basit ama ağdaki herkes araca yayın yapabilir; reddedildi.

## Sonuçlar
- Kazandıklarımız: tek, gerçek donanımlı ortam; laptopta kurulum yok; güvenli varsayılan uzak izleme.
- Kaybettiklerimiz / riskler:
  - Jetson'ın 8 GB belleği derleme, ROS ve Claude Code arasında paylaşılır (ağır derlemelerde izlenir).
  - RViz/Gazebo GUI'si yok: görselleştirme Foxglove ile yapılır; simülasyon (P2, T-020) Jetson'da
    başsız (`gz sim -s`) çalışır ve Foxglove ile izlenir, ya da devcontainer yeni bir görevle geri gelir.
  - Donanımsız/GPU'suz doğrulama CI'da (T-007) yapılır; değişmez.
- Etkilenen dosyalar: `docs/09_gelistirme_ortami.md`, `docs/06_test_stratejisi.md`,
  `docs/08_yol_haritasi.md`, `CLAUDE.md` §6, `tasks/backlog.yaml` (T-002b yeniden tanımlandı;
  T-006/T-016/T-020 notları).

## Geri dönüş maliyeti
Düşük — laptop devcontainer'ı bir görevle eklenir (`tools/ros-packages.txt` ve `tools/env.sh` zaten
ortak); bu kararın geri kalanı değişmez.
