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

### Kurulum script'i (T-002)
Tekrarlanabilir kurulum `tools/setup_jetson.sh` ile yapılır. Script **idempotent**: her adım önce
kontrol eder, yalnızca eksik olanı yapar; ikinci çalıştırma `Summary: 0 change(s)` der.

```bash
cd ~/kargo
tools/setup_jetson.sh --check          # neyin eksik olduğunu listeler; root gerekmez, hiçbir şey değiştirmez
sudo tools/setup_jetson.sh             # eksikleri uygular (sudo ile, kendi kullanıcı hesabından)
sudo tools/setup_jetson.sh --refresh   # ek olarak rosdep önbelleğini tazeler
source tools/env.sh                    # her yeni terminalde; istersen ~/.bashrc'ye kendin ekle
```

Adımlar: ön kontrol (aarch64, Ubuntu 24.04, L4T R39, UTF-8; güç modu ve L4T yalnızca yazdırılır) →
apt `universe` bileşeni → ROS 2 apt deposu (`ros2-apt-source` paketi; anahtarı kendisi yeniler) →
`tools/ros-packages.txt` paketleri → `rosdep init` → `rosdep update` (kullanıcı adına, önbellek
yoksa) → `rosdep install --from-paths src` (çalışma alanı sistem bağımlılıkları) → gruplar
(`dialout`, `gpio`, `video`, `plugdev`).

- Paket listesi `tools/ros-packages.txt`, laptop devcontainer'ı ile **ortak** tek kaynak.
  Çalışma alanının `package.xml` bağımlılıkları buraya yazılmaz; onları rosdep kurar.
- Script güç moduna (`nvpmodel`/`jetson_clocks`), `apt upgrade`'e ve `~/.bashrc`'ye **dokunmaz**.
- Çıkış kodları: `0` tamam, `1` hata, `2` bekleyen adım var (`--check`).
- `gpio` grubu erişimi gerçekten veriyor: `/dev/gpiochip*` `root:gpio 0660`, kural JetPack'in
  `/lib/udev/rules.d/60-jetson-gpio-common.rules` dosyasında. Grup değişikliği yeniden oturum açınca geçerli olur.

**Doğrulanan referans sistem (T-002, 2026-11-19):** Orin Nano 8GB Super devkit, NVMe 256 GB;
L4T R39.2.1 (`nvidia-l4t-core 39.2.1`) = JetPack 7.2.1, Ubuntu 24.04.5, kernel 6.8.12-tegra.
CUDA 13.2, cuDNN 9.20, TensorRT 10.16, VPI 4.1 kurulu; `nvidia-jetpack` meta-paketi kurulu değil
(Q-13). `ros2-apt-source 1.3.0`, `rmw_fastrtps_cpp`, 358 `ros-jazzy-*` paketi (`/opt/ros/jazzy` 751 MB).

**Karşılaşılan durumlar ve sorunlar:**
- İlk çalıştırma: 872 yeni paket (indirme 346 MB, diskte +2,1 GB). Ayrıca bağımlılıkların istediği
  13 Ubuntu kütüphanesi `noble-updates`'ten yükseltildi (zlib1g, libxml2, libsqlite3, libprotobuf,
  poppler…). Bu genel bir `apt upgrade` değil; L4T/NVIDIA paketlerine dokunulmadı.
- `ros-jazzy-nav2-bringup` Gazebo'yu da çekiyor (`nav2_minimal_tb3/tb4_sim`, `ros_gz_sim`,
  `ros_gz_bridge`; 20 `gz`/`ros-gz` paketi, ~235 MB). Geliştirme için sorun değil; headless
  operasyon imajında kendi launch'larımız hazır olunca listeden çıkarılabilir.
- rosdep çalışma alanı için yalnızca `ros-jazzy-ament-cmake-clang-format`'ı ek olarak kurdu.
- Zararsız uyarılar: `update-alternatives: warning: skip creation of ...man1...` (eksik man
  sayfaları), `vcstools ... SyntaxWarning: invalid escape sequence` (Python 3.12).
- `ros2 doctor`: 5/5 kontrol geçti. "X has been updated to a new version" uyarıları apt deposunun
  rosdistro indeksinin gerisinde kalmasından geliyor (`apt list --upgradable` boş); `kargo_*`
  paketleri rosdistro'da olmadığı için "Cannot find the latest versions" normal.
