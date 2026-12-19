# KARGO — Otonom Teslimat Aracı · Antigravity Çalışma Kılavuzu

> **Model ve algoritma çalışmaları (T-065–T-068).** Yeni seçimlerden ve eski
> çalışmaların güncellenmesinden önce [araştırma planını ve proje sahibinin
> kontrol listesini](docs/10_model_algoritma_arastirma.md) okuyun. Kaynakları, temel yöntemle
> karşılaştırmayı ve bağımsız test sonuçlarını kaydedin. Büyük eğitimler için
> harici GPU, araç üzerinde çıkarım ve ölçüm için Jetson önceliklidir.

> Bu kural dosyası Antigravity oturumlarında otomatik yüklenir. Ayrıntılar `docs/` altındadır.
> **Kullanıcıyla Türkçe konuş.** Kod, yorum, identifier, commit mesajı, log mesajı: **İngilizce**.

## 0. Hibrit Çalışma Ortamı (Laptop SSHFS + Jetson SSH — ADR-0009)

- **Dosya sistemi (`/home/mefe/kargo`):** Laptopta bu dizin `jetson:/home/mefe/kargo` üzerine **SSHFS** ile bağlıdır (`kargo-mount`). Dosya okuma, arama ve düzenleme araçlarını (`read_file`, `edit_file`, `write_file`) doğrudan `/home/mefe/kargo/...` üzerinde kullan; yaptığın her değişiklik anında Jetson üzerindedir. Dizin boş görünüyorsa önce `kargo-mount` çalıştır.
- **Derleme, test, ROS 2 ve Git komutları:** Laptopta ROS 2 kurulu değildir. Tüm `colcon`, `ros2`, `pytest`, `ruff`, `clang-tidy`, `yamllint`, `pre-commit` ve `git` komutlarını **Jetson üzerinde SSH ile** çalıştır:
  ```bash
  ssh jetson "cd /home/mefe/kargo && source tools/env.sh && <komut>"
  ```
- **Ortam değişkenleri:** Asla `/opt/ros/jazzy/setup.bash` dosyasını tek başına source etme (DDS keşfini alt ağa açar). Her zaman `source tools/env.sh` kullan (`ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` + workspace overlay).
- **Foxglove izleme:** Jetson'da `foxglove_bridge` `127.0.0.1:8766` üzerinde salt-izleme (`capabilities:=[connectionGraph,assets]`) modunda çalışır; laptopta `kargo-mount foxglove` (`ws://localhost:8766`) tüneli kullanılır.
- **Güvenlik sınırları:** `.env`, `.env.*` ve `secrets/**` dosyalarını asla okuma. Kullanıcıdan açık onay almadan `sudo`, `git push`, `rm -rf`, `ros2 launch`/`ros2 run` (donanım sürüşü), `nvpmodel`, `jetson_clocks`, `STM32_Programmer_CLI`, `st-flash`, `apt`/`pip install` çalıştırma; `dd`/`mkfs` asla çalıştırma.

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
- **Donanım kullanıcıda, sende değil.** Donanım gerektiren adımda `bench-test` becerisiyle prosedür yaz,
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

## 4. Repo haritası ve Beceriler (Skills)

- Paketler ve sorumlulukları: `contracts/packages.yaml`.
- Görevlerin tek doğru kaynağı: `tasks/backlog.yaml`.
- `firmware/` colcon dışıdır (`COLCON_IGNORE`); donanıma özgü belgeler `docs/hardware/` altında.
- Proje becerileri (`.agents/skills/`): `task`, `new-driver`, `bench-test`, `adr`, `explain`, `perf-check`, `safety-review`, `contract-check`.

## 5. Görev akışı (her görevde aynı)

1. Görevi `tasks/backlog.yaml`'dan oku (`task` becerisi). `read_first` dosyalarını oku.
2. `depends_on` içindeki görevler `done` değilse **dur** ve kullanıcıya söyle.
3. Türkçe kısa plan sun (5–10 madde, hangi dosyalar değişecek). Kullanıcı onaylayınca uygula.
4. Branch: `task/T-xxx-kisa-ad`. Küçük commit'ler, Conventional Commits (`feat(hardware): ...`).
   Görev bitince branch'i `main`'e birleştir ve kullanıcı onayıyla `main`'i push et.
5. Her kabul kriteri bir test **veya** yazılı bir doğrulama adımıyla kapanır.
6. Jetson üzerinde `colcon build` + `colcon test` + `colcon test-result --verbose` yeşil olmadan "bitti" deme.
7. `backlog.yaml`'da `status` ve `notes` alanlarını güncelle.
8. Mimari karar verdiysen `adr` becerisini uygula. `contracts/` değiştiyse ADR **zorunlu**.
9. Hareket/güvenlik koduna dokunduysan commit öncesi `safety-review` becerisiyle alt ajan incelemesi yap; sözleşme/topic/profil eklediysen `contract-check` becerisini çalıştır.
10. Sonunda "Ne öğrendik?" bölümü yaz (§7).

## 6. Komutlar (Jetson üzerinde SSH ile)

```bash
ssh jetson "cd /home/mefe/kargo && source tools/env.sh && colcon build --symlink-install"
ssh jetson "cd /home/mefe/kargo && source tools/env.sh && colcon test && colcon test-result --verbose"
```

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
- Alt dizin kuralları: `src/platform/AGENTS.md`, `src/safety/AGENTS.md`,
  `src/perception/AGENTS.md`, `firmware/AGENTS.md`
