# Saha Test Kartı — Şablon

Dosya adı: `tests/field/YYYYMMDD_<konu>.md`

```markdown
# Saha testi: <konu>  ·  Görev: T-xxx  ·  Tarih: YYYY-MM-DD

## Amaç
Örn. "base ↔ dropoff_a arası otonom navigasyon güvenilirliği (M4)"

## Ortam
- Saha / bölge: lab / main
- Zemin, ışık, kalabalık düzeyi, hava (dış mekânsa)
- Profil / git commit: dev_proto_v0 / <hash>

## Ön koşullar
- [ ] Batarya ≥ %80
- [ ] E-stop ve uzaktan durdurma denendi
- [ ] Harita güncel, istasyonlar doğrulandı
- [ ] Kara kutu ve bag kaydı açık
- [ ] Gözlemci araçla yürüyor

## Adımlar
1. ...

## Ölçümler (deneme başına)
| # | Başarı | Süre (s) | Müdahale | En yakın engel (m) | Not | Bag |
|---|---|---|---|---|---|---|
| 1 | ✅/❌ | | 0 | | | |

## Özet
- Başarı oranı: x/10 (hedef ≥ 9/10)
- Ortalama süre, ortalama hız
- Gözlenen sorunlar (kök neden hipotezleriyle)

## Aksiyonlar
- [ ] Yeni görev: T-... — ...
```
