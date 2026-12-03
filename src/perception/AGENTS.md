# src/perception — Algılama ve GPU kuralları

Önce `docs/03_hesaplama_haritasi.md`'yi oku. Bu dizinde işin "nerede" koştuğu, "ne" yaptığı kadar önemli.

## Donanım gerçekleri (Orin Nano, bugünkü platform)
- GPU: Ampere (8GB modülde 1024 CUDA çekirdeği). **DLA yok, PVA yok, donanım video encoder (NVENC) yok.**
- VIC var (ölçekleme, renk dönüşümü) → VPI'nin VIC backend'i veya NITROS ile kullan.
- CPU ve GPU **aynı DRAM'i paylaşır** (unified memory). Yine de gereksiz memcpy maliyetlidir;
  "kopyalamamak" hâlâ kazançtır.
- RealSense D435i derinliği **kamera içindeki ASIC'te** hesaplar → stereo eşleştirme için GPU harcama.
- Orin NX'e geçince: DLA (8GB'da 1, 16GB'da 2), PVA ve NVENC gelir. Kod backend seçimini profilden yapar.

## Kurallar
1. Her ağır işlem bir **backend arayüzü** arkasında: `tensorrt_gpu` | `tensorrt_dla` | `cpu` | `mock`.
   CI ve laptop `mock`/`cpu` ile koşar. `KARGO_WITH_CUDA=OFF` iken paket yine derlenir.
2. Kamera zinciri **composable node** + intra-process ile tek container'da. Mümkünse NITROS/type
   adaptation ile GPU'da kal; host'a ancak gerçekten CPU işi varsa in.
3. Sensör QoS: `kargo_common::qos::sensor_image()` (KEEP_LAST 1, BEST_EFFORT). Eski kareyi işleme, yeniyi al.
4. Çıkarım **asenkron**: navigasyon kontrol döngüsü tespit sonucunu beklemez. Sonuç geç kalırsa
   tüketici onu bayat kabul eder (timestamp kontrolü).
5. **Mod bazlı iş yükü**: QR okuma yalnızca araç duruyorken (LOADING/UNLOADING) çalışır; sürüşte kapalı.
6. TensorRT engine'leri **hedef cihazda** ve hedef TensorRT sürümüyle üretilir; engine dosyası git'e girmez.
   ONNX → engine dönüşümü bir script ile tekrarlanabilir olmalı.
7. **Model lisansını kontrol et.** Ultralytics YOLO modelleri AGPL-3.0'dır; ticari ürün için uygun
   olmayabilir. Alternatif/lisans kararı ADR ile kaydedilir.
8. Her pipeline için gecikme ve GPU kullanımı ölçülür, `budgets.yaml` ile karşılaştırılır (`perf-check` becerisi).
