# Öğrenme Günlüğü

Her görevin sonunda Claude Code buraya kısa bir "Ne öğrendik?" notu ekler (en yeni üstte).

Şablon:

```
## YYYY-MM-DD · T-xxx — <görev başlığı>
- Kavram: ...
- Neden bu yol: ... (alternatif: ...)
- Alıştırma: `komut` → beklenen gözlem
```

---

## 2026-11-19 · T-001 — Repo ve colcon çalışma alanı iskeleti
- Kavram: **colcon** bir derleme orkestratörüdür (make'i çağıran üst seviye bir "build script" gibi);
  `src/` altında `package.xml` olan her dizini paket sayar, bağımlılık sırasına göre derler.
  `firmware/COLCON_IGNORE` bu yüzden var: STM32 kodu colcon'un işi değil.
- Kavram: **ament_cmake** (C++/IDL, CMakeLists.txt) ve **ament_python** (setup.py) iki derleme türüdür.
  `package.xml` bağımlılık türleri: `buildtool_depend` (derleme aracı), `build_depend`/`exec_depend`
  (derleme/çalışma zamanı), `test_depend` (yalnızca test). Gömülü benzetme: linker'a giden kütüphane
  ile flash'a giden dosya arasındaki fark.
- Kavram: **ament_lint_auto** `test_depend`'deki linter'ları bulup otomatik test olarak ekler; lint de
  bir test olduğu için `colcon test` kırmızıysa kod "bitti" sayılmaz.
- Neden bu yol: Laptopta ROS yok → derleme geçici bir Jazzy Docker konteynerinde yapıldı (alternatif:
  önce T-002 devcontainer'ı; ama T-002, T-001'e bağımlı). Python için iki linter var (geliştiricide ruff,
  colcon test'te ament_flake8); bir prob dosyasıyla ikisinin çakıştığı yer (import sırası) bulunup düzeltildi.
- Alıştırma: `src/bringup/kargo_config/kargo_config/__init__.py` sonuna `x = "a"` ekle ve
  `.venv/bin/pre-commit run --all-files` çalıştır → ruff çift tırnağı tek tırnağa çevirir; sonra satırı sil.
