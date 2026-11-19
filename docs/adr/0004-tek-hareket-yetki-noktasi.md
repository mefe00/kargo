# 0004 · Tek hareket yetki noktası: motion_arbiter

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-014

## Bağlam
Hız komutu birden fazla kaynaktan gelebilir: Nav2, teleop, görev katmanı (hassas yanaşma), ileride
uzaktan operatör. Her kaynağın kendi hatası olabilir. "Şu an motoru kim sürüyor ve neden?"
sorusunun her an tek ve doğrulanabilir bir cevabı olmalı.

## Karar
`/platform/cmd_vel`'e (diff_drive_controller girdisi) **yalnızca** `kargo_safety/motion_arbiter`
yayın yapar. Arbiter: öncelikli seçim + tazelik kontrolü + sistem/güvenlik durumu kapısı + hız/ivme
sınırı + heartbeat. Varsayılan çıkış sıfırdır (default-deny).

## Gerekçe
- Güvenlik mantığı tek, küçük, tamamen birim testli bir yerde toplanır.
- Yeni bir komut kaynağı eklemek güvenlik kodunu değiştirmez; sadece arbiter'a yeni girdi olarak eklenir.
- İleride MCU heartbeat'i bu düğümün sağlığını doğrudan izler.

## Değerlendirilen alternatifler
1. **twist_mux** — öncelikli çoklayıcı olarak iyi; ancak durum makinesi kapısı, hız sınırı
   birleştirme, rampa ve heartbeat için yine ek düğüm gerekir; iki düğümlü zincir yerine tek düğüm.
2. **Her kaynağın kendi sınırını uygulaması** — dağınık, test edilemez, kaynaklardan biri unutursa açık kalır.

## Sonuçlar
- Arbiter tek hata noktası olur → bu yüzden ayrı süreçte, minimal ve testli; çökerse diff_drive_controller
  `cmd_vel_timeout` ile ve firmware zaman aşımıyla durur (alt katmanlar).
- Nav2 collision monitor yine kullanılır (engel bazlı yavaşlama/durma), arbiter onun **arkasında** son kapıdır.

## Geri dönüş maliyeti
Düşük.
