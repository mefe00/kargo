# Tezgah (Bench) Testleri

Gerçek donanımla, **araç takozdayken / tekerlekler havadayken** yapılan testler.
Prosedürler `/bench-test <görev|cihaz>` ile üretilir; dosya adı: `YYYYMMDD_<konu>.md`.

## Prosedür şablonu

```markdown
# Tezgah testi: <konu>  ·  Görev: T-xxx  ·  Tarih: YYYY-MM-DD

## 1. Amaç
Hangi kabul kriterini doğruluyor?

## 2. Güvenlik ön koşulları
- [ ] Tekerlekler yerden kesik / motorlar serbest
- [ ] Fiziksel E-stop erişilebilir ve denendi
- [ ] Profil hız limiti düşük (ör. 0.2 m/s)
- [ ] (Kilit testi) max_on koruması aktif

## 3. Kurulum
Bağlantılar, portlar (/dev/kargo/...), güç, profil/mod.

## 4. Adımlar
| # | Komut | Beklenen | Gözlenen |
|---|---|---|---|
| 1 | `...` | ... | |

## 5. Ölçümler
| Metrik | Hedef | Ölçülen |
|---|---|---|

## 6. Sonuç
GEÇTİ / KALDI — gerekçe. Kaldıysa olası nedenler ve sonraki teşhis adımı.

## 7. Geri alma
Testi güvenle bitirme adımları.
```

## Kurallar
- Motor içeren hiçbir test E-stop olmadan yapılmaz.
- İlk çalıştırma her zaman tekerlekler havadayken ve düşük hız limitiyle.
- Sonuçlar ilgili görevin `notes` alanına özetlenir.
