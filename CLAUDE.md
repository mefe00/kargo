# KARGO — Otonom Teslimat Aracı · Claude Code Çalışma Kılavuzu

> Bu dosya her oturumda otomatik yüklenir; bilerek kısa tutuldu. Ayrıntılar `docs/` altında.
> **Kullanıcıyla Türkçe konuş.** Kod, yorum, identifier, commit mesajı, log mesajı: **İngilizce**.

## 1. Proje tek paragrafta

Sınırları belli bir alanda (kampüs, site, fabrika) kuryenin kapıya bıraktığı teslimatı alıp alıcıya
götüren, iç ve dış mekânda çalışan, 4 tekerlekli (skid-steer) otonom teslimat aracı. Kurye kapıdaki
araca kimlik doğrulamasıyla (MVP: keypad PIN, ileride QR) yükü koyar → araç hedefe gider → alıcı
doğrulama yapıp alır → araç üsse döner. Yığın: **Ubuntu 24.04 + JetPack 7.2.x + ROS 2 Jazzy + Nav2 +
ros2_control**, bugün Jetson Orin Nano üzerinde; ileride Orin NX + özel ECU (STM32 MCU'lu).
Tam senaryo: `docs/00_vizyon_ve_senaryo.md`.

## 2. Kullanıcı ve çalışma biçimi

- Kullanıcı elektrik-elektronik mühendisliği öğrencisi; uzmanlığı **gömülü sistemler** (STM32, PCB,
  FOC/PID, CAN). ROS 2 / Nav2 / SLAM / AI tarafında **yeni ve öğrenmek istiyor.**
- Jargonu ilk kullanımda bir cümleyle açıkla. Gömülü benzetmeler işe yarar (node≈RTOS task,
  QoS≈buffer politikası, hardware interface≈HAL). Sözlük: `docs/learning/README.md`.
- **Donanım kullanıcıda, sende değil.** Donanım gerektiren adımda `/bench-test` ile prosedür yaz,
  kullanıcıdan çalıştırıp çıktıyı yapıştırmasını iste. Donanım çıktısı görmeden "çalışıyor" deme.
- Belirsizlikte tahmin etme: `TBD` olarak işaretle, `docs/02_donanim.md` §Açık Sorular'a ekle, sor.

## 3. Mimari değişmezler (ADR olmadan bozulmaz)

1. **Sözleşme önce gelir.** Düğümler cihazlara değil `contracts/` altındaki topic/TF/QoS
   sözleşmelerine bağlanır. Sensör değişir, sözleşme değişmez. (ADR-0002)
2. **Donanım = eklenti.** Her donanım bir arayüzün implementasyonudur (ros2_control
   `SystemInterface` veya pluginlib). Hangisinin çalışacağını **araç profili** seçer:
   `src/bringup/kargo_config/profiles/*.yaml`. **Kodda cihaz yolu, pin, baud, ölçü, limit YOK.**
3. **Tek hareket yetkisi.** `/platform/cmd_vel`'e yalnızca `kargo_safety/motion_arbiter` yayın yapar.
   Diğer tüm kaynaklar `/cmd_vel/<kaynak>` üzerinden arbiter'a gelir. (ADR-0004)
4. **Güvenlik katmanlı ve otonomiden bağımsız.** Firmware zaman aşımı → (ileride MCU) →
   `kargo_safety` → Nav2 collision monitor. Üst katman ölürse alt katman aracı durdurur.
   **AI tespiti hız düşürebilir ama tek başına durdurma kararı veremez;** durdurma geometrik sensörlerle.
5. **Ağır iş kontrol yolunu bloklamaz.** AI çıkarımı asenkron. Kontrol/arbiter yolunda bloklayan
   çağrı, `sleep`, döngü içinde dinamik bellek tahsisi yok.
6. **Doğru iş doğru donanımda.** Hangi iş CPU/GPU/VIC/DLA/MCU'da koşar: `docs/03_hesaplama_haritasi.md`.
   Görüntüyü gereksiz yere CPU belleğine kopyalama. GPU kodu derleme opsiyonudur (`KARGO_WITH_CUDA`),
   CPU/mock karşılığı her zaman vardır.
7. **Önce ölç, sonra optimize et; bütçeyi aşma.** Bütçeler: `src/bringup/kargo_config/params/budgets.yaml`.
8. **Her şey simülasyonda da koşar.** Her donanım eklentisinin `sim` veya `mock` karşılığı vardır.
   CI GPU'suz ve donanımsız koşar.

## 4. Repo haritası

| Yol | Ne var |
|---|---|
| `docs/` | Mimari, donanım, hesaplama haritası, güvenlik, test, kurallar, yol haritası, ADR'ler |
| `contracts/` | **Çekirdek sözleşmeler**: topics, TF ağacı, QoS profilleri, eklenti arayüzleri, paket haritası |
| `tasks/backlog.yaml` | Tüm görevler (id, bağımlılık, kabul kriteri, test). Tek doğru kaynak |
| `src/core/` | `kargo_interfaces` (msg/srv/action), `kargo_common` (QoS, watchdog, yardımcılar) |
| `src/platform/` | `kargo_description` (URDF), `kargo_hardware` (ros2_control eklentileri) |
| `src/drivers/` | Hareket dışı cihaz sürücüleri (keypad, kilit, kapak sensörü…) |
| `src/estimation/` | `kargo_localization` (EKF, SLAM, AMCL yapılandırması) |
| `src/perception/` | `kargo_perception` (derinlik işleme, tespit backend'leri, QR) |
| `src/navigation/` | `kargo_navigation` (Nav2 parametreleri, BT XML, istasyon servisi) |
| `src/safety/` | `kargo_safety` (motion_arbiter, health_monitor, system state) |
| `src/mission/` | `kargo_mission` (teslimat FSM), `kargo_compartment` (hazne + kimlik doğrulama) |
| `src/connectivity/` | (ileride) filo/backend bağlantısı, ekran HMI |
| `src/bringup/` | `kargo_bringup` (launch), `kargo_config` (profiller, sahalar, parametreler) |
| `src/sim/` | `kargo_sim` (Gazebo Harmonic dünyaları, sim köprüleri) |
| `firmware/` | Hoverboard kartı firmware'i (`hoverboard_foc/`, IKA Tank v7) · (ileride) STM32 ECU — colcon dışı |
| `docs/hardware/` | Donanıma özgü belgeler (ör. hoverboard protokolü + golden vector'ler) |
| `tests/` | Sistem seviyesi: tezgah (bench) ve saha (field) test prosedürleri |

Paket listesi ve sorumlulukları: `contracts/packages.yaml`.

## 5. Görev akışı (her görevde aynı)

1. Görevi `tasks/backlog.yaml`'dan oku (`/task T-xxx`). `read_first` dosyalarını oku.
2. `depends_on` içindeki görevler `done` değilse **dur** ve kullanıcıya söyle.
3. Türkçe kısa plan sun (5–10 madde, hangi dosyalar değişecek). Kullanıcı onaylayınca uygula.
4. Branch: `task/T-xxx-kisa-ad`. Küçük commit'ler, Conventional Commits (`feat(hardware): ...`).
5. Her kabul kriteri bir test **veya** yazılı bir doğrulama adımıyla kapanır.
6. `colcon build` + `colcon test` + `colcon test-result --verbose` yeşil olmadan "bitti" deme.
7. `backlog.yaml`'da `status` ve `notes` alanlarını güncelle.
8. Mimari karar verdiysen `/adr`. `contracts/` değiştiyse ADR **zorunlu**.
9. Hareket/güvenlik koduna dokunduysan commit öncesi `safety-reviewer` alt ajanını çalıştır.
10. Sonunda "Ne öğrendik?" bölümü yaz (§7).

## 6. Komutlar

```bash
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install --packages-up-to <pkg>
source install/setup.bash
colcon test --packages-select <pkg> && colcon test-result --verbose

# Hedef çalıştırma arayüzü (T-019 ile oluşturulacak):
ros2 launch kargo_bringup robot.launch.py profile:=dev_proto_v0 site:=lab mode:=navigation
ros2 launch kargo_bringup robot.launch.py profile:=sim site:=sim_campus mode:=navigation
# mode: bench | teleop | mapping | navigation | mission
```

Ortam: Jetson'da native Jazzy; laptop'ta (Ubuntu 26.04, NVIDIA GPU yok) Jazzy **devcontainer** içinde.
Ayrıntı: `docs/09_gelistirme_ortami.md`.

## 7. Öğretici mod

Her görevin sonunda kullanıcıya 5–10 satırlık **"Ne öğrendik?"** yaz:
- Bu görevde hangi kavram ortaya çıktı (ör. "QoS uyumsuzluğu", "TF zinciri", "lifecycle")?
- Neden bu yolu seçtik, alternatif neydi?
- Kullanıcının kendi başına deneyebileceği 1 küçük alıştırma (komut veya parametre değişikliği).
Aynı metni `docs/learning/gunluk.md`'ye tarihle ekle.

## 8. Yapma listesi

- `contracts/`'ı ADR'siz değiştirme. Topic adı uydurma; sözleşmede yoksa önce sözleşmeye ekle.
- Kodda sabit cihaz yolu (`/dev/ttyUSB0`), pin, baud, tekerlek ölçüsü, hız limiti yazma → profil.
- `/platform/cmd_vel`'e arbiter dışında yayın yapma; güvenlik kontrollerini "test için" kapatma.
- Callback içinde bloklama (`sleep`, senkron servis çağrısı, uzun I/O) yapma.
- Üçüncü parti paketlerin kaynağını değiştirme; gerekiyorsa wrapper/launch/param ile çöz.
- `TBD` değerleri sessizce uydurma. Varsayım yaptıysan kodda `// ASSUMPTION(T-xxx):` ile işaretle.
- Model dosyalarını (`*.onnx`, `*.engine`), bag'leri, haritaları git'e büyük dosya olarak koyma.
- Sırları (Wi-Fi şifresi, API anahtarı) commit'leme.

## 9. Doküman indeksi

- `docs/00_vizyon_ve_senaryo.md` — ürün, senaryo, kullanım vakaları, MVP kapsamı
- `docs/01_mimari.md` — **ana mimari**: katmanlar, eklenti noktaları, veri akışı, konfig modeli
- `docs/02_donanim.md` — mevcut ve gelecek donanım, kısıtlar, açık sorular
- `docs/03_hesaplama_haritasi.md` — CPU/GPU/VIC/DLA/MCU iş dağılımı, bellek kuralları
- `docs/04_arayuz_sozlesmeleri.md` — topic/TF/QoS kuralları (`contracts/` açıklaması)
- `docs/05_guvenlik.md` — failsafe mimarisi ve hata matrisi
- `docs/06_test_stratejisi.md` — test seviyeleri, Definition of Done
- `docs/07_kodlama_kurallari.md` — C++/Python/ROS 2 kodlama kuralları
- `docs/08_yol_haritasi.md` — fazlar ve kilometre taşları
- `docs/09_gelistirme_ortami.md` — Jetson ve laptop kurulumu, ağ, udev
- `docs/adr/` — mimari karar kayıtları
- Alt dizin kuralları: `src/platform/CLAUDE.md`, `src/safety/CLAUDE.md`,
  `src/perception/CLAUDE.md`, `firmware/CLAUDE.md`
