# 08 · Yol Haritası

> **Model ve algoritma çalışmaları (T-065–T-068).** Yeni seçimlerden ve eski
> çalışmaların güncellenmesinden önce [araştırma planını ve proje sahibinin
> kontrol listesini](10_model_algoritma_arastirma.md) okuyun. Kaynakları, temel yöntemle
> karşılaştırmayı ve bağımsız test sonuçlarını kaydedin. Büyük eğitimler için
> harici GPU, araç üzerinde çıkarım ve ölçüm için Jetson önceliklidir.

Görevlerin tamamı ve ayrıntıları: `tasks/backlog.yaml`. Bu dosya insan için özet.

```
P0 Temel ──► P1 Platform ──► P3 Lokalizasyon ──► P4 Navigasyon ──► P5 Görev MVP ──► P7 Sağlamlaştırma ──► MVP DEMO
   │            │  ▲                                  ▲                ▲
   └──► P2 Sim ─┴──┘──────────────────────────────────┘────────────────┘
                              P6 Algılama/GPU (P4'ten sonra paralel)
                                                                        P8 Gelecek: ECU, dış mekân, QR, backend
```

| Faz | Amaç | Çıkış kriteri (kilometre taşı) | Donanım |
|---|---|---|---|
| **P0 Temel** | Repo, geliştirme ortamı, çekirdek paketler, profil sistemi, URDF, CI | M0: Jetson'da ve CI'da `colcon build && colcon test` yeşil; URDF Foxglove'da görünür; profil doğrulayıcı hatalı profili reddeder | Yok |
| **P1 Platform** | Motorlar, sensörler, güvenlik v0, teleop | M1: Araç teleop ile sürülür; arbiter ve firmware timeout testleri geçer; lidar+derinlik+IMU sözleşme topic'lerinde | Jetson + araç |
| **P2 Simülasyon** | Dijital ikiz | M2: `profile:=sim` ile aynı launch çalışır, teleop ile sürülür | Yok |
| **P3 Lokalizasyon** | EKF, haritalama, kayıtlı haritada konumlanma | M3: Laboratuvar haritası çıkarıldı; araç haritada ±10 cm / ±5° içinde konumlanıyor | Araç |
| **P4 Navigasyon** | Nav2, collision monitor, istasyonlar | M4: Gerçek araç 10 A→B denemesinin ≥ 9'unu müdahalesiz tamamlar, engelden kaçınır | Araç |
| **P5 Görev MVP** | Hazne, PIN, teslimat FSM, operatör arayüzü | M5: Sim'de tam teslimat testi otomatik geçer; gerçek araçta tam döngü çalışır | Araç |
| **P6 Algılama/GPU** | Derinlik optimizasyonu, TensorRT tespit, performans bütçeleri | M6: Tespit 10+ Hz asenkron; bütçeler içinde; kişi yakınında yavaşlama | Jetson |
| **P7 Sağlamlaştırma** | Kara kutu, failsafe test seti, otomatik başlatma | **MVP DEMO**: `docs/00_vizyon_ve_senaryo.md` §6 kriteri (10 teslimatta ≥ 9 başarı) | Araç |
| **P8 Gelecek** | `kargo_link`, ECU-lite, CAN-FD motorlar, RTK GNSS, dış mekân, QR, backend, ekran, Orin NX | Ayrı planlanacak | Yeni donanım |

## Kritik yol ve paralellik

- Kritik yol: T-001 → T-003/T-004/T-005 → T-006 → T-010a → T-010 → T-011 → T-014 → T-012 → T-016 → T-030 → T-031 → T-032 → T-040 → T-041 → T-044 → T-050 → T-051 → T-054.
- Donanım beklerken yapılabilecekler: P2 (sim), T-007 (CI), T-043 (istasyon modeli), T-051 (FSM
  mantığı ve testleri — donanımsız yazılabilir).
- P6 navigasyon çalıştıktan sonra başlar; "önce çalıştır, sonra hızlandır."

## Önerilen ilk hafta

1. T-001, T-002 (ortam): T-002a Jetson kurulumu, T-002b laptopta yalnızca Foxglove (ADR-0009).
2. Paralelde tezgahta: T-010a (v7'yi derle ve iki karta yükle) → T-010 (v7 protokolünü Python script ile doğrula).
3. T-003, T-004, T-005 — çekirdek.
4. E-stop ve kapak sensörü kararlarını ver (`docs/02_donanim.md` §2).
