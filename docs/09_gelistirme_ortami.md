# 09 · Geliştirme Ortamı

İki makine var: **Jetson** (araç üstü, hedef) ve **laptop** (geliştirme, simülasyon).
T-002 bu dokümandaki adımları script'lere (`tools/`) ve devcontainer'a dönüştürür.

## 1. Jetson Orin Nano

### İşletim sistemi
- **JetPack 7.2.x** (Jetson Linux 39.2, Ubuntu 24.04, kernel 6.8, CUDA 13). Orin Nano devkit için
  JetPack 7.2'den itibaren SD kart imajı yerine **USB belleğe yazılan birleşik ISO** ile kurulum
  yapılıyor; ISO, Jetson Linux'u microSD'ye veya NVMe SSD'ye kurar.
- Fabrika firmware'i eskiyse önce JetPack 6.x yolundan UEFI/QSPI firmware güncellemesi gerekebilir
  (NVIDIA'nın güncel Orin Nano kurulum kılavuzunu izle).
- Öneri: **NVMe SSD** (bag kaydı, harita, model dosyaları için hız ve ömür).
- Öneri: Operasyonda **headless** (masaüstü kapalı) → bellek ve CPU kazancı.
  Geliştirmede masaüstü açık kalabilir.

### ROS 2 ve paketler
- ROS 2 **Jazzy** — Ubuntu 24.04 arm64 için resmi apt paketleri (native kurulum, container gerekmez).
- Nav2, ros2_control, robot_localization, slam_toolbox, foxglove_bridge: Jazzy apt paketleri.
- RealSense: librealsense + realsense-ros. JetPack 7.2'de CUDA'lı derleme gerekebilir (T-016'da
  apt paketi ile kaynak derleme karşılaştırılır).
- **Isaac ROS 4.6** (opsiyonel, P6): Jetson Orin'i JetPack 7.2 + Jazzy ile destekleyen ilk sürüm.
  4.6 belgeleri L4T R39.2.0 ile doğrulanmış; JetPack 7.2.1 (R39.2.1) üzerinde önce temiz bir ortamda
  örnek veriyle doğrula, sonra projeye al.

### Cihaz izinleri ve isimleri (udev)
Kodda `/dev/ttyUSB0` yok; profil `/dev/kargo/<ad>` sembolik bağlarını kullanır. Örnek kural
(`tools/udev/99-kargo.rules`, T-015):

```
# RPLIDAR A1 (CP2102 köprüsü) — seri numarasıyla
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", ATTRS{serial}=="<SERI>", SYMLINK+="kargo/lidar", GROUP="dialout", MODE="0660"
# Seri numarası olmayan adaptörler (ör. bazı CH340'lar) için USB port yolu ile:
SUBSYSTEM=="tty", KERNELS=="1-2.1:1.0", SYMLINK+="kargo/motor_front", GROUP="dialout", MODE="0660"
```

> Dikkat: Aynı model iki ucuz USB-TTL adaptörünün (ör. CH340) çoğunda benzersiz seri numarası
> yoktur → ikisini ayırt etmek için port yolu kullanılır (kablo hep aynı porta takılmalı) veya
> seri numaralı adaptör (FTDI/CP2102) tercih edilir.

Kullanıcı grupları: `dialout` (seri), `gpio` (GPIO, kurulumda oluşturulur), `video`, `plugdev`.

### Güç modu
`nvpmodel -q` ile mevcut modu kaydet; `docs/03_hesaplama_haritasi.md` §6.

## 2. Laptop (Ubuntu 26.04, AMD Radeon iGPU, NVIDIA GPU yok)

- ROS 2 Jazzy'nin resmi paketleri Ubuntu 24.04 içindir → laptopta **devcontainer** kullanılır:
  `osrf/ros:jazzy-desktop-full` tabanlı imaj + Nav2, ros2_control, Gazebo Harmonic, araçlar.
- Gazebo/RViz GUI: container'a `/dev/dri` (AMD iGPU, Mesa) ve X11/Wayland soketi geçirilir.
- **CUDA/TensorRT/Isaac ROS laptopta yok.** GPU kodu `KARGO_WITH_CUDA=OFF` ile derlenir, algılama
  `mock`/`cpu` backend ile test edilir. GPU işleri yalnızca Jetson'da doğrulanır.
- VS Code: "Dev Containers" eklentisi ile repo container içinde açılır.

## 3. Ağ

- Jetson ve laptop aynı ağda. `ROS_DOMAIN_ID` projeye özgü sabit bir değer (ör. 42).
- Operasyonda Jetson: `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` (DDS trafiği Wi-Fi'ye taşmaz).
- Uzaktan izleme: Jetson'da `foxglove_bridge` (WebSocket), laptopta Foxglove uygulaması.
- Geliştirmede laptop RViz'i ile doğrudan DDS gerekirse geçici olarak `SUBNET` kullanılır;
  kalıcı yapılandırma değildir.
- RMW: Jazzy varsayılanı ile başla; keşif/Wi-Fi sorunlarında Cyclone DDS veya Zenoh ölçümle
  değerlendirilir (ADR gerekir).

## 4. Claude Code ile çalışma

- **Donanımsız işler** (P0, P2, mantık/test yazımı): Claude Code'u laptopta, devcontainer'daki repo
  üzerinde çalıştır.
- **Donanım/GPU işleri** (P1, P3–P6 saha kısımları): Jetson'a SSH (ör. VS Code Remote-SSH) ile
  bağlanıp Claude Code'u orada çalıştır veya laptopta yazıp Jetson'da derle/çalıştır.
- Her oturumda Claude Code `CLAUDE.md`'yi otomatik okur. Başlangıç komutu: `/task next`.
- Kullanışlı skill'ler: `/task`, `/new-driver`, `/bench-test`, `/adr`, `/explain`, `/perf-check`.
