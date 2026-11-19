# 0003 · Hareket donanımı soyutlaması için ros2_control

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-011, T-012, T-020, T-082

## Bağlam
Bugün 4 teker, 2 hoverboard kartı (UART). İleride 4 adet kendi BLDC sürücüsü (STM32G431, CAN-FD).
Simülasyonda Gazebo. Testte sahte donanım. Kinematik (skid-steer) ve odometri her durumda aynı.

## Karar
Motor tarafı `ros2_control` ile soyutlanır: her motor arka ucu bir
`hardware_interface::SystemInterface` eklentisidir (`HoverboardUartSystem`, ileride
`CanFdMotorSystem`; simde `gz_ros2_control/GazeboSimSystem`; testte `mock_components/GenericSystem`).
Kinematik ve odometri `diff_drive_controller` (her tarafta iki teker) tarafından yapılır.

## Gerekçe
- Kontrolcü (kinematik, odometri, hız limitleri) ile donanım (protokol, birim) temiz ayrılır.
- Aynı controller yapılandırması gerçek araç, sim ve mock'ta çalışır → sim'de doğrulanan davranış
  gerçeğe taşınır.
- Gömülü benzetmesi: `SystemInterface` = HAL; `controller_manager` = sabit periyotlu kontrol task'ı.

## Değerlendirilen alternatifler
1. **Doğrudan `cmd_vel` dinleyen özel sürücü düğümü** — basit ama kinematik/odometri her sürücüde
   yeniden yazılır; sim ile ortak yapı kalmaz.
2. **Hazır hoverboard ROS sürücüsü** — referans olarak faydalı; iki kartlı 4WD yapımız, profil
   sistemi ve güvenlik gereksinimlerimiz için kendi eklentimizi yazmak daha temiz.

## Sonuçlar
- Jazzy ros2_control API'sine bağlıyız (Kilted'de bazı imzalar değişti → örnek kopyalarken dikkat).
- Skid-steer, diff-drive modeliyle yaklaşık modellenir; dönüşte kayma olur → `wheel_separation_multiplier`
  kalibrasyonu + IMU füzyonu (EKF) ile telafi.

## Geri dönüş maliyeti
Orta — eklenti kodu protokol katmanı sayesinde başka bir yapıya taşınabilir.
