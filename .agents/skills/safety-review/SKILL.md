---
name: safety-review
description: >-
  Hareket, motor sürücü, güvenlik katmanı, hazne kilidi veya failsafe ile ilgili
  değişiklikleri commit öncesi inceler. src/safety, src/platform, kargo_compartment,
  hareket komut zinciri, hız/ivme limitleri veya timeout parametreleri değiştiğinde kullan.
---

# Güvenlik Gözden Geçirmesi (Safety Review)

Bu incelemeyi mümkünse bağımsız gözle bakması için `invoke_subagent` (`TypeName: "research"`, `Role: "Safety Reviewer"`) ile başlat veya aşağıdaki kontrol listesini eksiksiz uygula. Amaç değişikliklerin 10 kg yüklü otonom teslimat aracını **daha az güvenli** yapıp yapmadığını bulmaktır.

## Bağlam
Önce oku: `docs/05_guvenlik.md`, `src/safety/AGENTS.md`, `src/platform/AGENTS.md`, `contracts/topics.yaml` (komut topic'leri) ve değişen dosyaların diff'i (`ssh jetson "cd /home/mefe/kargo && git diff"`).

## Kontrol listesi
1. **Tek hareket yetkisi**: `/platform/cmd_vel`'e arbiter dışında yayıncı eklenmiş mi?
2. **Default-deny**: Girdi yok/bayat/geçersizse çıkış sıfır mı? Timeout'lar kısaltıldı mı, uzatıldı mı?
3. **Limitler**: Hız/ivme limitleri profil/saha dışından (kod içi sabit) mı geliyor? Gevşetildiyse gerekçe var mı?
4. **Hata yolları**: `on_deactivate`/`on_error`/bağlantı kopması/istisna yolunda motorlara sıfır gidiyor mu?
5. **Bloklama**: Kontrol veya arbiter yolunda `sleep`, senkron servis çağrısı, uzun I/O, döngü içi bellek tahsisi var mı?
6. **ML bağımlılığı**: Bir durdurma kararı yalnızca tespit modeline mi bağlanmış?
7. **ESTOP**: Mandallı mı, otomatik reset eklenmiş mi?
8. **Hazne**: Kilit araç hareket hâlindeyken açılabiliyor mu? Kapak açıkken hareket engelleniyor mu? Solenoid için maksimum açık kalma süresi korunuyor mu?
9. **Testler**: Hata matrisindeki ilgili satırların testi var mı, değişiklik testleri kırdı mı/atladı mı?
10. **Varsayılanlar**: Yeni parametrelerin varsayılan değeri güvenli tarafta mı?

## Çıktı formatı
- **Karar**: ONAY / KOŞULLU ONAY / RET
- **Bulgular**: önem sırasıyla (KRİTİK / ÖNEMLİ / KÜÇÜK), `dosya:satır`, somut hata senaryosu ("X olursa araç Y yapar"), önerilen düzeltme.
- **Eksik testler listesi**.
Bulgu yoksa kısa ve net söyle; olmayan sorun uydurma.
