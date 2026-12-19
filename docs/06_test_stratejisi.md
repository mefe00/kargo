# 06 · Test Stratejisi

> İlke: Donanıma ne kadar geç çıkarsak hata o kadar ucuz bulunur. Her seviye bir alttakine güvenir.

## 1. Test seviyeleri

| Seviye | Ne test eder | Araç | Nerede koşar | Ne zaman |
|---|---|---|---|---|
| **S0 Statik** | Biçim, lint, tip | `ament_lint_auto` (clang-format, cpplint/clang-tidy, flake8/ruff, xmllint), `check_urdf`, YAML şema | Jetson, CI | Her commit |
| **S1 Birim** | Saf mantık: codec, kinematik, arbiter, FSM geçişleri, profil doğrulayıcı | GoogleTest (C++), pytest (Python) | Jetson, CI | Her commit |
| **S2 Bileşen** | Tek düğüm/küçük grup: topic çıkıyor mu, QoS/frame doğru mu, parametre hataları | `launch_testing` + mock donanım (`mock_components/GenericSystem`) | Jetson, CI | Her PR |
| **S3 Sözleşme** | Çalışan sistem `contracts/` ile uyumlu mu (ad, tip, QoS, frekans, TF) | `contract_test` (T-019'da yazılır) | Sim, Jetson | Her PR (sim), haftalık (Jetson) |
| **S4 Simülasyon senaryosu** | Uçtan uca davranış: A→B navigasyon, engel, teslimat döngüsü, failsafe senaryoları | Gazebo Harmonic + launch_testing | Jetson, başsız gz (CI'da opsiyonel, ağır) | Her faz sonu, ilgili PR'lar |
| **S5 Kayıt tekrarı (replay)** | Algılama/lokalizasyon regresyonu gerçek veriyle | rosbag2/MCAP + metrik scriptleri | Jetson | Algılama/lokalizasyon değişikliklerinde |
| **S6 Tezgah (HIL)** | Gerçek donanım, tekerlekler havada | `tests/bench/` prosedürleri (`/bench-test`) | Jetson + araç | Donanım görevlerinde |
| **S7 Saha** | Gerçek ortam, ölçülebilir kriterler | `tests/field/` test kartları | Araç | Kilometre taşlarında |
| **Performans** | Gecikme, CPU/GPU, bellek, sıcaklık bütçeleri | tegrastats, ros2_tracing, Nsight (`/perf-check`) | Jetson | Algılama değişikliği, faz sonları |

## 2. Kurallar

- **Mantık ROS'tan ayrılır.** Codec, kinematik, arbiter kararı, FSM geçişleri saf fonksiyon/sınıf
  olarak yazılır → S1'de milisaniyede test edilir. ROS düğümü ince bir kabuktur.
- **Golden vector:** Protokol codec'leri için bilinen bayt dizileri ↔ beklenen değerler tablosu.
  Aynı vektörler ileride MCU firmware testlerinde de kullanılır.
- **Her güvenlik satırı test edilir:** `docs/05_guvenlik.md` §4'teki her satırın `Test` sütunu dolu olmalı.
- **Mock her zaman var:** Her donanım eklentisinin mock'u CI'da koşar; GPU kodu `KARGO_WITH_CUDA=OFF` ile derlenir.
- **Deterministik testler:** Sim testlerinde `use_sim_time: true`; rastgelelik tohumlanır;
  zamanlamaya bağlı testler bekleme yerine koşul + zaman aşımı kullanır.
- **Flaky test = hata.** Kararsız test atlanmaz (`skip`), kök nedeni bulunur veya görev açılır.

## 3. Definition of Done (bir görevin "bitti" sayılması)

- [ ] Tüm kabul kriterleri test veya kayıtlı doğrulamayla kapandı
- [ ] `colcon build` uyarısız, `colcon test` yeşil
- [ ] Yeni topic/servis/parametre sözleşmede ve profil şemasında
- [ ] Mock/sim karşılığı var (donanım eklentisiyse)
- [ ] Hareket/güvenlik koduysa `safety-reviewer` ONAY verdi
- [ ] Gerekirse ADR yazıldı, dokümanlar güncellendi
- [ ] `backlog.yaml` güncellendi, "Ne öğrendik?" yazıldı

## 4. Simülasyon kapsamı (kargo_sim)

Simülasyon **aynı launch dosyalarını** `profile:=sim` ile çalıştırır. Farklar yalnızca profilde:
`gz_ros2_control/GazeboSimSystem` donanımı, Gazebo lidar/derinlik/IMU sensörleri, `ros_gz_bridge`
ile sözleşme topic'lerine köprü, tespit için `mock` backend.

Senaryo seti (S4):
1. Boş koridor A→B, 10 tekrar, hedefe varış toleransı.
2. Statik engel (kutu) rota üzerinde → etrafından dolaşma.
3. Hareketli engel (yaya modeli) → yavaşla/bekle.
4. Tam teslimat döngüsü (sahte keypad girişiyle).
5. Failsafe: lidar topic'i kesilir → araç ≤ 0.5 s içinde durur.
6. Failsafe: komut kaynağı susar → arbiter sıfır üretir.

## 5. Saha testleri

Şablon: `tests/field/test_karti_sablonu.md`. Her test kartı: amaç, ortam, ön koşullar, adımlar,
ölçülen metrikler (başarı oranı, ortalama süre, müdahale sayısı, en yakın engel mesafesi),
kayıtlar (bag dosyası adı), sonuç ve aksiyonlar.

MVP kabul testi: `docs/00_vizyon_ve_senaryo.md` §6 — 10 teslimattan ≥ 9'u müdahalesiz.

## 6. Sürekli entegrasyon — CI (T-007)

`.github/workflows/ci.yaml` her `main` / `task/**` push'unda, her PR'da ve elle (Actions →
CI → Run workflow) koşar. Yalnızca `*.md` / `docs/` değişen push'ta koşmaz; aynı branch'e yeni push
gelirse eski koşu iptal edilir. Makine: GitHub'ın Ubuntu 24.04 (x86_64) runner'ı, GPU ve donanım yok.
Jetson (arm64) aynı komutları yerelde koşar; mimari farkı böyle kapanır (ADR-0001).

| İş | Ne yapar | Kırmızıysa |
|---|---|---|
| **Static checks** | `pre-commit run --all-files` (biçim, ruff, clang-format, YAML/XML söz dizimi, büyük dosya, özel anahtar) + `yamllint --no-warnings .` (`.yamllint.yaml`: bozuk YAML/çift anahtar/girinti hata, uzun satır yalnızca uyarı) | Yerelde `pre-commit run --all-files`; çoğu düzeltmeyi kendisi yapar |
| **Build, test, validate** | `ros:jazzy-ros-base` container → `rosdep install` → `colcon build` (`KARGO_WITH_CUDA=OFF`) → `colcon test` + `colcon test-result --verbose` → `validate_all` → `clang-tidy` | Log'da ilk `FAILED`/`DEFECT`/`error:` satırı; test logları "colcon-logs" artifact'ında (7 gün) |

### Profil kapısı: `validate_all`

```bash
ros2 run kargo_config validate_all --config-dir src/bringup/kargo_config
```

Her aktif profili ve her sahayı her modda doğrular. Her satır üç durumdan biri:

- **READY** — bu mod başlatılabilir.
- **WAITING (N pending)** — yalnızca "henüz yok" hataları: ölçülecek `TBD`, flaşlanacak firmware,
  takılacak E-stop (`planned_*`), çıkarılacak harita/maske. **CI bunları kabul eder**
  (dev_proto_v0 donanım gelene kadar böyle kalır); **launch yine reddeder** (F-17 gevşemez).
- **DEFECT** — yanlış değer: tip, sınır, eksik anahtar, bilinmeyen anahtar (yazım hatası), kural
  ihlali, okunamayan YAML. **CI kırmızı.**

Taslak profiller (`status: draft`) yalnızca yüklenir (YAML ve `extends` zinciri), doğrulanmaz.
Hangi alanın hangi modu bloke ettiği: `validate --profile <id> --mode bench --checklist`.

### Bütçe ve sınırlar

- Repo private: GitHub Free ayda **2000 dakika** verir. Ölçülen koşu süresi: backlog T-007 notu.
- `ament_cppcheck` Ubuntu 24.04'teki cppcheck 2.13 yüzünden atlanır (T-004); statik analizi
  CI'daki `clang-tidy` adımı yapar (`.clang-tidy`, uyarılar hata sayılır).
- S4 Gazebo senaryoları CI'da yok (ağır); T-020 sonrası ayrı/elle tetiklenen iş olarak eklenecek.

### Gazebo ve DDS bağlantı kontrolü

CI içindeki `sim-clock` işi boş bir dünyada saatin ilerlediğini denetler.
Yerelde depo kökünden `bash tools/diag/check_sim_clock.sh` çalıştırılır.
Alan 87, keşif LOCALHOST, Gazebo bölümü ve ROS saat konusu sürece özeldir.
Robot veya motor başlatılmaz. T-020 araç simülasyonu ve S4 teslimat testleri ayrıca gerekir.

- SDF denetimi başarısızsa Gazebo kurulumu ve dünya dosyasını kontrol et.
- Loopback bind hatası DDS başlamadan oluşur. Çalışma ortamının yerel soket
  izinlerini kontrol et. Wi-Fi veya GitHub erişimi bu test için gerekli değildir.
- Saat ilerlemezse sunucu, köprü ve DDS keşif günlüklerini kontrol et.
  Tek bir saat mesajı geçer sonuç için yeterli değildir.
