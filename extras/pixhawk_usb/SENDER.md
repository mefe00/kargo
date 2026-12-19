# Pixhawk USB gönderici anlaşması

Bu, önerilen hat formatıdır. Paket C içindeki yazılım veya özel firmware için doğrulanmış bir varsayılan değildir.
Gönderici geliştiricisi standart MAVLink üretebiliyorsa alıcıda değişiklik gerekmez.

- USB CDC seri port, ikili MAVLink 2 common. MAVLink 1 de okunur. Metin, JSON, satır sonu veya ek paket başlığı ekleme.
- Önerilen başlangıç ayarları SYSID 1, COMPID 1, 115200 8N1. CDC hız ayarını yok sayabilir.
  Bunlar değişirse alıcı profilini de güncelle. Akışı açılışta başlat. Alıcı heartbeat veya istek yollamaz.
- Her mesaj türünde zaman artmalı. Boot zamanını ve UTC zamanını aynı akışta dönüşümlü kullanma.
  Yeniden başlatmada port açık kalırsa alıcıyı da yeniden başlat.
- Eksenler gövde FRD. X ileri, Y sağ, Z aşağı. Düz duran kartta ivmeölçer Z yaklaşık −9,81 m/s².
  Sensör montaj dönüşümünü iki kez uygulama.

| Önerilen akış | Hız | İçerik |
|---|---:|---|
| HIGHRES_IMU (105) | 100 Hz | time_usec, id=0, ivme m/s², gyro rad/s, manyetik alan gauss, abs_pressure hPa, temperature °C |
| GPS_RAW_INT (24) | 5 Hz | time_usec, fix_type, lat/lon derece × 10⁷, alt MSL mm, mevcutsa alt_ellipsoid mm, uydu sayısı |

HIGHRES_IMU.fields_updated yalnız yeni alanları işaretlesin. Alıcı aynı pakette altı IMU biti
(0x003F), üç manyetik alan biti (0x01C0), basınç (0x0200), sıcaklık (0x1000) gruplarına bakar.
Örneğin IMU her örnekte, diğer üç grup her beşinci örnekte güncellenebilir.
GPS konumu geçersizse fix_type 0 veya 1 gönder. Sahte konum üretme.

Alternatif olarak SCALED_IMU (26, time_boot_ms, mG, mrad/s, mgauss) ile
SCALED_PRESSURE (29, time_boot_ms, hPa, sıcaklık °C × 100) kullanılabilir.
Aynı ölçümü iki ayrı mesaj tipinden sürekli gönderme. RAW_IMU (27) ham sayımları
ölçek belirsizliği nedeniyle yalnız paket olarak saklanır, SI ölçümü üretilmez.

## Örnek

[example.py](example.py) sanal ölçümleri standart çıktıya yazar. Kartı açmaz.
Jetson'da bu dizinden yalnızca test dosyası üretmek için aşağıdaki komutu kullan.

```bash
PYTHONPATH="$HOME/.local/share/kargo/pixhawk-2.4.50" python3 example.py > /tmp/example.mavlink
```

10 saniyede 1000 IMU, 200 basınç, 200 sıcaklık, 200 manyetik alan ve 50 GPS örneği beklenir.
Gerçek sensör yerine kullanma. Özel format zorunluysa örnek ikili kayıt, alan dizilimi,
uç sırası, ölçekler, kontrol toplamı ve sürüm bilgisi gerekir.

Kaynaklar: [MAVLink common](https://mavlink.io/en/messages/common.html),
[hattaki paket biçimi](https://mavlink.io/en/guide/serialization.html),
[ArduPilot akış ayarları](https://ardupilot.org/dev/docs/mavlink-requesting-data.html).
