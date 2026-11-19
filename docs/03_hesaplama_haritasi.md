# 03 · Hesaplama Haritası — Hangi İş Hangi Donanımda?

> İlke: Her iş, onu **en verimli** yapan ve **başka kritik bir işe engel olmayan** donanımda koşar.
> "Her şeyi CPU'ya yığmak" da "her şeyi GPU'ya taşımak" da yanlıştır. Makinece okunur sürüm:
> `src/bringup/kargo_config/params/compute_map.yaml`.

## 1. Elimizdeki hesaplama birimleri

| Birim | Orin Nano (bugün) | Orin NX (ileride) | Ne için iyi |
|---|---|---|---|
| CPU (Cortex-A78AE) | 6 çekirdek | 6 (8GB) / 8 (16GB) çekirdek | Kontrol mantığı, planlama, ROS 2 iletişimi, dallanmalı kod |
| GPU (Ampere) | 8GB modülde 1024 CUDA + 32 Tensor çekirdeği | Aynı mimari | Paralel piksel/nokta işleme, sinir ağı çıkarımı |
| DLA (derin öğrenme hızlandırıcı) | **Yok** | 8GB: 1×, 16GB: 2× | Sabit fonksiyonlu INT8 çıkarım; GPU'yu boşaltır |
| PVA (görü hızlandırıcı) | **Yok** | 1× | Bazı VPI algoritmaları (ör. öznitelik takibi) |
| VIC (video görüntü birleştirici) | Var | Var | Ölçekleme, renk uzayı dönüşümü, (bazı) geometrik dönüşümler — GPU'yu meşgul etmeden |
| NVENC (video encoder) | **Yok** → video kodlama CPU'ya biner | Var | Uzak video akışı/kayıt |
| NVDEC (video decoder) | Var | Var | Video çözme (bizde nadiren) |
| RealSense D4 ASIC | Var (kamerada) | Var | Stereo derinlik hesabı — Jetson'a sıfır maliyet |
| MCU'lar | Hoverboard firmware'i (motor FOC) | ECU STM32 + BLDC sürücülerdeki G431'ler | Sert gerçek zamanlı döngüler, watchdog, refleks durdurma |

## 2. İş yükü ataması

| İş yükü | Orin Nano | Orin NX | Neden / Nasıl |
|---|---|---|---|
| Motor akım/hız döngüsü (FOC) | Hoverboard firmware | BLDC sürücü (G431) | Mikrosaniye seviyesinde; Linux'ta asla |
| Heartbeat watchdog, refleks durdurma | Firmware seri timeout | ECU MCU | Jetson çökse bile çalışmalı |
| ros2_control döngüsü (50 Hz) | CPU (ayrılmış çekirdek) | CPU | Hız setpoint'i + odometri; yumuşak gerçek zamanlı yeterli |
| ROS 2 iletişimi / executor | CPU | CPU | — |
| Stereo derinlik | D435i ASIC | D435i ASIC | Kamerada hesaplanıyor |
| Derinlik post-filtreleri (decimation vb.) | CPU (hafif, decimation öncelikli) | CPU | Çözünürlüğü kaynağında düşürmek en ucuz optimizasyon |
| Derinlik hizalama / nokta bulutu | GPU (librealsense CUDA derlemesi) | GPU | Piksel başına bağımsız iş = GPU |
| Görüntü ölçekleme / renk dönüşümü / rektifikasyon | VIC (VPI veya NITROS) | VIC | GPU'yu tespit için boş tut |
| Nesne tespiti (kişi, bisiklet, araç…) | GPU + TensorRT (FP16 → INT8) | **DLA** + TensorRT (INT8), GPU yedek | NX'te GPU'yu boşaltmak için |
| Segmentasyon | Yalnızca gerekirse, GPU | DLA/GPU | Bugün ihtiyaç yok |
| Görsel odometri (opsiyonel, Isaac ROS cuVSLAM) | GPU | GPU | Dış mekânda tekerlek kaymasını telafi |
| 3D engel haritası (opsiyonel, nvblox) | GPU | GPU | Costmap'e alternatif kaynak; ölçümle karar |
| SLAM Toolbox (haritalama) | CPU | CPU | Graf optimizasyonu, dallanmalı |
| AMCL | CPU | CPU | Parçacık filtresi; 2D'de hafif |
| EKF (robot_localization) | CPU | CPU | Küçük matrisler |
| Nav2 planlayıcı / kontrolcü (MPPI) | CPU | CPU | MPPI vektörize CPU kodu; örnek sayısı Nano'ya göre ayarlanır |
| Costmap güncellemeleri | CPU | CPU | — |
| Görev FSM, hazne yönetimi | CPU | CPU | — |
| QR çözme | CPU, **yalnızca araç dururken** | CPU | Mod bazlı iş yükü |
| Uzak video akışı | CPU yazılım kodlama: düşük çözünürlük/FPS veya hiç | NVENC (H.264/H.265) | Nano'da video yerine meta veri/küçük JPEG tercih |
| rosbag2 kaydı | CPU + NVMe | CPU + NVMe | Araç üstünde ağır sıkıştırma yok (CPU yer) |

