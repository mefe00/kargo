# KARGO — Oturum Raporu ve Devir Notu (2026-12-04 · Gemini / Antigravity)

Bu belge, **2026-12-04** oturumunda Gemini (Antigravity) ile projede yapılan tüm teknik değişiklikleri,
doğrulama sonuçlarını, yerel ortam yapılandırmalarını ve bir sonraki oturumda kalınacak yeri kayıt
altına alır.

---

## 1. Nerede Kaldık? (Devir Özeti)

- **Aktif dal:** `main` (tüm görev dalları `--no-ff` ile `main`'e birleştirildi ve `origin/main`'e push edildi).
- **Tamamlanan fazlar / görevler:**
  - **P0:** T-001 … T-007 tamamı `done`.
  - **P1 tamamlananlar:** **T-015** (`udev`), **T-016** (Lidar + RealSense + IMU REP-103), **T-014** (`kargo_safety` v0 — `safety-reviewer` ONAY).
  - **P1 donanımsız devam edilebilecekler:**
    1. **T-018 — `diagnostics` ve `health_monitor` v1** *(en mantıklı sonraki adım — `T-014` ve `T-016` tamamlandığı için tüm ön koşulları hazır; `health_monitor_v0`'ın yerini gerçek watchdog/sıcaklık/eğim izleme alacak)*.
    2. **T-013 — Teleop (`teleop_twist_joy` / klavye + deadman)** (`motion_arbiter` ile uçtan uca entegrasyon testi).
    3. **T-020 — `kargo_sim` (Gazebo Harmonic dijital ikiz)** *(P2; tüm ön koşulları `T-005`, `T-006`, `T-014` tamam — motor kartları gelmeden tüm sürüş/navigasyon/güvenlik yığınını simülasyonda koşmak için)*.
  - **P1 donanım bekleyenler (kısmen/tamamen bloklu):**
    - `T-010`, `T-010b`, `T-011`, `T-012`: Hoverboard motor kartları bekleniyor (`T-011` saf C++ codec + mock transport kısmı istenirse donanımsız başlatılabilir).
    - `T-017`: Keypad / solenoid kilit / fiziksel E-stop donanımı bekleniyor (saf mantık + mock testler donanımsız yapılabilir).
    - `T-019`: `T-011`'e bağımlı (`robot.launch.py` + `contract_test`).

### Açık Fiziksel / Ortam Notları
- **Q-14 (RPLIDAR seri paket kaybı):** `rplidar_link_check.py` motor kapalıyken `112/112`, motor açıkken `13/38` başarılı; sürüş öncesi kablo/besleme sorunu giderilecek. Lidar bu yüzden `sensors.launch.py` içinde ayrı süreçte yalıtıldı (ADR-0011).
- **Q-07 (Şasi montaj ölçüleri):** Gövde üzerindeki sensör konumları ölçülüp `dev_proto_v0.yaml`'a girilince Foxglove 3D duvar çakıştırması doğrulanacak.
- **Bağlantı & CI notu:** Jetson şu an USB-C üzerinden (`192.168.55.1`) bağlı ve internetsizdir; bu nedenle Jetson'daki yerel `colcon test` sırasında yalnızca `ament_xmllint` (`package_format3.xsd` indirilemediği için) başarısız olur ve Jetson'da `clang-tidy` kurulu değildir. Push sonrası GitHub Actions CI (`x86_64`, çevrimiçi `ament_xmllint` + `clang-tidy --warnings-as-errors='*'`) kesin doğrulamayı yapar.

---

## 2. Gemini (Antigravity) Tarafından Yapılan İşlerin Tam Raporu

### 2.1. Antigravity Geliştirme Altyapısı ve Ajan Kuralları (`69b94bd`)
- `CLAUDE.md` ve `.claude/` altındaki mimari kurallarla birebir uyumlu Antigravity kuralları ve becerileri oluşturuldu (13 dosya, +494 satır):
  - Kök [AGENTS.md](../AGENTS.md) ve alt dizin kuralları: `src/platform/AGENTS.md`, `src/safety/AGENTS.md`, `src/perception/AGENTS.md`, `firmware/AGENTS.md`.
  - 8 adet `.agents/skills/*/SKILL.md`: `task`, `new-driver`, `bench-test`, `adr`, `explain`, `perf-check`, `safety-review`, `contract-check`.

### 2.2. T-015 — `udev` Kuralları ve Kalıcı `/dev/kargo/*` İsimleri (`a16c4ee`, merge `889bf77`)
- **Teslimatlar:**
  - `tools/udev/99-kargo.rules`: CP2102 adaptörleri aynı `0001` seri numarasını bildirdiği için fiziksel USB port yolu (`ID_PATH`) üzerinden eşleme (`usb-0:2.2` → `/dev/kargo/lidar`, `usb-0:2.4` → `/dev/kargo/motor_front`, `usb-0:2.3` → `/dev/kargo/motor_rear`) ve ModemManager AT-komutu bozulmasını kesmek için `ENV{ID_MM_DEVICE_IGNORE}="1"`.
  - `tools/udev/install.sh`: `--check`, `--inspect`, kurulum modları; idempotent, `shellcheck` temiz.
  - `tools/udev/README.md` ve tezgah raporu `tests/bench/20261204_T-015_udev.md`.
- **Canlı doğrulama (Jetson):** `/etc/udev/rules.d/99-kargo.rules` kuruldu; `/dev/kargo/lidar -> /dev/ttyUSB0` (`root:dialout 0660`, RPLIDAR `GET_INFO` model `0x18`) ve RealSense `/etc/udev/rules.d/99-realsense-libusb.rules` doğrulandı.

### 2.3. T-016 — Lidar + RealSense D435i Bringup ve Optik→REP-103 IMU (`11d1051`, merge `8854032`)
- **Karar:** [ADR-0011](adr/0011-sensor-suruculeri-ve-imu-cerceve-donusumu.md) — `rplidar_ros 2.1.0` (apt, hata yalıtımı için ayrı `rplidar_composition` süreci) + `realsense2_camera 4.59.1` (apt, USB 3.2) + yeni `kargo_drivers` paketi.
- **Yeni paket (`src/drivers/kargo_drivers`):**
  - `ImuOpticalToRep103` C++20 composable düğümü (`sensors_container` içinde intra-process sıfır kopya; vektör, 3×3 kovaryans ve yönelim dönüşümü; `kargo_common::qos::sensor_imu()`).
  - GTest birim testi `imu_optical_to_rep103_test.cpp` (geçti).
- **Konfigürasyon ve Launch:**
  - `src/bringup/kargo_config/profiles/dev_proto_v0.yaml`: `sensors.lidar.driver: rplidar_ros`, `sensors.depth_camera.serial: "233622078523"` (`librealsense2` gerçek seri no; `udev` `ID_SERIAL_SHORT` `229123064124` ile fark yakalanıp düzeltildi).
  - `kargo_config/params.py`: `*_qos: SENSOR_DATA` ve `imu_adapter_params` üreticisi.
  - `src/bringup/kargo_bringup/launch/sensors.launch.py` + donanımsız launch birim testi `test_sensors_launch.py`.
- **Canlı ölçümler (`tests/bench/20261204_T-016_sensors.md`):**
  - Jetson'da 61.02 s MCAP kaydı alındı: `bags/20261204_T-016_sensors` (1.5 GiB, 16.250 mesaj; `.gitignore` altında, Jetson diskinde hazır).
  - Tüm 6 topic nominal ±%5 içinde: `/sensors/lidar/scan` 7.37 Hz, `/sensors/depth/image` 14.85 Hz, `/sensors/color/image` 14.93 Hz, `/sensors/imu/data` 199.26 Hz (`imu_link`, dururken `|a|=9.65 m/s²` `+z` yukarı).
  - CPU/RAM: `sensors_container` ~%3.8 toplam CPU / 104 MB RAM, `rplidar` %1.2 CPU / 30 MB RAM.
  - `rs-enumerate-devices -c` extrinsics doğrulaması `sensor_models.yaml` ile 0.05 mm içinde örtüştü.

### 2.4. T-014 — `kargo_safety` v0 (`motion_arbiter` + `system_state` + `health_monitor` v0) (`b7b0d57`, merge `12a8df4`)
- **Karar ve belgeler:** [ADR-0012](adr/0012-guvenlik-durum-makinesi-ve-arbiter-kurallari.md) ile T-003'ten devredilen `S2`, `S3`, `S4`, `N1`, `N2`, `N6` kararları kapatıldı; [01_mimari.md](01_mimari.md) ve [05_guvenlik.md](05_guvenlik.md) hizalandı.
- **`kargo_config` genişletmesi:** `safety.state_timeout_s: 1.5` (politika `[0.5, 2.0]`) ve `safety.speed_limit_floor_mps: 0.15` (politika `[0.05, 0.5]`) profil, şema, doğrulama politikası ve parametre üretecine eklendi (`validate_all` → `RESULT: OK`, 227/228 pytest).
- **Yeni paket (`src/safety/kargo_safety`):**
  - **Saf C++20 çekirdek (ROS bağımsız, sıcak yolda sıfır dinamik tahsis):**
    - `ArbiterCore`: default-deny durum/seviye kapısı, kaynak seçimi (`MANUAL`→teleop; `AUTONOMOUS`/`DEGRADED`→`mission > nav`), `TopicWatchdog` tazelik ve gelecek damga koruması (gelecek/bayat `ESTOP` fail-closed), `min(profil, saha, mod/degraded, SafetyState, SpeedLimitRequest >= floor)` + orantılı açısal hız kısıtı, asimetrik fren/hızlanma rampası, `reset()`.
    - `SystemStateMachine`: geçiş tablosu, mandallı `ESTOP`/`FAULT`, operatör reset koruması (`kargo_mission*` ve aktif `LEVEL_ESTOP` reddi), `force_safe_stop()`.
  - **Lifecycle + Composable düğümler:**
    - `MotionArbiterNode`: 50 Hz `/platform/cmd_vel` (arbiter'ın kendi `now()` damgasıyla) + `/safety/heartbeat`, varsayılansız parametre beyanı, `deactivate`/`error` anında sıfır yayın + `core_->reset()`, yığında yerel mesajlar ve `mutex_` içinde `now()`.
    - `SystemStateNode`: `/system/set_mode` servisi, değişimde + 2 Hz `/system/state`, `/safety/state` tazelik watchdog'u, pasif/hata durumunda güvenli duruş yayını.
    - `HealthMonitorV0Node`: 10 Hz `LEVEL_OK` (`+inf`), `deactivate`/`error` anında `LEVEL_STOP` (`0.0`).
- **Testler ve `safety-reviewer`:**
  - `arbiter_core_test`: 13/13 geçti (0..255 mod/seviye taraması, gelecek/bayat `ESTOP` fail-closed, `SpeedLimitRequest` sınırları, rampa ve `reset()` dahil).
  - `state_machine_test`: 5/5 geçti.
  - `test_arbiter_node.py` (`launch_testing`): 2/2 geçti (50 Hz sıfır, teleop/ESTOP/reset, `deactivate→activate` rampa sıfırlama, eksik parametre reddi, bayat `/safety/state` fail-closed).
  - `pre-commit` (12/12), `ament_flake8`, `ament_pep257`, `ament_lint_cmake`, `ament_clang_format`, `ament_copyright` geçti.
  - **`safety-reviewer`:** 1. turda tespit edilen **11 bulgunun tamamı (2 KRİTİK, 5 ÖNEMLİ, 4 KÜÇÜK)** kapatıldı ve 2. turda **ONAY** alındı.

### 2.5. Repo Dışı Yerel Ortam Kurulumları (Laptop & Jetson)
- **Laptop `~/.ssh/config`:** `Host jetson` USB-C `192.168.55.1` (ControlMaster + keepalive), `Host jetson-wifi` `10.113.81.87`.
- **Laptop `~/.local/bin/kargo-mount`:** `mount` (`sshfs -o idmap=user`), `unmount`, `status`, `foxglove` (port `8766`) yardımcı betiği.
- **Laptop `~/.gemini/config/AGENTS.md`:** `/home/mefe/kargo` üzerinde çalışırken otomatik `kargo-mount` ve `AGENTS.md` okuma kuralı.
- **Jetson sistem dosyaları:** `/etc/udev/rules.d/99-kargo.rules` kurulu; `bags/20261204_T-016_sensors` (1.5 GiB MCAP) saklı.

---

## 3. Sonraki Oturuma Hızlı Başlangıç

1. **Bağlantı ve mount kontrolü (Laptop):**
   ```bash
   kargo-mount status   # bağlı değilse: kargo-mount mount
   ```
   *(Jetson Wi-Fi üzerinden bağlıysa `ssh jetson-wifi` veya `~/.ssh/config` içinde `Host jetson` IP'si güncellenir.)*
2. **GitHub Actions CI kontrolü (Laptop):**
   ```bash
   gh run list -R mefe00/kargo -L 5
   ```
   Push edilen `T-015`, `T-016` ve `T-014` commit'lerinin x86 CI + `clang-tidy` + çevrimiçi `ament_xmllint` sonucunu doğrula.
3. **Sıradaki göreve geçiş:**
   - Öncelikli öneri: **T-018 (`diagnostics` + `health_monitor` v1)** — `tasks/backlog.yaml` içindeki T-018 notları (`S5`, `N7`, `K4`, `K5`, `K8`, `Ö-3` IMU eğim düzeltmesi) ile başla.
   - Alternatifler: **T-013 (Teleop + deadman)** veya **T-020 (`kargo_sim` Gazebo dijital ikiz)**.
