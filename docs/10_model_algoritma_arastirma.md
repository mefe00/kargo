# Model ve algoritma araştırma planı

19 Aralık 2026 · Proje sahibinin kararı · Takip [T-065–T-068](../tasks/backlog.yaml)

KARGO'da yeni ve mevcut model ve algoritma seçimlerini kaynak, ölçüm ve
tekrarlanabilir karşılaştırmayla gerekçelendireceğiz. **Önceki çalışmalar da bu
yöntemle yeniden değerlendirilecek ve güncellenecek.** Çalışan sürümü
karşılaştırma için saklayacağız. Kanıt mevcut çözümü destekliyorsa seçim
gerekçesini ve sınırlarını güncelleyeceğiz. İşleyen aracı değiştirmek için
adayın kazancını ve güvenlik sınırlarını aynı koşullarda göstereceğiz.

## Mevcut sonuçların durumu

Başlangıç sürümü `38bf13a`. [Gazebo deneyi ve komutları](../src/sim/kargo_sim/README.md)
kamera kararının Nav2 hızına etkisini gösteriyor. Saha güvenilirliği açık.

- İki Gazebo kaydı aynı dünyada ve benzer ışıkta alındı. Şerit konumu değişti.
  142 eğitim karesinin 125'i, 160 doğrulama karesinin 151'i benzersizdi. İki
  grupta ortak tam kopya bulunmadı. Ardışık kareler bağımsız deney sayılmaz.
- Tek sınıf kırmızı bölge. Maskeler RGB eşikleriyle, kutular bu maskelerden
  üretildi. Modelin yalnız rengi öğrenmesi mümkün. Aynı eşiklerle üretilen
  etiketlere uyum, bölgenin anlamını öğrendiğini kanıtlamaz.
- YOLOv8n doğrulama mAP50 0,719 ve duyarlılık 0,707. Küçültülmüş SegFormer
  işaret IoU değeri 0,958. Bu sürüm standart B0 değildir. Birleşik karar,
  işaret görülen 75 karenin 47'sinde pozitifti. Alan ve konum koşulları
  olduğundan bu oranı doğrudan dedektör duyarlılığı olarak raporlamayın.
- İşaretli iki konum ve işaretsiz kontrol geçti. Önceki eğim alarmı,
  derinlik gecikmesi ve başarısız koşuları da karşılaştırma raporuna katın.
  Gerçek veride bağımsız sınama ve donanım kabulü bekliyor.

## Yeniden değerlendirilecek işler

| Mevcut çalışma | Karşılaştırılacak adaylar | Ölçülecek sonuç |
|---|---|---|
| RGB eşiği, iki MLP, YOLOv8n, küçük SegFormer | Basit renk kuralı, tek model, birleşik modeller, RT-DETR, Fast-SCNN | Yanlış alarm, kaçırma, ilk algılama mesafesi, mAP50–95, sınıf IoU |
| EKF, SLAM Toolbox, AMCL | UKF, alternatif haritalama ve lokalizasyon yöntemleri | Bağımsız referansa göre konum ve yön hatası, yeniden konumlanma |
| NavFn A*, Regulated Pure Pursuit, engel katmanları | Uygun planlayıcılar, MPPI, DWB | Görev başarısı, en yakın geçiş, duruş, rota süresi, işlem yükü |
| IMU eğim ve derinlik sağlığı | Kayıt tekrarı, gerçek eğim ve ivmelenme senaryoları | Kaçan tehlike, gereksiz duruş, tepki süresi |

Adaylar araştırma listesidir. Sensör, lisans veya kaynak bütçesiyle uyumsuz
adayların elenme gerekçesini kaydedin. Model yalnız hız önerir. Geometrik
koruma, kilitli acil duruş ve hareket hakemi bağımsız kalır.

## Deney sırası ve sorumluluklar

1. **Araştırma.** Her görev için birincil yayınları, resmi uygulamayı, model
   ve veri lisanslarını inceleyin. Sürüm farklarını işaretleyin. Deneyden
   önce hipotezi, temel yöntemi, kabul ve ret ölçütlerini yazın.
2. **Veri.** Sürüş, mekân ve güne göre eğitim, doğrulama ve kapalı test
   grupları ayırın. Yakın kopyaları denetleyin. Gerçek ve sentetik sonuçları
   ayrı verin. Farklı ışık, zemin, hava, kamera açısı, kırmızı giysi ve
   yanıltıcı nesneler ekleyin. Etiketleri bağımsız örneklemle doğrulayın.
