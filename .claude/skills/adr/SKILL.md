---
name: adr
description: Mimari Karar Kaydı (ADR) oluşturur veya mevcut bir ADR'nin durumunu günceller. Bir teknoloji/yaklaşım seçildiğinde, contracts/ değiştiğinde, yeni eklenti noktası açıldığında veya bir önceki karar geri alındığında kullan.
argument-hint: "<kısa başlık>"
---

# ADR: $ARGUMENTS

1. `docs/adr/` altındaki en büyük numarayı bul, bir artır (4 haneli: `0009-...`).
2. `docs/adr/TEMPLATE.md` şablonunu kullanarak `docs/adr/NNNN-<kebab-baslik>.md` oluştur.
3. Doldur (Türkçe):
   - **Bağlam**: hangi problem, hangi kısıtlar (donanım, zaman, ekip bilgisi).
   - **Karar**: tek cümle + ayrıntı.
   - **Gerekçe**: neden; ölçüm/kaynak varsa bağlantı.
   - **Değerlendirilen alternatifler**: en az 2, her biri neden seçilmedi.
   - **Sonuçlar**: kazanılan, kaybedilen, yeni riskler.
   - **Geri dönüş maliyeti**: düşük/orta/yüksek + neyi değiştirmek gerekir.
4. Önceki bir ADR'yi geçersiz kılıyorsa: eski ADR'nin durumunu `Yerini aldı: NNNN` yap.
5. `docs/adr/README.md` indeks tablosuna satır ekle.
6. Karar `contracts/` değişikliği içeriyorsa aynı commit'te sözleşmeyi güncelle.