## 3. Bellek kuralları (unified memory)

Jetson'da CPU ve GPU **aynı fiziksel DRAM'i** paylaşır. PCIe kopyası yok ama:
- Host tamponu ↔ device tamponu arasındaki `memcpy` yine bellek bant genişliği ve zaman harcar.
- Bu yüzden: aynı süreçteki düğümler arasında **intra-process** (`std::unique_ptr` ile yayın →
  sıfır kopya), GPU düğümleri arasında **NITROS / type adaptation** (veri GPU tamponunda kalır),
  CPU–GPU paylaşımında pinned/mapped bellek.
- 8 GB toplam bellek tüm sistemle paylaşılır. Jetson'ı **headless** çalıştırmak (masaüstü kapalı)
  yüzlerce MB kazandırır.

İlk bellek bütçesi (8GB, ölçümle revize): OS+servisler ~1 GB · ROS 2 + sürücüler ~0.8 GB ·
Nav2 + lokalizasyon ~0.8 GB · algılama (TensorRT + tamponlar) ~1.5 GB · rezerv ≥ 2 GB.

## 4. CPU çekirdek planı (hipotez — ölçmeden uygulama)

| Çekirdek | İş | Not |
|---|---|---|
| 0 | OS, kesmeler, SSH, kayıt | Varsayılan |
| 1 | controller_manager + safety süreci | Yüksek öncelik (`chrt`), ileride izole çekirdek |
| 2 | Sensör container'ı (RealSense host tarafı, lidar) | |
| 3 | Lokalizasyon (EKF, AMCL/SLAM) | |
| 4–5 | Nav2 + algılama host tarafı + görev | MPPI çok iş parçacıklı olabilir |

Uygulama yöntemi (T-060 sonrası): launch `prefix` ile `taskset`/`chrt` veya systemd `CPUAffinity`.

## 5. Mod bazlı iş yükü

Her şeyin her an çalışması gerekmez. `kargo_bringup` mod/durum değişiminde lifecycle ile düğümleri
aktive/deaktive eder:

| Durum/Mod | Tespit | QR | Derinlik FPS | Not |
|---|---|---|---|---|
| IDLE (istasyonda) | Kapalı veya 2 Hz | Açık | Düşük | Güç ve ısı tasarrufu |
| LOADING / UNLOADING | Kapalı | Açık | Düşük | Araç duruyor |
| EN_ROUTE / RETURNING | Açık (10–15 Hz) | Kapalı | Normal | Tam algılama |
| mapping | Kapalı | Kapalı | Normal | CPU SLAM'e kalsın |

## 6. Güç modları

- Bizim kart: **Orin Nano 8GB Super devkit** → güç modları 15W, 25W ve sınırsız MAXN SUPER.
  Operasyon hedefi MAXN SUPER (termal izlemeyle); pil ömrü kritikleşirse 25W ile karşılaştırılır.
- Mod `nvpmodel` ile seçilir; mevcut modu `nvpmodel -q` ile kaydet. Mod numaraları cihaza göre
  değişir — numara değil mod adı kullan. JetPack 7.2'de bazı Super devkitlerde 25W/MAXN SUPER'in
  listede görünmediği ve bazı mod değişimlerinin yeniden başlatma gerektirdiği bildirildi (T-002'de kontrol).
- `jetson_clocks` yalnızca **karşılaştırmalı ölçüm** yaparken (tekrarlanabilirlik için).
- Saha operasyonu: termal kısma (throttling) izlenir; tegrastats sıcaklıkları health_monitor'a girer.

## 7. Ölçüm araçları

| Araç | Ne ölçer |
|---|---|
| `tegrastats` | CPU/GPU kullanımı, frekanslar, bellek, sıcaklık, güç |
| `ros2 topic hz/bw/delay` | Topic frekansı, bant genişliği, header'a göre gecikme |
| `ros2_tracing` (LTTng) | Callback süreleri, uçtan uca gecikme zinciri |
| Nsight Systems | CPU–GPU zaman çizelgesi, kernel süreleri, kopyalar |
| `perf`, `htop` | Çekirdek başına yük, sıcak fonksiyonlar |

Bütçeler: `src/bringup/kargo_config/params/budgets.yaml`. Skill: `/perf-check`.

## 8. Orin NX'e geçişte değişecekler

1. `compute.module` → `jetson_orin_nx_16gb`; `accelerators` listesine `dla0, dla1, pva, nvenc`.
2. Tespit backend'i `tensorrt_dla` (INT8, DLA'nın desteklemediği katmanlar GPU'ya düşer —
   TensorRT "GPU fallback" ayarı); engine yeniden üretilir.
3. Uzak video için NVENC'li GStreamer hattı açılır.
4. Bütçeler yeniden ölçülür. Kod değişikliği beklenmez — değişirse mimari bir eksik bulduk demektir.