3. **Eğitim.** Büyük eğitimler için önce harici GPU kullanın. Yerel iş
   istasyonu, üniversite GPU'su, Colab, Kaggle ve kiralık GPU seçeneklerini
   bütçe, veri gizliliği ve süreye göre kıyaslayın. Jetson'da kısa uyumluluk
   deneyleri, kayıt, çıkarım ve performans ölçümü yapın. Ham kayıtları,
   anahtarları ve büyük ağırlıkları açık depoya koymayın. Sürüm, lisans,
   doğrulama özeti ve erişim yolunu kaydedin.
4. **Karşılaştırma.** Aynı bölmelerde farklı rastgele tohumlarla tekrar
   edin. Başarısız koşuları, değişkenliği ve senaryo başına sonuçları
   raporlayın. Modeli doğrulama grubuyla seçin. Kapalı test grubuyla ayar
   yapmayın. Algılama, kontrol ve görev başarısını ayrı ölçün.
5. **Jetson ve Gazebo.** Dışa aktarımdan önce ve sonra aynı girdilerde
   sonuçları karşılaştırın. Nav2 çalışırken p95 gecikme, FPS, bellek,
   sıcaklık ve güç ölçün. İşaretli ve işaretsiz rotalar, hareketli engel,
   kapalı yol, kamera ve LiDAR kaybı ile gecikme testleri yapın.
   Simülasyon ardından tezgâh ve yetkilendirilmiş kontrollü saha testi gelir.
6. **Karar.** Her eski çalışma için koru, değiştir veya ertele kararını
   gerekçelendirin. Kod, test, görev durumu ve dokümanı birlikte güncelleyin.
   Mimari kararı ADR ile kaydedin. Önceki sürüme dönüş yolunu gösterin.

## Proje sahibinin yapacakları

### Şimdi

- [ ] İlk çalışma alanını, beklenen ışık ve zemin koşullarını, öncelikli
      nesneleri ve en kritik hata türlerini tarif et.
- [ ] Kullanılabilir bilgisayarın GPU modeli ve belleğini, varsa üniversite
      GPU erişimini belirt. Harici eğitim için ücretsiz kullanım veya harcama
      üst sınırını ve veri yükleme izinlerini netleştir. Parola paylaşma.

### Veri toplamadan önce

- [ ] Kamera ve LiDAR montaj yükseklikleri, açıları, tekerlek ölçüleri ve
      araç boyutlarını doğrula. Gerçek kayıt için izinli alanları belirle.
- [ ] Örnek etiketleri incele. İnsan, plaka ve konum bilgisi içeren verinin
      saklama, anonimleştirme ve paylaşım sınırlarını belirle.

### Donanım hazır olduğunda

- [ ] Hoverboard USB-TTL ve Pixhawk bağlantılarının hazır olduğunu bildir.
      Sonraki aşamada özel kart ve dört CAN sürücüsünün veri biçimlerini,
      birimlerini ve zamanlama bilgilerini paylaş.
- [ ] Fiziksel acil duruşu ve kontrollü test alanını hazırla. Tezgâh ve
      saha denemeleri için ayrıca izin ver. Bağımsız test rotalarını ayır.

Literatür taraması, veri hazırlama araçları, eğitim betikleri, sürüm takibi,
karşılaştırmalar ve raporlar geliştirme tarafının sorumluluğundadır.
Donanımı beklerken kaynak incelemesi ve simülasyon deneyleri ilerleyebilir.

## Deney kaydı şablonu

| Alan | Kaydedilecek bilgi |
|---|---|
| Kimlik | Tarih, görev, commit, hipotez, kaynaklar ve lisans |
| Girdiler | Veri sürümü, bölme listesi, etiketleme, sensör profili |
| Üretim | Donanım, ortam sürümleri, komut, parametreler ve tohumlar |
| Sonuç | Temel yöntem, adaylar, ölçütler, tekrar sayısı, hata örnekleri |
| Karar | Kabul ölçütleri, sonuç, açık risk, geri dönüş ve sonraki adım |

## İlk okuma listesi

- [Redmon ve ark., YOLO, CVPR 2016](https://openaccess.thecvf.com/content_cvpr_2016/html/Redmon_You_Only_Look_CVPR_2016_paper.html)
  ve [Ultralytics YOLOv8 uygulama belgesi](https://docs.ultralytics.com/models/yolov8/).
  İlk makale YOLO ailesini anlatır. YOLOv8'in kendi hakemli yayını olarak kullanılmaz.
- [Xie ve ark., SegFormer](https://arxiv.org/abs/2105.15203).
- [Tobin ve ark., simülasyon çeşitlendirmesi](https://arxiv.org/abs/1703.06907).
