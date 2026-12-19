# KARGO — Otonom Teslimat Aracı

> **Model ve algoritma çalışmaları (T-065–T-068).** Yeni seçimlerden ve eski
> çalışmaların güncellenmesinden önce [araştırma planını ve proje sahibinin
> kontrol listesini](docs/10_model_algoritma_arastirma.md) okuyun. Kaynakları, temel yöntemle
> karşılaştırmayı ve bağımsız test sonuçlarını kaydedin. Büyük eğitimler için
> harici GPU, araç üzerinde çıkarım ve ölçüm için Jetson önceliklidir.

Sınırlı alanlarda (kampüs, site, yerleşke) kapıya bırakılan teslimatları alıcıya taşıyan, iç ve dış
mekânda çalışan otonom teslimat aracının yazılımı.

**Yığın:** Ubuntu 24.04 · JetPack 7.2.x · ROS 2 Jazzy · Nav2 · ros2_control · robot_localization ·
SLAM Toolbox · OpenCV/CUDA/TensorRT · (opsiyonel) Isaac ROS · Gazebo Harmonic · Foxglove · rosbag2/MCAP

## Mimari tek cümlede

Sabit bir **çekirdek** (sözleşmeler + ortak kütüphane + güvenlik + başlatma düzeni) ve ona takılan
**eklentiler**; hangi eklentinin çalışacağını **araç profili**, nerede çalışılacağını **saha
dosyası**, ne yapılacağını **mod** belirler. Ayrıntı: [`docs/01_mimari.md`](docs/01_mimari.md).

## Dizinler

```
kargo/
├── CLAUDE.md              Claude Code çalışma kılavuzu (her oturumda otomatik yüklenir)
├── .claude/               Claude Code ayarları, skill'ler (/task, /new-driver, ...), alt ajanlar
├── docs/                  Vizyon, mimari, donanım, hesaplama haritası, sözleşmeler, güvenlik,
│   ├── adr/               test, kodlama kuralları, yol haritası, ortam · Mimari kararlar
│   └── learning/          Öğrenme rehberi ve günlüğü
├── contracts/             Çekirdek sözleşmeler (topic, TF, QoS, eklenti arayüzleri, paketler)
├── tasks/backlog.yaml     Tüm görevler (P0–P8), kabul kriterleri, testler
├── tests/                 Tezgah (bench) ve saha (field) test prosedürleri
├── src/                   ROS 2 paketleri (katman = dizin)
│   ├── core/ platform/ drivers/ estimation/ perception/
│   ├── navigation/ safety/ mission/ connectivity/
│   ├── bringup/kargo_config/   profiller · sahalar · parametreler
│   └── sim/
└── firmware/              (ileride) STM32 ECU firmware'i
```

## Başlarken

1. `docs/00_vizyon_ve_senaryo.md` ve `docs/01_mimari.md`'yi oku.
2. Ortam: `docs/09_gelistirme_ortami.md`.
3. Görev seçimi ve doğrulama için [çalışma kılavuzunu](AGENTS.md) takip et.

## Durum

P0 tamamlandı. P1 sürüyor. Güncel görevler ve doğrulama kayıtları [backlog](tasks/backlog.yaml) içinde.
