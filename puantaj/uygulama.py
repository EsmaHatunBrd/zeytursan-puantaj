"""Bilgisayara özel uygulama ayarı (hangi ayarlar dosyası kullanılıyor) ve Görev Zamanlayıcı işlemleri."""
import json
import os
import subprocess
import sys
from pathlib import Path

KLASOR = Path(os.environ.get("APPDATA", Path.home())) / "ZeytursanPuantaj"
AYAR_DOSYASI = KLASOR / "uygulama.json"
GUNLUK = KLASOR / "calisma_gunlugu.txt"
GOREV_ADI = "Zeytursan Puantaj Raporu"
PROJE = Path(__file__).resolve().parent.parent


def ayar_oku() -> dict:
    try:
        return json.loads(AYAR_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ayar_yaz(**degerler):
    KLASOR.mkdir(parents=True, exist_ok=True)
    AYAR_DOSYASI.write_text(json.dumps({**ayar_oku(), **degerler}, ensure_ascii=False, indent=2), encoding="utf-8")


def _schtasks(*argumanlar):
    # CREATE_NO_WINDOW: konsolsuz (pythonw) çalışırken ekranda siyah pencere yanıp sönmesin
    s = subprocess.run(["schtasks", *argumanlar], capture_output=True, encoding="oem", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return s.returncode == 0, (s.stdout or s.stderr or "").strip()


def gorev_kur(saat: str, ayarlar_yolu) -> tuple:
    """Her gün `saat`'te arayüzsüz rapor üreten görevi kurar/günceller -> (başarılı mı, mesaj)."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    komut = f'"{pythonw}" "{PROJE / "Puantaj.pyw"}" --ayarlar "{ayarlar_yolu}"'
    ok, mesaj = _schtasks("/Create", "/F", "/TN", GOREV_ADI, "/SC", "DAILY", "/ST", saat, "/TR", komut)
    if ok:
        ayar_yaz(gorev_saati=saat)
    return ok, mesaj


def gorev_kaldir() -> tuple:
    return _schtasks("/Delete", "/F", "/TN", GOREV_ADI)


def gorev_var_mi() -> bool:
    return _schtasks("/Query", "/TN", GOREV_ADI)[0]


def son_gunluk_satirlari(n=5) -> list:
    try:
        return GUNLUK.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
