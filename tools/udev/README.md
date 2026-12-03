# KARGO udev Kuralları (`tools/udev/`)

Profil dosyaları hiçbir zaman `/dev/ttyUSB0` gibi takılma sırasına göre değişen port adları
kullanmaz; tüm seri cihazlar `/dev/kargo/<ad>` altından açılır (`CLAUDE.md` §3.2).

## Kurulum ve Kontrol

```bash
tools/udev/install.sh --inspect     # Takılı seri/RealSense cihazlarının VID/PID/serial/ID_PATH listesi
tools/udev/install.sh --check       # Kural ve /dev/kargo/* durumunu kontrol et (root gerekmez)
sudo tools/udev/install.sh          # 99-kargo.rules kur, udev kurallarını yenile ve tetikle
```

## Yeni Cihaz veya Port Değişikliğinde `udevadm info`

1. Cihazı bağla ve kısa özet için `tools/udev/install.sh --inspect` çalıştır.
2. Ham `udevadm` özellikleri gerekiyorsa:
   ```bash
   udevadm info -q property -n /dev/ttyUSB0 | grep -E 'ID_VENDOR_ID|ID_MODEL_ID|ID_SERIAL_SHORT|ID_PATH'
   ```
3. **Eşleştirme kuralı:**
   - Adaptörün benzersiz bir seri numarası varsa (`0001` veya boş değilse) `ENV{ID_SERIAL_SHORT}=="<SERI>"` ile eşleştir.
   - CP2102 (`10c4:ea60`, `serial=0001`) veya CH340 gibi benzersiz seri numarası olmayan adaptörlerde fiziksel USB port yolu (`ENV{ID_PATH}=="..."`) kullanılır — kabloyu hep aynı porta tak.
   - Her seri kurala `ENV{ID_MM_DEVICE_IGNORE}="1"` eklenir ki `ModemManager` açılışta porta `AT` komutu göndermesin.
4. `tools/udev/99-kargo.rules` dosyasını güncelleyip `sudo tools/udev/install.sh` çalıştır.
