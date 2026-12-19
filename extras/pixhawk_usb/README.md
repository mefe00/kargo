# Geçici Pixhawk USB alıcısı

[Robotistan Paket C](https://www.robotistan.com/ucus-kontrol-karti-seti-paket-c) için
bağımsız ROS 2 Jazzy tezgah modülü. Kartın yüklü yazılımı henüz bilinmiyor.
Önce [gönderici anlaşmasını](SENDER.md) paylaş. Bu modül USB üzerinden MAVLink okur.
MAVROS köprüsü, komut kanalı, kalıcı servis veya otomatik başlatma eklemez.
Kendi kartın geldiğinde süreç kapalıyken bu klasörü projeden çıkarmak yeterli.
Mevcut sensör launch dosyaları, TF ağacı, EKF ve araç profilleri değişmez.

## Jetson üzerinde ilk deneme

Mevcut Jetson'da bağımlılıklar yerel dizinde hazır. Başka ortamda ROS Jazzy,
derlenmiş kargo_common, python3-yaml ve requirements.txt bağımlılıkları gerekir.
Komutları depo kökünde çalıştır. Motor beslemesini kapalı tut. USB takmadan ve
taktıktan sonra listeyi karşılaştır. LiDAR veya motorların seri portunu seçme.

```bash
bash extras/pixhawk_usb/run.sh --list
bash extras/pixhawk_usb/run.sh --port /dev/serial/by-id/KARTIN_TAM_ADI
```

Son argümanı listede yeni görünen tam yol ile değiştir. by-id yoksa doğrulanmış
/dev/ttyACM numarasını kullan. Numaralı yol yeniden takılınca değişebilir.
Kalıcı seçim için profile.yaml kopyasında port ve kimlikleri ayarla, --profile ile ver.
Aynı portu başka uygulama açmasın. Tek alıcı örneği çalıştır.
Alıcı her saniye yeniden bağlanmayı dener. Ctrl+C ile kapat.

İkinci terminalde aşağıdaki kontrolleri yap.

```bash
source tools/env.sh
ros2 topic echo --once /pixhawk_usb/diagnostics
ros2 topic echo --once /pixhawk_usb/imu --qos-reliability best_effort
ros2 topic hz /pixhawk_usb/imu
ros2 topic echo --once /pixhawk_usb/pressure --qos-reliability best_effort
ros2 topic echo --once /pixhawk_usb/fix --qos-reliability best_effort
```

| Özel konu /pixhawk_usb/ altında | Tip ve yorum |
|---|---|
| imu | sensor_msgs/Imu, m/s² ve rad/s, yönelim yok |
| magnetic_field | sensor_msgs/MagneticField, tesla |
| pressure | sensor_msgs/FluidPressure, mutlak Pa |
| temperature | sensor_msgs/Temperature, °C |
| fix | sensor_msgs/NavSatFix, derece ve WGS84 elipsoit yüksekliği m |
| altitude_msl | std_msgs/Float64, 3D fix ile deniz seviyesine göre m |
| mavlink_sensor_packet | std_msgs/UInt8MultiArray, desteklenen beş mesajın özgün paketleri, başlık ve kaynak zamanı dahil |
| diagnostics | diagnostic_msgs/DiagnosticArray, bağlantı, sayaçlar ve son aralıktaki hızlar |

Sensörler kargo_common sensor_imu QoS kullanır. Özel tanı konusu reliable, derinlik 1.
ROS başlıkları alım anını gösterir. Bir USB okumasında birden fazla örnek gelebilir.
Gövde FRD → FLU dönüşümü (x, −y, −z) yapılır. pixhawk_imu_link ve pixhawk_gps_link
yerel etiketlerdir. TF yayınlanmaz. GPS elipsoit alanı eksik veya sıfırsa yükseklik
NaN olur. MSL ile karıştırılmaz. Fix yoksa konum NaN ve STATUS_NO_FIX gelir.
Ham paketlerde tekrarlar bulunabilir. Çevrilmiş ölçümlerde aynı veya geriye giden
zamanlar atılır. HIGHRES_IMU bir kanalda görülünce o bağlantıda aynı kanalın
ölçekli alternatifi bastırılır. USB tekrar açılınca seçim ve zaman geçmişi sıfırlanır.

## Kabul ölçümleri ve sorun giderme

1. Düz ve hareketsiz kartta z yaklaşık +9,81 m/s², gyro yaklaşık sıfır olmalı.
   Eksenleri tek tek kontrol et. Gerçek montaj ve pusula kalibrasyonu henüz bilinmiyor.
2. Basıncı aynı noktadaki bağımsız barometreyle karşılaştır. GNSS için açık gökyüzünde
   geçerli fix bekle. Gözlenen hızları SENDER.md hedefleriyle karşılaştır.
3. USB çıkarılınca yayın durmalı, diagnostics ERROR olmalı. Tekrar takınca yeni veriler
   başlamalı. Kablo takılıyken IMU, GPS veya basınç iki saniye sessizse STALE beklenir.
   OK yalnız veri gelişini gösterir. Doğruluk, zaman senkronu veya sürüş izni anlamına gelmez.
4. other_source sayacı artarsa SYSID/COMPID kontrol et. bad artarsa formatı, seri ayarını
   ve kabloyu kontrol et. Yalnız HEARTBEAT geliyorsa göndericide ölçüm akışını etkinleştir.
   USB açılırken DTR/RTS değişimi bazı kartları yeniden başlatabilir. Uygulama veri yazmaz.
5. Ctrl+C ile kapat. Saklanan konum ve ham GPS paketlerini açık depoya yükleme.

Kart olmadan `bash extras/pixhawk_usb/test.sh` sanal seri portta testleri çalıştırır.
Gerçek kart testi bekliyor. Bu sensörleri konum kestirimine bağlamadan önce saat uyumu,
montaj dönüşümü, kovaryanslar ve kaynak seçimi doğrulanmalı.

[ROS koordinatları](https://www.ros.org/reps/rep-0103.html) ·
[NavSatFix](https://docs.ros.org/en/jazzy/p/sensor_msgs/msg/NavSatFix.html)
