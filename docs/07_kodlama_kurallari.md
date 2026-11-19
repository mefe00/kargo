# 07 · Kodlama Kuralları

## 1. Dil seçimi

| C++20 (rclcpp) | Python 3 (rclpy) |
|---|---|
| Donanım eklentileri, sürücüler, codec'ler | Görev FSM'i (`kargo_mission`) |
| `kargo_safety` (arbiter, health monitor) | Kimlik sağlayıcıları (keypad PIN birleştirici vb.) |
| Algılama pipeline'ları (GPU) | Launch dosyaları, profil yükleyici |
| Yüksek frekanslı/kritik her şey | Araçlar, analiz scriptleri, testler (pytest) |

Kural: Gecikme veya güvenlik açısından kritik olan **C++**; sık değişen iş mantığı ve araçlar **Python**.

## 2. Paket iskeleti (C++)

```
kargo_<ad>/
├── CMakeLists.txt
├── package.xml                 # format 3
├── include/kargo_<ad>/         # public başlıklar
├── src/                        # implementasyon + node kabukları
├── src/<ad>_parameters.yaml    # generate_parameter_library tanımı
├── config/                     # varsayılan parametreler (profil/saha bunları ezer)
├── launch/                     # yalnızca bu pakete ait küçük launch'lar
├── plugins.xml                 # pluginlib export (varsa)
└── test/                       # gtest + launch_testing
```

## 3. ROS 2 kalıpları

- **Lifecycle:** Sürücüler ve çekirdek düğümler `rclcpp_lifecycle::LifecycleNode`.
  `on_configure` (kaynak ayır, parametre oku/doğrula) → `on_activate` (yayınla, donanımı aç) →
  `on_deactivate` (güvenli duruma al) → `on_cleanup`. Kurucu (constructor) hafif olur.
- **Component:** Her düğüm `rclcpp_components` ile component olarak kaydedilir
  (`RCLCPP_COMPONENTS_REGISTER_NODE`) → aynı süreçte birleştirilebilir, intra-process açılabilir.
- **Parametreler:** `generate_parameter_library` ile tipli, doğrulamalı (aralık, enum, boş olmama).
  Sihirli sayı yok; varsayılanlar güvenli tarafta.
- **Callback'ler:** Kısa ve bloklamasız. Uzun iş → ayrı thread/worker + sonuç topic'i.
  Senkron servis çağrısı callback içinde yok (async + future/callback).
- **Callback grupları:** Birbirini beklememesi gereken işler ayrı `MutuallyExclusive` gruplara;
  executor `MultiThreadedExecutor`.
- **QoS:** Yalnızca `kargo_common::qos::{sensor_image, sensor_scan, sensor_imu, command, state_latched, events, default_qos}()`
  (tanımlar: `contracts/qos_profiles.yaml`).
- **Zaman:** `this->now()` (sim zamanına uyumlu). Sensör mesajlarında zaman damgası mümkünse
  ölçüm anı. Süreler `rclcpp::Duration`/`std::chrono`.
- **Log:** `RCLCPP_*`; döngülerde `*_THROTTLE`. Log mesajları İngilizce, bağlam içerir
  (`"Board 'front': checksum mismatch (got 0x%04X)"`).
- **Diagnostics:** Her sürücü `diagnostic_updater` ile en az: bağlantı durumu, frekans, hata sayacı.
- **Hata yönetimi:** Döngü/kritik yolda istisna fırlatma; `tl::expected`/`std::optional`/hata kodu.
  Yapılandırma hatasında `on_configure` → `FAILURE` + açık mesaj.

## 4. C++ stili

- C++20; `-Wall -Wextra -Wpedantic -Werror` (üçüncü parti başlıklar hariç).
- clang-format (Google tabanlı, 100 sütun), clang-tidy (modernize, bugprone, performance).
- İsimler: `snake_case` fonksiyon/değişken, `PascalCase` tip, `kConstant`, üye `member_`.
- Birimler isimde: `wheel_radius_m`, `timeout_ms`, `speed_mps`, `yaw_rate_rps`.
- Sahiplik: `std::unique_ptr` varsayılan; ham `new/delete` yok.
- RT/kritik döngüde: tahsis yok, kilit kısa, `std::string` birleştirme yok.

## 5. Python stili

- `ruff` (lint + format), tip ipuçları zorunlu, `mypy` hedef.
- Mantık sınıfları ROS'tan bağımsız (pytest ile doğrudan test), düğüm ince kabuk.
- FSM tablo tabanlı: durumlar `Enum`, geçişler veri yapısında; her geçişin testi.

## 6. CMake

- `KARGO_WITH_CUDA` (varsayılan: CUDA bulunursa ON) — OFF iken GPU backend'leri derlenmez,
  mock/CPU backend'leri derlenir.
- Test hedefleri `if(BUILD_TESTING)` içinde; `ament_add_gtest`, `add_launch_test`.

## 7. Git

- Branch: `task/T-xxx-kisa-ad`. `main` her zaman derlenir.
- Commit: Conventional Commits — `feat(safety): add latched estop state`,
  `fix(hardware): handle partial uart frames`, `docs(adr): 0009 lidar selection`.
- Büyük dosyalar (bag, model, harita görselleri) git dışı; harita YAML+PGM küçükse saha
  dizininde tutulabilir.
