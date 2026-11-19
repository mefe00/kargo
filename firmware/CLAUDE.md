# firmware — Mikrodenetleyici firmware'leri

Bu dizin colcon tarafından derlenmez (`COLCON_IGNORE`).

## Bugün
- `hoverboard_foc/` — iki hoverboard kartındaki **IKA Tank v7** firmware'i (EFeru FOC tabanlı,
  kullanıcının değiştirdiği sürüm). Önce `hoverboard_foc/README.md`'yi oku: ayarlar, v8 önerileri ve
  bu klasöre özel kurallar orada. Protokol: `docs/hardware/hoverboard_protokol.md`.
  **Kural:** Firmware'i sen yüklemezsin; değişiklik yalnızca kullanıcı onayıyla ve yeni sürüm
  klasöründe yapılır (v7 değiştirilmez).

## Planlanan içerik (P8)
- `ecu_lite/` — geçiş aşaması: hazır bir Nucleo kartı ile "ECU taklidi" (keypad, kilit, kapak sensörü,
  E-stop algılama, heartbeat watchdog) → USB-CDC üzerinden `kargo_link` protokolü. (T-081)
- `ecu_main/` — özel ECU PCB'sindeki ana MCU (STM32H7 veya STM32N6 serisi; karar açık).
- Motor sürücüleri: kullanıcının kendi BLDC sürücü projesi (STM32G431 + CAN-FD). Bu repoda yalnızca
  CAN-FD protokol tanımı ve ROS tarafı entegrasyonu bulunur; sürücü firmware'i kendi reposunda kalır.

## Kurallar (firmware dizinine kod geldiğinde)
- Kullanıcının akışı: **STM32CubeMX ile proje üretimi → CMake + GCC (STM32CubeCLT) → VS Code + Cortex-Debug.**
  CubeIDE projesi önerme. CubeMX'in ürettiği dosyalarda `USER CODE BEGIN/END` blokları dışına yazma.
- MCU üzerinde ROS/micro-ROS **yok** (ADR-0008): Jetson ile iletişim `protocol/kargo_link` şemasından
  üretilen C başlıkları ile yapılır. Şema tek kaynaktır; elle çerçeve yapısı yazma.
- Bağımsız watchdog (IWDG) zorunlu. Jetson heartbeat'i `heartbeat_timeout_ms` içinde gelmezse
  MCU motor komutunu sıfırlar ve güvenli duruma geçer — Jetson'dan bağımsız.
- Kesme (ISR) içinde iş yapma: bayrak/kuyruk + ana döngü veya RTOS task.
- Her protokol mesajı için host tarafında golden vector testi bulunur (aynı vektörler iki tarafta).
