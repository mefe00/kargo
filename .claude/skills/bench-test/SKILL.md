---
name: bench-test
description: Gerçek donanımla yapılacak bir tezgah (bench) testi için güvenli, adım adım prosedür üretir ve sonuçları kaydeder. Bir görev donanım gerektirdiğinde (motor, sensör, kilit, keypad) veya kullanıcı "tezgahta deneyelim" dediğinde kullan.
argument-hint: "<görev-id veya cihaz> (ör. T-011, lidar)"
---

# Tezgah testi prosedürü: $ARGUMENTS

Sen donanıma dokunamazsın; kullanıcı uygular, sen hazırlar ve yorumlarsın.

## Prosedür dosyası
`tests/bench/<YYYYMMDD>_$ARGUMENTS.md` dosyasını `tests/bench/README.md`'deki şablonla oluştur:

1. **Amaç** — hangi kabul kriterini doğruluyor (görev id + madde).
2. **Güvenlik ön koşulları** (motor içeren her testte zorunlu):
   - Tekerlekler yerden kesik (araç takozda) veya motorlar mekanik olarak serbest.
   - Fiziksel E-stop elinin altında ve test edilmiş.
   - İlk çalıştırmada hız limiti profilde düşük (ör. `max_linear_mps: 0.2`).
   - Kilit/solenoid testlerinde maksimum açık kalma süresi koruması aktif.
3. **Donanım kurulumu** — bağlantılar, hangi port (`/dev/kargo/...`), güç.
4. **Adımlar** — her adım: çalıştırılacak komut (kopyala-yapıştır), beklenen çıktı, gözlenecek şey.
5. **Ölçümler** — doldurulacak tablo (ör. ölçülen rpm, mesafe, gecikme, topic hz).
6. **Geçti/Kaldı kriteri** — sayısal.
7. **Geri alma** — testi güvenle bitirme adımları.

## Akış
- Prosedürü kullanıcıya göster, eksik bilgi varsa sor.
- Kullanıcı çıktıları yapıştırınca yorumla, tabloyu doldur, sonucu dosyaya yaz.
- Kaldıysa: olası nedenleri olasılık sırasıyla listele, bir sonraki teşhis adımını öner.
- Sonuç görevin `notes` alanına ve ilgili kabul kriterine işlenir.
