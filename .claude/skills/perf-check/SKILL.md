---
name: perf-check
description: Jetson üzerinde çalışan sistemin CPU/GPU/bellek/sıcaklık ve gecikme ölçümlerini toplatır, budgets.yaml ile karşılaştırır ve darboğaz analizi yapar. Performans optimizasyonu, yeni bir algılama pipeline'ı eklendikten sonra veya "sistem yavaş" denildiğinde kullan.
argument-hint: "<senaryo> (ör. navigation_idle, navigation_moving, perception_full)"
---

# Performans kontrolü: $ARGUMENTS

Ölçümleri kullanıcı Jetson'da çalıştırır; sen komutları hazırlar ve sonuçları yorumlarsın.

## 1. Hazırlık
- Güç modu ve saatler kaydedilir: `nvpmodel -q`, `jetson_clocks --show` (değiştirmeden önce sor).
- Senaryo tanımı: hangi launch, hangi mod, araç duruyor mu hareket mi, kaç dakika.

## 2. Toplanacak veriler (kullanıcıya komut listesi ver)
- Kaynak: `tegrastats --interval 500 --logfile /tmp/tegra_$ARGUMENTS.log` (senaryo süresince).
- Topic sağlığı: sözleşmedeki kritik topic'ler için `ros2 topic hz`, `ros2 topic delay` (header
  zaman damgası olanlar için).
- Uçtan uca gecikme: `ros2_tracing` oturumu (`ros2 trace`), ardından analiz scripti.
- Gerekirse GPU zaman çizelgesi: Nsight Systems (`nsys profile`) — yalnızca algılama süreci için.

## 3. Analiz
- `src/bringup/kargo_config/params/budgets.yaml` ile tablo: metrik | bütçe | ölçülen | durum.
- Aşan metrik için kök neden hipotezleri (CPU çekirdeği doygunluğu, kopya, QoS kuyruğu, termal
  kısma, yanlış backend) ve doğrulama adımı.
- `docs/03_hesaplama_haritasi.md`'deki atamaya aykırı bir iş (ör. GPU'da olması gereken iş CPU'da)
  varsa açıkça belirt.

## 4. Kayıt
- Sonuçları `tests/perf/<YYYYMMDD>_$ARGUMENTS.md` dosyasına yaz (komutlar, ortam, tablo, yorum).
- Bütçe aşımı varsa backlog'a görev öner (yeni id, kabul kriteri ölçülebilir).
