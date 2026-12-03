---
name: task
description: >-
  Backlog'daki bir KARGO görevini (T-xxx veya sıradaki görev) baştan sona yürütür:
  okur, bağımlılıkları kontrol eder, plan sunar, uygular, Jetson'da test eder,
  backlog'u günceller ve öğrenme notu yazar. Kullanıcı "T-011'i yapalım",
  "task next" veya "sıradaki görev" dediğinde kullan.
---

# Görev Yürütme

## 0. Görevi seç
- Kullanıcı `next` dediyse veya görev numarası belirtmediyse: `tasks/backlog.yaml` içinde `status: todo` olan, tüm `depends_on` görevleri `done` olan ve en düşük fazdaki ilk görevi öner; kullanıcıya onaylat.
- Belirli bir `T-xxx` verildiyse `tasks/backlog.yaml` içinde bul. Bulamazsan benzer id'leri listele ve dur.

## 1. Bağlamı yükle
- Görevin `read_first` listesindeki her dosyayı oku. İlgili `contracts/*.yaml` girişlerini oku.
- `hardware` alanı `none` değilse: kullanıcıya hangi donanımın hazır olması gerektiğini söyle.
- `depends_on` görevlerinden biri `done` değilse **dur**, durumu raporla, alternatif öner.

## 2. Plan
Türkçe, 5–10 maddelik plan sun:
- Oluşturulacak/değişecek dosyalar
- Her kabul kriterini (`acceptance`) nasıl kapatacağın (test adı veya doğrulama adımı)
- Riskler / `TBD` değerler / kullanıcıdan ihtiyaç duyulan bilgi
Kullanıcı onay vermeden kod yazma (çok küçük, tek dosyalık görevler hariç).

## 3. Uygula
- Jetson üzerinde dal aç: `ssh jetson "cd /home/mefe/kargo && git checkout -b task/<T-xxx>-<kisa-ad>"`
- Önce testleri/arayüzü, sonra implementasyonu yaz (`/home/mefe/kargo` SSHFS üzerinden düzenle). Küçük commit'ler (Conventional Commits, İngilizce).
- Kök `AGENTS.md` §3 değişmezlerini ve ilgili alt dizin `AGENTS.md` kurallarını uygula.
- Donanım adımı gerekiyorsa `bench-test` becerisiyle prosedür üret ve kullanıcıdan çıktı iste.

## 4. Doğrula (Jetson üzerinde SSH ile)
```bash
ssh jetson "cd /home/mefe/kargo && source tools/env.sh && colcon build --symlink-install --packages-up-to <paketler>"
ssh jetson "cd /home/mefe/kargo && source tools/env.sh && colcon test --packages-select <paketler> && colcon test-result --verbose"
```
- Her `acceptance` maddesini tek tek işaretle: ✅ test adı / ✅ doğrulama çıktısı / ❌ neden.
- Hareket/güvenlik koduna dokunduysan `safety-review` becerisini, topic/param/profil eklediysen `contract-check` becerisini çalıştır.

## 5. Kapat
- `tasks/backlog.yaml`: `status` → `done` (veya `review`/`blocked`), `notes` alanına önemli bulgular, ölçülen değerler, açık kalanlar.
- Yeni `TBD`/açık soru çıktıysa `docs/02_donanim.md` §Açık Sorular'a ekle.
- Mimari karar verdiysen `adr` becerisini çalıştır.
- Kullanıcıya özet: ne yapıldı, nasıl test edildi, sıradaki görev önerisi.
- **"Ne öğrendik?"** bölümü (5–10 satır, 1 alıştırma) yaz ve `docs/learning/gunluk.md`'ye ekle.
