"""Bilgisayara özel uygulama ayarı (hangi ayarlar dosyası kullanılıyor) ve Görev Zamanlayıcı işlemleri.

Taşınabilir (flash) kullanım: uygulama klasöründe TASINABILIR dosyası varsa ayar ve çalışma günlüğü
bilgisayarın %APPDATA% klasörüne değil, uygulamanın yanındaki 'veri' klasörüne yazılır. Ayarlar bilgisayar
adına göre ayrı tutulur; flash farklı bilgisayarlarda kullanıldığında her biri kendi klasörünü hatırlar.
Personel verisi flash'a yazılmaz (ayarlar dosyası ve Excel'ler bilgisayarda kalır).
"""
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent
TASINABILIR = (PROJE / "TASINABILIR").exists()
KLASOR = PROJE / "veri" if TASINABILIR else Path(os.environ.get("APPDATA", Path.home())) / "ZeytursanPuantaj"
AYAR_DOSYASI = KLASOR / "uygulama.json"
GUNLUK = KLASOR / "calisma_gunlugu.txt"
GOREV_ADI = "Zeytursan Puantaj Raporu"
BILGISAYAR = os.environ.get("COMPUTERNAME") or socket.gethostname() or "bilgisayar"


def _ham() -> dict:
    try:
        return json.loads(AYAR_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ayar_oku() -> dict:
    ham = _ham()
    return ham.get("bilgisayarlar", {}).get(BILGISAYAR, {}) if TASINABILIR else ham


def ayar_yaz(**degerler):
    KLASOR.mkdir(parents=True, exist_ok=True)
    ham = _ham()
    if TASINABILIR:
        b = ham.setdefault("bilgisayarlar", {})
        b[BILGISAYAR] = {**b.get(BILGISAYAR, {}), **degerler}
    else:
        ham = {**ham, **degerler}
    gecici = AYAR_DOSYASI.with_name(f"uygulama.{os.getpid()}.tmp")  # flash çekilirse yarım dosya kalmasın
    gecici.write_text(json.dumps(ham, ensure_ascii=False, indent=2), encoding="utf-8")
    gecici.replace(AYAR_DOSYASI)


def _schtasks(*argumanlar):
    # CREATE_NO_WINDOW: konsolsuz (pythonw) çalışırken ekranda siyah pencere yanıp sönmesin
    s = subprocess.run(["schtasks", *argumanlar], capture_output=True, encoding="oem", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return s.returncode == 0, (s.stdout or s.stderr or "").strip()


TASINABILIR_GOREV = ("Flash'tan (taşınabilir) çalışırken otomatik görev kurulamaz: flash çıkarıldığında veya "
                     "sürücü harfi değiştiğinde görev çalışmaz. Otomatik rapor için uygulamayı bilgisayara kurun.")


def gorev_kur(saat: str, ayarlar_yolu) -> tuple:
    """Her gün `saat`'te arayüzsüz rapor üreten görevi kurar/günceller -> (başarılı mı, mesaj)."""
    if TASINABILIR:
        return False, TASINABILIR_GOREV
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    komut = f'"{pythonw}" "{PROJE / "Puantaj.pyw"}" --ayarlar "{ayarlar_yolu}"'
    ok, mesaj = _schtasks("/Create", "/F", "/TN", GOREV_ADI, "/SC", "DAILY", "/ST", saat, "/TR", komut)
    if ok:
        ayar_yaz(gorev_saati=saat)
    return ok, mesaj


def gorev_kaldir() -> tuple:
    return _schtasks("/Delete", "/F", "/TN", GOREV_ADI)


def gorev_var_mi() -> bool:
    if TASINABILIR:
        return False
    return _schtasks("/Query", "/TN", GOREV_ADI)[0]


def son_gunluk_satirlari(n=5) -> list:
    try:
        return GUNLUK.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
