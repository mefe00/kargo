# src/safety — Güvenlik katmanı kuralları

Bu dizin aracın "refleks sistemi"dir. Buradaki her satır şu soruyla yazılır:
**"Bu kod çökerse, yavaşlarsa veya yanlış veri alırsa araç ne yapar?"** Cevap her zaman "durur" olmalı.

## Değişmezler
1. **Varsayılan = dur (default-deny).** Geçerli, taze, izinli bir komut yoksa çıkış sıfır hızdır.
2. **Taze veri.** Her girdi zaman damgasıyla değerlendirilir; `timeout` aşılırsa yok sayılır.
3. **Tek çıkış.** `motion_arbiter` dışında hiçbir düğüm `/platform/cmd_vel` yayınlamaz.
4. **ML'e bağımlılık yok.** Güvenlik kararları geometrik sensörlere (lidar, derinlik, ileride ToF/
   bumper) ve sistem sağlığına dayanır. Tespit modelinin çıktısı yalnızca hız sınırı önerebilir.
5. **Basit kal.** Arbiter mantığı küçük, deterministik, tamamen birim testli. Döngü içinde dinamik
   bellek, istisna (exception) fırlatma, log spam yok (`*_THROTTLE` kullan).
6. **Durum makinesi açık.** `SystemState` / `SafetyState` geçişleri tabloyla tanımlı
   (`docs/05_guvenlik.md`); tabloda olmayan geçiş = hata.
7. **ESTOP mandallıdır.** ESTOP'tan çıkış yalnızca açık bir operatör `reset` komutuyla olur.

## Test zorunluluğu
- `docs/05_guvenlik.md` §Hata Matrisi'ndeki **her satır** için en az bir otomatik test (unit veya
  launch_testing) ya da `tests/bench/` altında bir tezgah prosedürü bulunur.
- Yeni bir güvenlik davranışı = önce matrise satır, sonra test, sonra kod.

## İnceleme
- Bu dizindeki her değişiklik commit öncesi `safety-review` becerisinden (`research` alt ajanıyla) geçer.
- Parametre varsayılanları güvenli tarafta seçilir (kısa timeout, düşük hız). Gevşetmek için
  profil/saha dosyasında açık değer ve gerekçe gerekir.
