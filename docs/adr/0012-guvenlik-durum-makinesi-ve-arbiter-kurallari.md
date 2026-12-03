# 0012 · Güvenlik durum makinesi ve `motion_arbiter` karar kuralları

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-04
- **İlgili görevler:** T-014 (etkilenen: T-018, T-019, T-050)

## Bağlam
T-003 güvenlik incelemesi (`safety-reviewer`) `kargo_safety` uygulanmadan önce kapatılması gereken
beş tasarım noktasını devretti (`tasks/backlog.yaml` T-014 notları):
- **(S2)** `state_timeout_s` değeri ve `/system/state` yayın hızı (`F-20`).
- **(S3)** ESTOP mandalının tek sahibi ve `REQUEST_RESET` yetki/koşul kuralları.
- **(S4)** `DEGRADED` modunda hangi komut kaynağının geçeceği (`docs/01` §4 ↔ `docs/05` §3 hizalaması).
- **(N1)** `SafetyState.speed_limit` varsayılanı (`0.0` = dur, `+inf` = sınırsız) ve `NaN` davranışı.
- **(N2)** Açısal hızın doğrusal hız sınırıyla orantılı sınırlandırılması ve `SpeedLimitRequest` tabanı.

## Karar
1. **Durum zaman aşımı (`S2`, `F-20`):** `safety.state_timeout_s` profil parametresi eklenir
   (`dev_proto_v0`: `1.5 s`, doğrulama politikası `[0.5, 2.0] s`). `system_state_node` her geçişte
   anında ve ek olarak `2 Hz` (`contracts/topics.yaml` nominal hızı) periyodik yayın yapar;
   sözleşme değişmez. `motion_arbiter`, `SystemState` veya `SafetyState` hiç alınmadıysa,
   `stamp == 0`, gelecekte (`F-16`) veya yaşı `> state_timeout_s` ise sıfır hız üretir.
2. **Tek ESTOP mandal sahibi (`S3`):** `MODE_ESTOP` mandalının tek sahibi `system_state`'tir.
   `health_monitor` ham neden (ör. `estop_hw`, eğim) sürdükçe `LEVEL_ESTOP` yayınlar, neden kalkınca
   normal seviyeye döner; `system_state` ise açık operatör `REQUEST_RESET` gelene kadar `MODE_ESTOP`
   (veya `MODE_FAULT`) içinde kalır. `REQUEST_RESET` yalnızca ham nedenler kalktığında ve `requester`
   boş veya `kargo_mission` olmadığında kabul edilir ve her zaman `MODE_IDLE`'a geçer.
3. **`DEGRADED` kaynak seçimi (`S4`):**
   - `MODE_MANUAL` → yalnızca `/cmd_vel/teleop` (teleop hız sınırı altında). Kritik olmayan arıza
     (`LEVEL_SLOW`) sırasında `MANUAL` modu bozulmaz, hız sınırı `min(...)` ile düşürülür.
   - `MODE_AUTONOMOUS` → `/cmd_vel/mission` > `/cmd_vel/nav` (teleop geçmez).
   - `MODE_DEGRADED` → yalnızca `/cmd_vel/mission` > `/cmd_vel/nav` (teleop asla geçmez),
     `degraded_max_linear_mps` sınırı altında.
   - Diğer tüm modlar (`BOOT`, `IDLE`, `FAULT`, `ESTOP` ve `7..255` tanınmayan değerler) → sıfır.
4. **Sınır birleştirme ve açısal hız (`N1`, `N2`):**
   - `SafetyState.level ∉ {OK, SLOW}` veya `isnan(speed_limit)` veya `speed_limit < 0` veya
     `LEVEL_SLOW` içinde `!isfinite(speed_limit)` → dur (`0.0`). `health_monitor` v0 `OK` iken
     `speed_limit = +inf` yazar.
   - `safety.speed_limit_floor_mps` profil parametresi eklenir (`dev_proto_v0`: `0.15 m/s`,
     politika `[0.05, 0.5] m/s`, `<= degraded_max_linear_mps`). Geçerli `SpeedLimitRequest` asla
     bu tabanın altına düşürülmez (`NaN`/negatif değer taban sayılır; `validity <= 0`, `stamp == 0`,
     gelecek damga veya boş `source` atılır ve sayılır).
   - Etkili açısal hız sınırı: `w_cap = max_angular_rps * (v_cap / max_linear_mps)`. Dururken
     (`v_cap == 0`) yerinde dönüş de engellenir.
5. **Acil durdurma ve sıcak yol (`N6`):** `MODE_ESTOP` veya `LEVEL_ESTOP` durumunda çıkış rampa
   beklemeden anında sıfırlanır; normal durmada `max_linear_decel_mps2` fren rampası uygulanır.
   Callback ve kontrol döngüsünde dinamik bellek tahsisi yoktur; `/platform/cmd_vel` her çevrimde
   arbiter'ın kendi `now()` zaman damgasıyla yayınlanır.

## Gerekçe
- `kargo_interfaces` mesaj ve servis dosyaları değişmeden tüm güvenlik inceleme bulguları kapanır.
- İzin listesi (`allow-list`) yaklaşımı `0..255` aralığındaki herhangi bir bozuk/tanımsız enum
  değerinin aracı hareket ettirmesini imkânsız kılar.
- `DEGRADED`'da teleop'u kapalı tutmak, operatör açıkça `MANUAL` istemeden iki otorite ekseninin
  birbirine karışmasını önler.

## Değerlendirilen alternatifler
1. **`SystemState`'e ayrı `bool degraded` alanı eklemek (`S4` seçenek a)** — `SystemState.msg`
   sözleşmesini ve tüm tüketicileri değiştirir; mevcut `MODE_DEGRADED` ile gereksiz karmaşıklık.
2. **Ayrı `/system/reset` servisi açmak (`S3`)** — MVP için `SetSystemMode(REQUEST_RESET)` yeterli;
   ileride ağ/yetkilendirme katmanı (`kargo_connectivity`, P8) eklenirse ayrı servisle genişletilebilir.

## Sonuçlar
- **Kazandıklarımız:** `docs/01`, `docs/05`, `kargo_config` ve `kargo_safety` arasında birebir
  tutarlılık; tüm kenar durumları saf C++ birim testleriyle doğrulanır.
- **Kaybettiklerimiz / riskler:** `requester` alanı istemcinin beyanıdır (kriptografik kimlik değil);
  yerel DDS (`ADR-0006`) ve salt-okunur Foxglove (`ADR-0009`) ile korunur.
- **Etkilenen dosyalar/paketler:** `docs/01_mimari.md`, `docs/05_guvenlik.md`,
  `src/bringup/kargo_config`, `src/safety/kargo_safety`.

## Geri dönüş maliyeti
Düşük — kurallar saf C++ `ArbiterCore` ve `SystemStateMachine` sınıflarında izoledir.
