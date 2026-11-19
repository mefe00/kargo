# 0007 · MVP kapsamı: iç mekân / gölgeli alan, 2D SLAM haritası

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-031, T-032, T-044, T-054

## Bağlam
Nihai hedef ~600 m'lik dış mekân rotaları (kampüs). Elimizdeki donanım: RPLIDAR A1M8 (üçgenleme,
güneş görmeyen ortam için; doğrudan güneşe bakması sensöre zarar verebilir), D435i, GNSS yok,
teker odometrisi yalnızca hall sensörlü. Hedef: en hızlı şekilde çalışan bir otonom teslimat döngüsü.

## Karar
MVP, **önceden haritalanmış iç mekân veya gölgeli/kapalı dış alan** (ör. fakülte koridoru, kapalı
avlu) üzerinde yapılır. Lokalizasyon: SLAM Toolbox ile çıkarılan 2D harita + AMCL (veya SLAM
Toolbox lokalizasyon modu). Dış mekân/GNSS P8'e ertelenir; ama mimari (bölgeler, global EKF,
`site.yaml` → `zones`) şimdiden bunu taşıyacak şekilde tanımlıdır.

## Gerekçe
- Mevcut sensörlerle güvenilir şekilde yapılabilecek en büyük kapsam bu.
- Teslimat döngüsünün tüm yazılım parçaları (hazne, FSM, Nav2, güvenlik) bu kapsamda tam test edilir;
  dış mekâna geçiş yalnızca lokalizasyon ve algılama katmanını değiştirir.

## Değerlendirilen alternatifler
1. **Dış mekân MVP (yalnızca D435i + görsel odometri)** — GNSS olmadan uzun rotada sürüklenme;
  doğrulama zor; MVP'yi geciktirir.
2. **Önce donanım alımı (dış mekân lidarı + RTK)** — bütçe ve zaman; donanım kararları (Q-11) henüz açık.

## Sonuçlar
- Kampüs senaryosunun tam hâli MVP'de gösterilemez; senaryonun bina içi/gölgeli kısmı gösterilir.
- Saha dosyasında Marmara yerleşkesi taslak olarak tutulur; MVP sahası `lab`.

## Geri dönüş maliyeti
Yok — bu bir kapsam kararıdır, mimariyi kısıtlamaz.
