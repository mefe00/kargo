# 0008 · Jetson ↔ MCU: taşıyıcıdan bağımsız `kargo_link`, MCU'da ROS yok

- **Durum:** Önerildi (P8'de kesinleşecek)
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-080, T-081, T-082

## Bağlam
Nihai ECU'da STM32 MCU(lar) deterministik görevleri üstlenecek: heartbeat watchdog, E-stop algılama,
ToF sensörleri, kapak/kilit, IMU'lar. Jetson ile bağlantı taşıyıcısı henüz belli değil (USB-CDC,
UART, SPI, Ethernet, CAN-FD). Kullanıcı STM32 tarafında deneyimli (CubeMX + CMake akışı).

## Karar (öneri)
- Jetson ↔ MCU haberleşmesi, tek bir **şema dosyasından** (YAML) üretilen C (MCU) ve C++ (Jetson)
  kodlarıyla tanımlanan küçük bir ikili protokoldür: `kargo_link`.
- Çerçeveleme taşıyıcıdan bağımsızdır (ör. COBS + CRC16 + sıra no + sürüm alanı); Jetson tarafında
  `ITransport` implementasyonları (USB-CDC, UART, UDP, SPI, CAN-FD) değişir, mesajlar değişmez.
- MCU üzerinde ROS/micro-ROS çalışmaz. ROS tarafında `kargo_link_bridge` düğümü mesajları sözleşme
  topic'lerine çevirir.

## Gerekçe
- MCU'nun deterministikliği ve bellek bütçesi korunur; ROS/DDS yığını MCU'ya girmez.
- Aynı şemadan iki tarafın üretilmesi uyumsuzluk hatalarını ortadan kaldırır; golden vector
  testleri iki tarafta da koşar.
- Geçiş aşamasında hazır bir Nucleo kartı ("ECU-lite") aynı protokolle USB-CDC üzerinden çalışır →
  özel ECU geldiğinde ROS tarafında yalnızca taşıyıcı değişir.

## Değerlendirilen alternatifler
1. **micro-ROS** — ROS ekosistemiyle doğrudan entegrasyon; ancak MCU'da ciddi RAM/flash ve agent
   bağımlılığı, zamanlama belirsizliği. Güvenlik MCU'su için tercih edilmez.
2. **Hazır serileştirme (nanopb/Protobuf)** — olgun; mesaj boyutu ve deterministik kodlama açısından
   değerlendirilecek. Şema-üretici yaklaşımın bir implementasyon seçeneği olarak kalabilir.

## Sonuçlar
- Protokol tasarımı ve üretici script'i ek iş (T-080).
- Zaman senkronu (MCU zaman damgası ↔ Jetson saati) protokolde ele alınmalı (PPS veya ofset kestirimi).

## Geri dönüş maliyeti
Orta — MCU firmware'ine dokunur.
