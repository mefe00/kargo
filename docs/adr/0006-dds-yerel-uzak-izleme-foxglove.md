# 0006 · DDS araç içinde yerel, uzak izleme foxglove_bridge ile

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-002, T-052

## Bağlam
ROS 2'nin varsayılan DDS keşfi multicast kullanır; Wi-Fi'de (özellikle kampüs ağlarında) keşif
trafiği, büyük mesajların (görüntü, nokta bulutu) yayılması ve paket kaybı sorun çıkarır. Araç
izlenmeli ama otonomi ağ bağlantısına asla bağımlı olmamalı.

## Karar
- Araç içinde DDS keşfi yerel: `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, sabit `ROS_DOMAIN_ID`.
- Uzaktan izleme ve basit komutlar **foxglove_bridge** (WebSocket) ile; Foxglove uygulamasında
  hazır yerleşim (layout) dosyası repoda tutulur.
- RViz2 geliştirmede kullanılır; gerekirse geçici olarak keşif aralığı genişletilir.

## Gerekçe
- Tek bir TCP/WebSocket bağlantısı, Wi-Fi'de multicast DDS'ten çok daha öngörülebilir.
- İstemci hangi topic'lere abone olursa yalnızca o veri gider; bant genişliği kontrol edilebilir.
- Araç içi trafik ağ durumundan etkilenmez.

## Değerlendirilen alternatifler
1. **DDS'i Wi-Fi'ye açmak (SUBNET)** — kolay ama kırılgan; geliştirme dışında kullanılmaz.
2. **rmw_zenoh** — Wi-Fi ve NAT senaryolarında umut verici; RMW değişikliği tüm sistemi etkiler →
   ihtiyaç ölçülürse ayrı ADR ile.
3. **rosbridge (JSON)** — web arayüzleri için uygun ama ikili veride verimsiz.

## Sonuçlar
- Uzak teleop foxglove üzerinden yapılacaksa deadman/zaman aşımı arbiter'da zorunlu (F-04, F-14).
- İleride backend bağlantısı (`kargo_connectivity`) ayrı bir kanal olacak; Foxglove bir operatör
  aracıdır, ürün arayüzü değildir.

## Geri dönüş maliyeti
Düşük.
