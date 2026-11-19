# 0005 · Görev katmanı: açık FSM (Python) + navigasyonda Nav2 BT

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-042, T-051

## Bağlam
Teslimat süreci: yükleme → sürüş → bekleme → teslim → dönüş, zaman aşımları ve istisnalarla.
Nav2 zaten navigasyon için Behavior Tree (BehaviorTree.CPP) kullanıyor. Görev mantığı sık değişecek
ve kullanıcı tarafından okunup anlatılabilir olmalı.

## Karar
- **Navigasyon seviyesi:** Nav2 BT XML'i projeye özel (yaya ortamı: agresif spin/geri gitme yerine
  bekle → yeniden planla → bildir).
- **Görev seviyesi:** `kargo_mission` içinde, Python'da, **tablo tabanlı açık sonlu durum makinesi**
  (durumlar `Enum`, geçişler veri yapısı). Nav2 ve hazne ile aksiyon/servis üzerinden konuşur.

## Gerekçe
- ~12 durumluk sıralı bir süreç için FSM, BT'den daha okunur ve her geçiş birim testle doğrulanır.
- Görev mantığı gecikme kritik değil → Python hızlı iterasyon sağlar.
- Nav2 BT'sini değiştirmek yerine onu bir "yetenek" olarak çağırmak katmanları ayırır.

## Değerlendirilen alternatifler
1. **Görev için de BehaviorTree.CPP (C++)** — güçlü ve Nav2 ile aynı araç; ancak ilk aşamada
   öğrenme yükü ve test zahmeti daha yüksek. Görev karmaşıklığı (paralel görevler, çoklu teslimat,
   filo) artarsa yeniden değerlendirilir.
2. **SMACH / FlexBE** — ek bağımlılık; kendi küçük FSM'imiz yeterli.

## Sonuçlar
- FSM durumu yeniden başlatmaya karşı küçük bir JSON dosyasında saklanır (yarım kalan görevi
  güvenle sonlandırmak için).
- BT'ye geçiş gerekirse FSM tablosu BT'ye birebir çevrilebilir.

## Geri dönüş maliyeti
Düşük–orta.
