# Mimari Karar Kayıtları (ADR)

Her önemli karar bir dosyadır: neden alındı, alternatifler neydi, geri dönmek ne kadar pahalı.
Yeni ADR: `/adr <başlık>` (şablon: `TEMPLATE.md`).

Durumlar: **Önerildi** · **Kabul edildi** · **Yerini aldı: NNNN** · **Reddedildi**

| No | Başlık | Durum |
|---|---|---|
| [0001](0001-platform-jetpack72-jazzy.md) | Platform: Ubuntu 24.04 + JetPack 7.2.x + ROS 2 Jazzy | Kabul edildi (laptop kısmı: 0009) |
| [0002](0002-sozlesme-odakli-moduler-mimari.md) | Sözleşme odaklı, profil ile birleştirilen modüler mimari | Kabul edildi |
| [0003](0003-ros2-control-donanim-soyutlama.md) | Hareket donanımı soyutlaması için ros2_control | Kabul edildi |
| [0004](0004-tek-hareket-yetki-noktasi.md) | Tek hareket yetki noktası: motion_arbiter | Kabul edildi |
| [0005](0005-gorev-katmani-fsm.md) | Görev katmanı: açık FSM (Python) + navigasyonda Nav2 BT | Kabul edildi |
| [0006](0006-dds-yerel-uzak-izleme-foxglove.md) | DDS araç içinde yerel, uzak izleme foxglove_bridge | Kabul edildi |
| [0007](0007-mvp-ic-mekan-kapsami.md) | MVP kapsamı: iç mekân / gölgeli alan, 2D SLAM haritası | Kabul edildi |
| [0008](0008-jetson-mcu-protokolu-kargo-link.md) | Jetson ↔ MCU: taşıyıcıdan bağımsız `kargo_link`, MCU'da ROS yok | Önerildi |
| [0009](0009-gelistirme-jetsonda-laptop-foxglove.md) | Geliştirme Jetson'da (SSH + tmux), laptop yalnızca Foxglove | Kabul edildi |
| [0010](0010-govde-cerceveleri-ve-profilden-urdf.md) | Gövde çerçeveleri: base_footprint tabanı, base_link aks hattında, URDF profilden | Kabul edildi |
| [0011](0011-sensor-suruculeri-ve-imu-cerceve-donusumu.md) | Sensör sürücüleri (`rplidar_ros`, `realsense2_camera` apt) ve IMU optik→REP-103 adaptörü | Kabul edildi |
| [0012](0012-guvenlik-durum-makinesi-ve-arbiter-kurallari.md) | Güvenlik durum makinesi ve `motion_arbiter` karar kuralları (`S2`–`S4`, `N1`–`N2`) | Kabul edildi |
