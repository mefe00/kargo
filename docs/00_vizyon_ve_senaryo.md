# 00 · Vizyon, Senaryo ve Kapsam

## 1. Ürün tanımı

Sınırları belli bir alanda (üniversite kampüsü, site, şirket yerleşkesi) kuryeden, kargo
firmasından veya şahıstan gelen teslimatları **giriş noktasından alıcıya** taşıyan, iç ve dış
mekânda çalışan otonom teslimat aracı.

Çözdüğü problem: Kurye alanın içine giremez (kural, güvenlik, zaman). Alıcı kapıya kadar yürüyüp
geri dönmek zorunda kalır. Araç bu "son 600 metre"yi üstlenir.

## 2. Aktörler

| Aktör | Rolü | Araçla etkileşimi |
|---|---|---|
| Kurye | Teslimatı kapıya getirir | Kimlik doğrular (MVP: PIN, ileride QR) → hazneye koyar |
| Alıcı | Teslimatı alır | Bildirim alır → araca gelir → doğrular → alır |
| Operatör | Sistemi kurar ve izler | Haritalama, istasyon tanımı, izleme (Foxglove), müdahale (teleop) |
| Araç | Taşır | Otonom sürüş, hazne yönetimi, durum bildirimi |
| Backend (ileride) | Siparişleri araca bağlar | Görev oluşturur, kod/QR üretir, bildirim gönderir |

## 3. Referans senaryo — Marmara Üniversitesi Maltepe Yerleşkesi

Yerleşkenin iki girişi var: **alt kapı** ve **Fındıklı girişi (üst kapı)**. Kurye girişi yasak.

1. Alıcı, Teknoloji Fakültesi **T2 binası 1. katta**; bir uygulamadan yemek siparişi veriyor.
2. Kurye Fındıklı girişine geliyor; orada bekleyen araç **IDLE** durumda (istasyon: `gate_findikli`).
3. Kurye kimlik doğrular (MVP: keypad'e görev PIN'i; ileride telefonla QR). → **LOADING**
4. Hazne kilidi açılır, kurye paketi koyar, kapak kapanır, kilit kapanır, kapak sensörü doğrular
   (MVP'de sensör yok: kurye kapağı kapattığını keypad'de D tuşuyla onaylar).
5. Araç hedefe (`t2_entrance`) rota planlar ve gider. → **EN_ROUTE**
   - Yayalar, bisikletler, park etmiş araçlar, kaldırım kenarları; gerektiğinde yavaşlar/durur/bekler.
6. Hedefe varır, alıcıya "Konumdayım" bildirimi gider. → **AWAITING_PICKUP** (zaman aşımı sayacı başlar)
7. Alıcı gelir, doğrular (PIN/QR) → kilit açılır → paketi alır → kapak kapanır. → **UNLOADING**
8. Araç başlangıç istasyonuna döner. → **RETURNING** → **IDLE**

İstisnalar: alıcı gelmez (zaman aşımı → paketle üsse dön, bildir), yol tıkalı (bekle → yeniden
planla → operatöre bildir), batarya düşük (yeni görev kabul etme / üsse dön), sensör arızası
(yavaş mod veya güvenli dur), kapak hareket hâlinde açılırsa (dur, alarm).

### Tasarım varsayımları (kullanıcıyla doğrulanacak)
- **A-01**: Araç merdiven ve asansör kullanmaz. Alıcı 1. kattaysa teslim noktası **binanın zemin
  kat girişi**dir. (Asansör entegrasyonu ileride ayrı bir proje.)
- **A-02**: Alan içinde araç yaya yollarını kullanır; araç yoluna çıkmaz veya yalnızca tanımlı
  geçişlerde çıkar (saha dosyasındaki keepout/speed bölgeleri).
- **A-03**: Gündüz operasyonu öncelikli. Gece/yağmur sonraki faz.
- **A-04**: Tek araç. Filo yönetimi sonraki faz, ama arayüzler filoya açık tasarlanır.

## 4. Kullanım vakaları

| ID | Vaka | MVP? |
|---|---|---|
| UC-01 | Kuryeden teslim alma (doğrulama + hazne) | ✅ (PIN) |
| UC-02 | İstasyona otonom sürüş (engelden kaçınma dahil) | ✅ (iç mekân/gölgeli alan) |
| UC-03 | Alıcıya teslim (doğrulama + hazne) | ✅ (PIN) |
| UC-04 | Üsse dönüş | ✅ |
| UC-05 | Alıcı gelmedi → zaman aşımı → dönüş | ✅ |
| UC-06 | Yol tıkalı → bekle/yeniden planla/bildir | ✅ (temel) |
| UC-07 | Operatör müdahalesi (teleop, durdur, iptal) | ✅ |
| UC-08 | Batarya düşük davranışı | ✅ (temel) |
| UC-09 | Yeni saha kurulumu (haritalama, istasyon tanımı) | ✅ |
| UC-10 | Dış mekânda GNSS/RTK ile uzun rota | ❌ (P8) |
| UC-11 | QR ile doğrulama (ekran/kamera) | ❌ (P8) |
| UC-12 | Backend/uygulama ile sipariş entegrasyonu, bildirim | ❌ (P8) — MVP'de stub |
| UC-13 | Çoklu bölge/harita geçişi (bina içi ↔ dışı) | ❌ (P8) |

## 5. Operasyonel gereksinimler (ilk hedefler, saha dosyasıyla ayarlanır)

| Gereksinim | MVP | Nihai |
|---|---|---|
| Maks. hız | 0.6 m/s | 1.2–1.5 m/s (yaya alanında) |
| Yük | 10 kg | 10 kg |
| Ortam | İç mekân + gölgeli dış mekân | İç + dış, güneş altında |
| Rota uzunluğu | ~50–150 m (laboratuvar/koridor) | ~600 m+ |
| Konumlama | 2D lidar SLAM haritası | GNSS-RTK + harita + görsel/tekerlek odometrisi |
| Kimlik doğrulama | Keypad PIN | QR (telefon/ekran) + PIN yedek |
| İzleme | Foxglove (Wi-Fi) | Backend + mobil uygulama (+ LTE) |

## 6. MVP tanımı (bitti sayılma ölçütü)

> Elimizdeki donanımla (Orin Nano, RPLIDAR A1M8, RealSense D435i, 2× hoverboard kartı, keypad,
> 12 V kilit) **önceden haritalanmış bir iç mekân/gölgeli alanda**, iki istasyon arasında,
> engellerden kaçınarak, keypad PIN ile hazne açıp kapayan, alıcı gelmezse geri dönen tam bir
> teslimat döngüsünü **10 denemede en az 9 kez** operatör müdahalesi olmadan tamamlamak.

Ayrıntılı test kartı: `tests/field/test_karti_sablonu.md`, görevler: `tasks/backlog.yaml` (P0–P7).
