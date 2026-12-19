# T-020 / T-021 · Harmonic kampüs testi

Jetson üzerinde depo kökünde ROS Jazzy ve Gazebo Harmonic ile çalışır.
gz_ros2_control paketine ihtiyaç duyar. Bu Jetson'da Jazzy paketi sistem
kurulumu yapılmadan ~/.local/share/kargo/gz-control altında açıldı.
Temiz ortamda rosdep ile paket bağımlılıklarını kur. Simülasyonu gerçek araçla
aynı DDS alanında çalıştırma.

```bash
source tools/env.sh
source src/sim/kargo_sim/env.sh
export ROS_DOMAIN_ID=90 GZ_PARTITION=kargo_campus
ros2 launch kargo_sim campus.launch.py
```

Bu giriş yalnız sim profilinden URDF, atalet ve kontrolcü ayarlarını üretir.
Teker başına toplam kütlenin %3'ü varsayıldı. Kamera görüş açısı ve teker
temas modeli nominaldir. Saha istasyonları için koridor ve iki giriş bulunur.
IMU, LiDAR, RGB, derinlik ve iki CameraInfo yayını kurulur. Derinlik metre
cinsinden 32FC1 görüntüden milimetre cinsinden 16UC1 görüntüye çevrilir.
Ctrl+C ile kapat. Bu giriş gerçek platformu veya joystick sürücüsünü başlatmaz.

Otomatik test için çalışan simülasyonu kapatıp aşağıdaki komutu çalıştır.

```bash
bash src/sim/kargo_sim/test/run.sh
```

Test kendi Gazebo bölümünü açar. MANUAL ve OK sahte durumlarını yalnızca test
konularında yayınlar. Gerçek motion_arbiter_node çıkışını /test_t021/drive
üzerinden Gazebo diff_drive_controller alır. Teker odometrisinde en az 5 cm
ilerleme ve komut kesildikten sonra durma aranır. T-018 bağımsız sınanır.

2026-12-19 tarihinde Jetson'da beş ardışık koşu geçti. Test başına 8,64–8,77 s,
ilerleme 0,384–0,389 m, ölçüm aralığında gerçek zaman oranı 0,960–0,971.
İlk GPU kısıtlı oturumda yaklaşık 0,19 görüldü. Görüntü mesajlarının tümü
test abonesine ulaşmadı. Tüm sözleşme kontrolleri ve ortak robot.launch.py
T-019 ile bütünleştirilecek. Nav2 rotası ve fiziksel sürüş bu testin dışında.

## Kampüste otonom istasyon denemesi

Jazzy çalışma alanını symlink-install ile derledikten sonra depo kökünde çalıştırın.
Aynı makinede ROS alanı 89'u bu denemeye ayırın. Betik yerel keşif ve ayrı
Gazebo bölümü kullanır. Sahte motor geri bildirimi ve acil duruş girişi ile
arbiter çıkışı /sim_autonomy altında kalır. Fiziksel sürücü başlatılmaz.

```bash
bash tools/sim_autonomy.sh
run=$(cat ~/.local/share/kargo/runs/latest-path)
cat "$run/success"
bash tools/sim_autonomy.sh "$run/observed/main.yaml"
```

İlk koşuda dünya geometrisinden referans harita üretilir. Teker odometrisi ve
IMU simüle edilir. EKF yerel hareketi izler. AMCL bilinen başlangıçtan itibaren
LiDAR taramalarını haritayla eşleştirir. SLAM Toolbox ayrı bir harita çıkarır
ve map → odom dönüşümünü yayınlamaz. İkinci koşuda ilk sürüşün LiDAR haritası
kullanılır. Yalnızca aynı simülasyonda üretilmiş haritaları verin.

Nav2, dropoff_a için rota üretir. Lazer ve derinlik noktaları yerel engel
haritasını ve çarpışma denetimini besler. Başarı için istasyona varış, IDLE,
yeni sıfır hız komutu, durmuş teker odometrisi ve SLAM kaydı aranır.
Her koşunun launch.log, observed/main.yaml, main.pgm ve campus.posegraph
dosyaları ayrı saklanır. Hatalı koşu da kısmi harita bırakabilir.
Başarıyı betiğin sıfır çıkış kodu ve success dosyasıyla kontrol edin.
Konum tahmini bağımsız ölçüm değildir. Saha kalibrasyonu ve gerçek sürüş
testleri ayrıca gereklidir.
