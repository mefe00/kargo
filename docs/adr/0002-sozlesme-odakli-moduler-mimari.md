# 0002 · Sözleşme odaklı, profil ile birleştirilen modüler mimari

- **Durum:** Kabul edildi
- **Tarih:** 2026-11-19
- **İlgili görevler:** T-003, T-005, T-019

## Bağlam
Donanım sürekli değişecek: hoverboard kartları → kendi CAN-FD sürücüleri; Orin Nano → Orin NX;
lidar ve/veya kamera kararı açık; MCU'lu özel ECU gelecek. Kullanıcı mimarinin baştan
yazılmamasını, "parça takıp sökerek" büyümesini istiyor. Ayrıca sistemi başka insanlara ve AI
ajanlarına kolay anlatabilmek istiyor.

## Karar
1. Düğümler arasındaki tüm dış arayüzler `contracts/` altında makinece okunur YAML olarak tanımlanır
   (topic, tip, QoS, frame, üretici/tüketici). Düğümler birbirini değil sözleşmeyi tanır.
2. Donanım bağımlılıkları iki tür eklenti noktasıyla soyutlanır: düğüm seviyesi (sözleşme topic'i
   üreten herhangi bir düğüm) ve sınıf seviyesi (pluginlib / ros2_control).
3. Bir aracın hangi eklentilerle çalışacağını **araç profili** (YAML) belirler; çalışma alanını
   **saha dosyası**, yapılacak işi **mod** belirler. `kargo_bringup` bu üçünü birleştirir.

## Gerekçe
- Değişim noktaları önceden belli: sensör sürücüsü, motor arayüzü, hesaplama backend'i. Bunları
  arayüz arkasına almak değişimi yerel tutar.
- Makinece okunur sözleşme, otomatik test (`contract_test`) ve AI ajanlarının denetimi
  (`contract-checker`) için temel sağlar.
- Profil dosyası, "bu araçta ne var?" sorusunu tek yerde cevaplar → insanlara anlatmak kolaylaşır.

## Değerlendirilen alternatifler
1. **Doğrudan ROS varsayılanlarıyla (her düğüm kendi topic adıyla) ilerlemek** — hızlı başlar ama
  her donanım değişimi tüketicilerde değişiklik ister; büyüdükçe "spagetti remap" olur.
2. **Her donanım için ayrı launch dalı (if/else launch)** — profil fikrine benzer ama kuralsız;
  doğrulama yok, hatalar çalışma anında çıkar.

## Sonuçlar
- Başta biraz daha fazla iş (sözleşme yazımı, profil yükleyici, doğrulayıcı).
- Sözleşme değişiklikleri ADR ister → disiplin gerektirir.
- Kazanç: yeni donanım = yeni eklenti + profil satırı; tüketiciler değişmez.

## Geri dönüş maliyeti
Düşük — sözleşmeler sadece isim ve kural; istenirse sıradan ROS remap'lerine geri dönülebilir.
