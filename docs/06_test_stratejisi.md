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