- ROS `setup.bash`, `set -u` altında `AMENT_TRACE_SETUP_FILES: unbound variable` ile duruyor →
  `env.sh` bunu çözüyor (§3).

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

Referans Jetson'da doğrulandı (T-002, 2026-11-19): `/etc/nvpmodel.conf` →
`nvpmodel_p3767_0003_super.conf`, modlar `15W(0) 25W(1) MAXN_SUPER(2)`, dosyadaki varsayılan 25W;
`nvpmodel -q` → `MAXN_SUPER` (id 2). Yani JetPack 7.2.1'de Super modları listede, ek düzeltme
gerekmedi. `setup_jetson.sh` her çalıştığında güç modunu ve listeyi yalnızca yazdırır, değiştirmez.

## 2. Laptop (Ubuntu 26.04, AMD Radeon iGPU, NVIDIA GPU yok)

- ROS 2 Jazzy'nin resmi paketleri Ubuntu 24.04 içindir → laptopta **devcontainer** kullanılır:
  `osrf/ros:jazzy-desktop-full` tabanlı imaj + Nav2, ros2_control, Gazebo Harmonic, araçlar.
- Gazebo/RViz GUI: container'a `/dev/dri` (AMD iGPU, Mesa) ve X11/Wayland soketi geçirilir.
- **CUDA/TensorRT/Isaac ROS laptopta yok.** GPU kodu `KARGO_WITH_CUDA=OFF` ile derlenir, algılama
  `mock`/`cpu` backend ile test edilir. GPU işleri yalnızca Jetson'da doğrulanır.
- VS Code: "Dev Containers" eklentisi ile repo container içinde açılır.

## 3. Ağ

- Jetson ve laptop aynı ağda. `ROS_DOMAIN_ID=42`, projeye özgü sabit değer (`tools/env.sh`).
- Operasyonda Jetson: `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` (DDS trafiği Wi-Fi'ye taşmaz).
  `tools/env.sh` bunu **her zaman** ayarlar. Geçici değişiklik yalnızca açık değişkenle yapılır:
  `KARGO_DISCOVERY_RANGE=SUBNET source tools/env.sh` (domain için `KARGO_ROS_DOMAIN_ID`).
  `ROS_LOCALHOST_ONLY` Jazzy'de kullanımdan kalktı, kullanma.
- **Tuzak (T-002'de bulundu):** Jazzy'nin `ros_environment` paketi `/opt/ros/jazzy/setup.bash`
  source edilirken değişken boşsa `ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET` yapıyor
  (`share/ros_environment/environment/1.ros_discovery.dsv`: `set-if-unset`). Yani yalnızca ROS'u
  source etmek DDS'i alt ağa açar. "Önceden ayarlı değeri koru" mantığı bu yüzden işe yaramaz;
  `env.sh` devralınan değeri ezer ve kabukta farklı bir değer varsa `[kargo] note:` ile söyler.
  Kontrol: `printenv ROS_AUTOMATIC_DISCOVERY_RANGE` → `LOCALHOST`.
- `env.sh`, `set -u` ile çalışan script'lerden de source edilebilir; ROS setup dosyaları tanımsız
  değişken kullandığı için `nounset` onları yüklerken geçici olarak kapatılır.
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
- Jetson'a SSH (ekransız çalışma, 2026-11-19'da kuruldu): `ssh mefe@<jetson-ip>` (IP: Jetson'da
  `hostname -I`). Kampüs Wi-Fi'si cihazların birbirini görmesini engelliyorsa: laptopu Jetson'ın
  **USB-C** portuna kabloyla bağla → Jetson'ın USB ağ arayüzü (`l4tbr0`) sabit `192.168.55.1`
  adresinde: `ssh mefe@192.168.55.1`.
- Oturumu `tmux` içinde aç ki SSH koparsa Claude Code çalışmaya devam etsin:
  `tmux new -A -s kargo`, sonra `cd ~/kargo && claude` (son konuşmaya dönmek için `claude --continue`).
  Kopunca tekrar bağlan ve `tmux attach -t kargo`.
- Her oturumda Claude Code `CLAUDE.md`'yi otomatik okur. Başlangıç komutu: `/task next`.
- Kullanışlı skill'ler: `/task`, `/new-driver`, `/bench-test`, `/adr`, `/explain`, `/perf-check`.
