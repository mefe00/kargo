# T-043 · İstasyon hedefi

station_navigator.py tek bölgeli saha dosyasından istasyon kimliğini map
çerçevesinde metre ve radyan cinsinden hedefe dönüştürür. /navigation/go_to_station
isteğini /navigate_to_pose üzerinden Nav2'ye iletir. Hız komutu yayınlamaz.

- Geçersiz kimlik, ikinci eşzamanlı istek ve henüz hazır olmayan Nav2 sunucusu
  hedef kabul aşamasında reddedilir.
- İptal, Nav2'ye iletilir. Üst aksiyon iptal sonucunu alt hedeften sonra verir.
- Saha seçimi site parametresiyle yapılır. Haritası eksik, pozu TBD, birden fazla
  bölgesi olan veya maske gerektiren sahalarla servis başlamaz.
- Gerçek harita ve Nav2 çalışması henüz doğrulanmadı. Testte kullanılan geçici
  harita dosyası yalnız dosya varlığı doğrulaması içindir. Harita verisi içermez.

Depo kökünde testler için:

```bash
source tools/env.sh
export ROS_DOMAIN_ID=94
colcon test --packages-select kargo_navigation --return-code-on-test-failure
colcon test-result --test-result-base build/kargo_navigation --verbose
```

Sahte Nav2 sunucusu ve hedefler /test_t043 altında kalır. Bu test Gazebo'da
bir istasyona fiziksel olarak varıldığını göstermez.
