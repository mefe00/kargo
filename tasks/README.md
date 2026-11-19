# Görevler

`backlog.yaml` projedeki **tüm** işin tek doğru kaynağıdır. İnsan özeti: `docs/08_yol_haritasi.md`.

## Kullanım
- Claude Code: `/task next` (sıradaki uygun görevi önerir) veya `/task T-011`.
- Görev bitince Claude Code `status` ve `notes` alanlarını günceller.

## Alanlar

| Alan | Anlam |
|---|---|
| `id` | `T-xyz` — x faz numarası (T-0xx: P0, T-01x: P1 …) |
| `title` | Kısa başlık |
| `phase` | P0–P8 |
| `status` | `todo` · `in_progress` · `review` · `blocked` · `done` · `future` |
| `depends_on` | Önce bitmesi gereken görevler |
| `hardware` | `none` (laptop) · `jetson` · `bench` (araç takozda) · `vehicle` (zeminde) |
| `read_first` | Başlamadan okunacak dosyalar |
| `goal` | Ne ve neden |
| `deliverables` | Üretilecek dosyalar/bileşenler |
| `acceptance` | Ölçülebilir kabul kriterleri — her biri bir testle veya kayıtlı doğrulamayla kapanır |
| `tests` | Hangi test seviyesi/dosyası (docs/06) |
| `learn` | Bu görevde öğrenilecek kavramlar |
| `notes` | Uygulama sırasında bulgular, ölçümler, kararlar |

## Kurallar
- Yeni görev eklerken: sıradaki boş id, ölçülebilir kabul kriteri, doğru `depends_on`.
- Bir görev çok büyürse alt görevlere bölünür (`T-011a`, `T-011b`) — orijinal görev bunlara bağımlı olur.
- `blocked` ise `notes`'a neyin beklendiği yazılır (donanım, karar, bilgi).
