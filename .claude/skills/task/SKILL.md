---
name: task
description: Backlog'daki bir görevi (T-xxx) baştan sona yürütür — okur, bağımlılıkları kontrol eder, plan sunar, uygular, test eder, backlog'u günceller ve öğrenme notu yazar. Kullanıcı "/task T-011", "T-011'i yapalım" veya "sıradaki görev" dediğinde kullan.
argument-hint: "T-xxx | next"
---

# Görev yürütme: $ARGUMENTS

## 0. Görevi seç
- Argüman `next` ise veya boşsa: `tasks/backlog.yaml` içinde `status: todo` olan, tüm `depends_on`
  görevleri `done` olan ve en düşük fazdaki ilk görevi öner; kullanıcıya onaylat.
- Aksi hâlde `id: $ARGUMENTS` olan görevi bul. Bulamazsan benzer id'leri listele ve dur.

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
- Branch: `git checkout -b task/$ARGUMENTS-<kisa-ad>`
- Önce testleri/arayüzü, sonra implementasyonu yaz. Küçük commit'ler (Conventional Commits).
- Kök `CLAUDE.md` §3 değişmezlerini ve ilgili alt dizin `CLAUDE.md` kurallarını uygula.
- Donanım adımı gerekiyorsa `/bench-test` ile prosedür üret ve kullanıcıdan çıktı iste.

## 4. Doğrula
```bash
colcon build --symlink-install --packages-up-to <paketler>
colcon test --packages-select <paketler>
colcon test-result --verbose
```
- Her `acceptance` maddesini tek tek işaretle: ✅ test adı / ✅ doğrulama çıktısı / ❌ neden.
- Hareket/güvenlik koduna dokunduysan `safety-reviewer` alt ajanını, topic/param eklediysen
  `contract-checker` alt ajanını çalıştır.

## 5. Kapat
- `tasks/backlog.yaml`: `status` → `done` (veya `review`/`blocked`), `notes` alanına önemli bulgular,
  ölçülen değerler, açık kalanlar.
- Yeni `TBD`/açık soru çıktıysa `docs/02_donanim.md` §Açık Sorular'a ekle.
- Mimari karar verdiysen `/adr` çalıştır.
- Kullanıcıya özet: ne yapıldı, nasıl test edildi, sıradaki görev önerisi.
- **"Ne öğrendik?"** bölümü (5–10 satır, 1 alıştırma) yaz ve `docs/learning/gunluk.md`'ye ekle.
