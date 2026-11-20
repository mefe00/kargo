# kargo_description — profilden üretilen URDF

Araç modeli (gövde, 4 teker, sensör çerçeveleri, ros2_control bloğu) bir **şablondur**. İçinde hiç
sayı yoktur. Bütün ölçüler araç profilinden gelir:

```
profiles/<profil>.yaml ──► kargo_config.description ──► xacro argümanları ──► urdf/kargo.urdf.xacro ──► URDF
 (ölçüler, montajlar)       (TBD kontrolü, IMU pozu)      (38 metin değeri)      (şablon + makrolar)     robot_state_publisher
params/sensor_models.yaml ─┘  (D435i / A1M8 veri sayfası geometrisi)
```

Ölçü değiştirmek için profili düzenle, xacro'ya dokunma. Kararlar: ADR-0010.
Çerçeve sözleşmesi: `contracts/tf_tree.yaml` (`robot_frames`, test birebir karşılaştırır).

| Dosya | İçerik |
|---|---|
| `urdf/kargo.urdf.xacro` | Ana şablon: base_footprint → base_link, gövde, tekerler, hazne, sensörler |
| `urdf/wheel.xacro` | Teker makrosu (continuous joint, eksen +y) + gövdenin ön şeridi |
| `urdf/sensors.xacro` | Lidar, derinlik kamerası (+ optik çerçeveler), IMU makroları |
| `urdf/ros2_control.xacro` | `<ros2_control>`: `<plugin>` = profilin `drive.hardware_plugin`'i |
| `rviz/kargo.rviz` | Masaüstü olan bir makine için RViz ayarı (Jetson'da GUI yok) |
| `scripts/wheel_spin_demo.py` | Yalnızca görüntüleme: tekerleri yavaşça ileri döndürür (`/joint_states`) |

## Çalıştırma (Jetson, SSH + tmux)

```bash
source tools/env.sh
ros2 launch kargo_bringup display.launch.py profile:=sim foxglove:=true
#   joints:=spin (varsayılan) | zero | external     spin_rate:=0.5 [rad/s]     rviz:=false
```

`profile:=dev_proto_v0` şimdilik reddedilir: ölçüler TBD (Q-07). Hata mesajı ölçülecek alanları tek
tek listeler. Bu liste "donanım gelince doldurulacaklar" listesidir.

## Laptoptan Foxglove ile bağlanma

1. **Tünel** (laptop terminali; açık kaldığı sürece çalışır):
   `ssh -N -L 8766:127.0.0.1:8766 mefe@<jetson-ip>`
2. **Foxglove** → *Open connection* → *Foxglove WebSocket* → **`ws://localhost:8766`** → *Open*.
   Köprü yalnızca Jetson'ın kendisini dinler (127.0.0.1) ve salt izleme yapar (ADR-0009).
3. **3D paneli ekle:** bir panelin ⋮ menüsü → *Change panel* → **3D**.
4. **Modeli ekle:** Model kendiliğinden gelmez, çünkü köprüde parametre yetkisi kapalı. 3D panel
   ayarlarında (sol kenar çubuğu):
   - *Custom layers* → **+** → **URDF**
   - **Source: Topic**, Topic: **`/robot_description`**
   - **Control mode: Transforms** (teker açıları TF'ten gelir)
   - İsteğe bağlı: *Label* `KARGO`, *Show axis* açık, *Axis scale* 0.15
5. **Çerçeve:**
   - *Frame → Display frame*: **`base_footprint`**
   - *Fixed frame*: `<Root frame>` olarak kalabilir; ağacın kökü zaten base_footprint (harita/odom
     yok, display yalnızca robotu yayınlar).
6. **TF ağacı:**
   - *Transforms* bölümünde **Labels** açık, *Axis scale* ~0.15
   - Listede 16 çerçeve görünmeli; birine tıklayınca *Values relative to: Parent* ebeveyne göre
     konumu gösterir.

## Kabul kontrolü: "model doğru yönde mi?"

Foxglove'da eksen renkleri: **kırmızı = x, yeşil = y, mavi = z**. Değerler sim profilindeki
nominal tahminler içindir. Kontrol et:

| Ne | Nerede görünmeli |
|---|---|
| `base_footprint` | Zeminde (ızgara düzlemi), aracın tam ortasında |
| `base_link` | base_footprint'in **8.25 cm üstünde** (teker yarıçapı = aks hattı), aynı x/y |
| **x (kırmızı)** | **Turuncu şeritli ön yüze** bakar; lidar ve kamera bu taraftadır |
| **y (yeşil)** | Aracın **soluna** bakar: `wheel_front_left_link` ve `wheel_rear_left_link` yeşil ok tarafında (y = +0.25) |
| **z (mavi)** | Yukarı |
| 4 teker | Siyah silindirler. Merkezleri aks hattında, alt kenarları zemine değer. Ön tekerler x = +0.20, arka tekerler x = −0.20 |
| Teker dönüşü (`joints:=spin`) | Her tekerdeki **sarı çubuğun üst ucu öne doğru** (turuncu şerit yönüne) döner, **dört teker de aynı yönde** |
| `lidar_link` | x = +0.20, yerden 0.38 m; gövde üstünde gri silindir, eksenleri base_link ile paralel |
| `camera_link` | x = +0.32, yerden 0.48 m; kırmızı ok **~15° aşağı** eğik (negatif engelleri görmek için) |
| `camera_*_optical_frame` | Optik kural: **mavi (z) ileri**, kırmızı (x) sağa, yeşil (y) aşağı |
| `imu_link` | Kameranın içinde (D435i IMU'su), kamerayla aynı eğimde |
| `compartment_link` | Gövdenin içinde, biraz arkada; yeşil yarı saydam kutu (hazne) |

Teker dönüşü önemli bir işaret kontrolüdür: diff_drive_controller "pozitif teker hızı = araç ileri"
diye varsayar. Bir teker ters dönerse URDF'teki eksen işareti yanlıştır.

Foxglove'suz aynı kontrol (Jetson terminali):

```bash
ros2 run tf2_ros tf2_echo base_footprint lidar_link       # Translation: [0.200, 0.000, 0.383]
ros2 run tf2_ros tf2_echo base_footprint wheel_front_left_link   # y = +0.250, açı sürekli değişir
ros2 topic echo /joint_states --once                      # 4 teker joint'i, velocity = spin_rate
```

## Ölçüler gelince (gerçek araç)

1. Ölç ve `profiles/dev_proto_v0.yaml`'a yaz:
   - teker yarıçapı ve genişliği, iz genişliği, dingil mesafesi
   - gövde kutusu ve yerden açıklığı
   - hazne merkezi ve boyutu
   - lidar ve kamera montajı

   **Montajlar base_link'e göredir:** z = yerden yükseklik − teker yarıçapı. Kamera için
   `camera_link` derinlik orijinidir. Montajı alttaki vida deliğinden ölçtüysen
   `sensor_models.yaml` içindeki `link_from_bottom_screw_xyz` ofsetini ekle.
2. `ros2 run kargo_config validate --profile dev_proto_v0 --mode navigation --checklist` kalanı
   gösterir.
3. `sim.yaml`'daki NOMİNAL satırları sil: ikiz gerçek ölçüleri miras alır.
4. `ros2 launch kargo_bringup display.launch.py profile:=dev_proto_v0 foxglove:=true` ile yukarıdaki
   kontrolü tekrarla.

IMU kaynağı da profilden seçilir (`sensors.imu.source`):
- Bugün: D435i'nin dahili IMU'su. `imu_link` pozu kamera montajından hesaplanır.
- Ayrı bir kart (nihai araçta ECU; ara çözüm olarak Pixhawk, Q-16): `sensors.imu.mount` verilir.
  Kod değişmez.

## Henüz yok

- Kütle/atalet ve çarpışma geometrisi → Gazebo ile (T-020).
- `HoverboardUartSystem` için `<hardware><param>` → T-011.
- Rampada eğim: `base_footprint → base_link` sabittir (ADR-0010).
