---
name: explain
description: Sistemin bir parçasını veya bir robotik/ROS 2 kavramını kullanıcının öğrenmesi için açıklar — gömülü sistem benzetmeleriyle, projedeki gerçek dosyalara referansla ve küçük bir alıştırmayla. Kullanıcı "bunu anlat", "nasıl çalışıyor", "neden böyle" dediğinde kullan.
argument-hint: "<konu> (ör. TF, motion_arbiter, AMCL, QoS, ros2_control)"
---

# Açıkla: $ARGUMENTS

Kullanıcı gömülü sistemlerde güçlü (STM32, RTOS, CAN, FOC/PID); ROS 2 / robotik algoritmalarda yeni.

## Yapı (Türkçe, sade)
1. **Tek cümlelik özet** — bu şey ne işe yarar?
2. **Gömülü benzetme** — bildiği bir şeye bağla (ör. TF ağacı ≈ koordinat dönüşüm zinciri,
   ros2_control ≈ HAL + kontrol döngüsü task'ı, QoS BEST_EFFORT ≈ taşan FIFO'da eskiyi at).
   Benzetmenin nerede **bozulduğunu** da söyle.
3. **Bizim sistemde nerede?** — ilgili dosyalar (yol + kısa açıklama), topic'ler, parametreler.
4. **Nasıl çalışıyor?** — veri akışı adım adım; gerekiyorsa küçük bir ASCII/Mermaid şema.
5. **Matematik (istenirse)** — sezgisel önce, formül sonra (ör. EKF: tahmin → düzeltme).
6. **Sık hatalar** — bu konuda insanların düştüğü 2–3 tuzak.
7. **Alıştırma** — çalıştırabileceği 1 komut veya değiştirebileceği 1 parametre + beklenen gözlem.
8. **Daha fazlası** — resmi doküman adı (ROS 2 Jazzy docs, docs.nav2.org, control.ros.org ...).

Uzunluk: konunun gerektirdiği kadar, gereksiz tekrar yok. Kod sadece açıklamaya hizmet ediyorsa.
