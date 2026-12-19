# T-013 · Manuel giriş doğrulaması

Durum **review**. Hedef kullanımda joystick uzak operatör bilgisayarına bağlanır.
Jetson üzerindeki USB bağlantısı yalnızca geçici tezgah testi içindir.
Mevcut launch joystick sürücüsünü yerel başlatır. Uzak bağlantı henüz uygulanmadı.
Araç tarafında komut tazeliği ve hız sınırları denetlenmeli. Bağlantı kesildiğinde
eski komutlar tekrarlanmamalı, yeniden bağlantıda düğme bırakılıp tekrar basılmalıdır.

Gerçek sürüş onayı yok. Bu launch motorları başlatmaz veya MANUAL istemez.
Önce ROS Jazzy ortamında joy, teleop_twist_joy ve python3-evdev bağımlılıklarını doğrula.
Proje ortamını yükle. Donanım yazılımı çalışmayan, ayrı bir ROS alanında test et.

```bash
source tools/env.sh
export ROS_DOMAIN_ID=87
colcon build --symlink-install --packages-up-to kargo_bringup
source install/local_setup.bash
colcon test --packages-select kargo_bringup --ctest-args -R test_teleop
colcon test-result --verbose
```

- test_teleop_launch sahte Joy, MANUAL ve OK üretir. Gerçek dönüştürücü ve arbiter
  kullanılır. Hareket çıkışı /test_t013/output konusuna yönlendirilir.
- Simülasyonda /clock çalışırken ve motor donanımı bağlı değilken
  `ros2 launch kargo_bringup teleop.launch.py profile:=sim` joystick'i seçer.
  config/teleop.yaml içindeki düğme 4 ve eksen 1/0 örnek eşlemedir.
  Tetik basılı başlangıçta yayın olmamalı. Önce bırakıp sonra bas.
- Klavye için aynı komuta `keyboard_device:=<ayrılmış-Linux-event-aygıtı>` ekle.
  Yalnızca ayrı bir USB klavye kullan. Süreç aygıtı özel erişime alır.
  Ana klavye ve SSH terminali uygun değildir. Boşluk basılıyken W/S ileri/geri,
  A/D sol/sağ. Ayrı terminalden süreci kapat. Bağımsız fiziksel E-stop gerekli.
- /cmd_vel/teleop üzerinde TwistStamped, base_link ve profil hız sınırını kontrol et.
  Bırakınca tek bir damgalı sıfır komutu gelmeli, ardından yayın kesilmeli. Aktifken
  bozuk veya bayat giriş ve düğümün Ctrl-C ile kapanması da tek bir sıfır üretir.
  Böylece arbiter yavaşlamaya zaman aşımını beklemeden başlar. Bağlantı kopunca sürücünün eski girdiyi tekrar
  yayınlamadığını ayrıca doğrula. Tekrar bağlantıda bırakmadan hareket oluşmamalı.
  Bu kontroller başarısızsa sürüşe geçme.
- F-04 kapsamında son geçerli komutun süresi dolunca arbiter sıfırı hedefler.
  Bu, sıfır mesajı kaybolursa veya kaynak tamamen susarsa devreye giren yedek katmandır.
  Gerçek durma süresi yavaşlama sınırına da bağlıdır. İkinci başlatma kilidi aynı
  kullanıcı ve ana dizinle sınırlıdır. Farklı makinelerden eşzamanlı yayın yapma.
