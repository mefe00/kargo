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

## Kamera ile yavaşlama deneyi (yalnız Gazebo)

Jetson'da depo kökünden `bash tools/sim_vision.sh` çalıştırın.
Normal `bash tools/sim_autonomy.sh` modeli yüklemez.
`tools/sim_view.py` yeniden başlatıldığında son öneriyi gösterir.
Kırmızı şerit yalnız görseldir, referans haritada veya fiziksel çarpışma
modelinde bulunmaz. Araç şeridi yaklaşırken algılar. Kamera görüşünden
çıktığında altı geçerli negatif örneğin ardından öneri kalkar. Bu yöntem
aracın arkasının şeritten tamamen çıktığını garanti etmez.

YOLOv8n kutusu ve küçük SegFormer maskesi birlikte, yalnızca tek sınıf
(red_zone) için çalışır. 160×120 RGB görüntüde güveni 0,25 üzerinde ve
merkezi orta bölgede olan kutu ile maskenin merkezi alt bölgesinde en az
32 hücre aranır. Deneysel Nav2 kontrolcüsü özel /sim_zone/limit konusundan
yüzde 50 hız önerisi alır. Sıfır değeri ek sınırı kaldırır. Emniyet kararları
geometri ve sağlık zincirindedir. 350 ms üzeri görüntüler atılır. Görüntü
kesilirse son öneri korunur. Düğüm çıkarsa simülasyon kapatılır.
Test Nav2 komutunda önce normal, sonra kısıtlı, ardından normal hız ve
istasyonda duruş arar. Komut ölçümü tekerlek hızından farklıdır.
Deney saha sürüşü, yaya tanıma veya acil durdurma amacıyla kullanılamaz.

### Eğitim ve yeniden üretim

Aşağıdaki adımları Jazzy çalışma alanı derlenmiş bir Jetson üzerinde uygulayın.
Ağırlıkları yalnız güvenilir yerel eğitim çıktısından yükleyin. Ultralytics
lisans seçenekleri https://www.ultralytics.com/license adresindedir.
Bu deney için ağırlıklar ve kareler Git dışında tutulur. Çıktı klasörü
yeni olmalıdır. Mevcut paint1 dizininin üzerine eğitim yapılmaz.

```bash
base=$HOME/.local/share/kargo
code=src/sim/kargo_sim/autonomy
python3 -m venv --system-site-packages "$base/ml"
"$base/ml/bin/python" -m pip install torch==2.9.1 torchvision==0.24.1 ultralytics==8.4.249 transformers==4.57.6 'numpy<2' opencv-python==4.11.0.86
mkdir -p "$base/models"
curl -fL https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt -o "$base/models/yolov8n.pt"
KARGO_SIM_DEEP=0 KARGO_SIM_RECORD=1 bash tools/sim_vision.sh
train=$(cat "$base/runs/latest-path")
KARGO_SIM_DEEP=0 KARGO_SIM_RECORD=1 KARGO_SIM_SHIFT=1 bash tools/sim_vision.sh
val=$(cat "$base/runs/latest-path")
export YOLO_OFFLINE=true OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
"$base/ml/bin/python" "$code/train_deep.py" "$train" "$val" "$base/models/paint1"
"$base/ml/bin/python" "$code/export_deep.py" "$base/models/paint1"
bash tools/sim_vision.sh
```

Veri toplama koşuları NumPy ile eğitilmiş piksel ve bölge ağlarını kullanır.
Bu ağları yeniden eğitmek için `python3 src/sim/kargo_sim/autonomy/vision.py`
çalıştırın. Derin modellerin öğretim etiketleri simülasyondaki kırmızı
malzemenin renk eşiklerinden üretilir. Başarısız görevden gelen kareler
de algılama eğitimi için kullanılabilir. Eğitim görüntüleri sürüş davranışı
etiketi taşımaz. İkinci kayıt aynı dünyada farklı şerit konumu içerir.
Bu doğrulama gerçek dünya performansını ölçmez.

### Regresyon koşuları ve sonuçların yorumu

- `bash tools/sim_vision.sh` eğitim ortamındaki şeridi kullanır (x = 4 m).
- `KARGO_SIM_SHIFT=test bash tools/sim_vision.sh` şeridi x = 7 m konumuna taşır.
- `KARGO_SIM_SHIFT=clear bash tools/sim_vision.sh` şeridi kaldırır. Modelin
  yavaşlama isteği göndermesi bu koşuda hata sayılır. Diğer güvenlik
  mekanizmaları her koşuda yavaşlatabilir.
- Başarı için betik sıfır ile çıkmalı ve PASS satırı yazmalıdır. Arayüzdeki
  hedefe varış tek başına model testi sonucu değildir.

19 Aralık 2026 Jetson CPU deneyinde 142 kareden 71'i, ayrı doğrulama
koşusundaki 160 kareden 75'i pozitifti. Eğitim kaydının sonuna doğru
eğim alarmı görevi kesti. Bu kayıttan yalnız renkli kamera verisi kullanıldı.
Küçük SegFormer piksel IoU 0,958, YOLOv8n mAP50 0,719, kesinlik 0,925,
duyarlılık 0,707. Tek sınıf ve aynı sentetik malzemeyle ölçüldü.
Hem x = 4 m hem x = 7 m deneyinde Nav2 komutu 0,45 → 0,225 → 0,45 m/s oldu,
araç istasyona ulaştı ve IDLE durumunda durdu.
İşaretsiz kontrol koşusunda model ek hız sınırı istemedi. İlk kapanışta kamera hatası görüldü. Kapanış sırasını düzelttikten sonra kontrol koşusu geçti.
