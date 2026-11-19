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
