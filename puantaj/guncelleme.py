"""Uygulama içinden güncelleme (Ayarlar > Güncelleme).

Yeni sürümler GitHub'daki depo'nun "Releases" bölümünden gelir. Her sürümde iki dosya bulunur:
  puantaj-kod.zip         : yalnızca 'puantaj' kod klasörü (Python ve personel verisi yok)
  puantaj-kod.zip.sha256  : zip'in SHA-256 doğrulama kodu
Yayınlamak için: araclar/12-30-2026-guncelleme-yayinla.py

Güncelleme yalnızca kodu değiştirir. Ayarlar dosyası, istisnalar ve notlar bilgisayardaki
NARSOFT klasöründe durduğu için etkilenmez. Eski kod 'eski/kod-yedek-...' klasörüne taşınır;
'Önceki sürüme dön' ile tek adımda geri alınır.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from . import SURUM

DEPO = "EsmaHatunBrd/zeytursan-puantaj"
SON_SURUM_URL = f"https://api.github.com/repos/{DEPO}/releases/latest"
ZIP_ADI = "puantaj-kod.zip"
PROJE = Path(__file__).resolve().parent.parent
YEDEK_ON_EK = "kod-yedek-"
HARIC = {"__pycache__", "web.py", "arayuz.py"}
GEREKLI = ("puantaj/__init__.py", "puantaj/sunucu.py", "puantaj/motor.py", "puantaj/arayuz_dosyalari/index.html")


class GuncellemeHatasi(Exception):
    pass


def surum_demeti(s: str) -> tuple:
    """'v2026.12.30.2' -> (2026, 12, 30, 2). Karşılaştırma için."""
    return tuple(int(x) for x in re.findall(r"\d+", s or ""))


def _getir(url: str, zaman_asimi=20) -> bytes:
    istek = urllib.request.Request(url, headers={"User-Agent": "zeytursan-puantaj-guncelleme",
                                                 "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as y:
            return y.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise GuncellemeHatasi("Güncelleme sunucusunda yayınlanmış bir sürüm bulunamadı.")
        raise GuncellemeHatasi(f"Güncelleme sunucusu yanıt vermedi (HTTP {e.code}).")
    except OSError as e:
        raise GuncellemeHatasi(f"İnternete ya da GitHub'a ulaşılamadı. Bağlantıyı kontrol edin. ({e})")


def denetle(getir=_getir) -> dict:
    """GitHub'daki son sürümü okur. {'guncel': bool, 'surum', 'yeni': {...} | None}"""
    try:
        veri = json.loads(getir(SON_SURUM_URL))
    except ValueError:
        raise GuncellemeHatasi("Güncelleme bilgisi okunamadı.")
    varliklar = {a.get("name"): a.get("browser_download_url") for a in veri.get("assets", [])}
    yeni = {"surum": (veri.get("tag_name") or "").lstrip("vV"), "ad": veri.get("name") or "",
            "notlar": veri.get("body") or "", "tarih": (veri.get("published_at") or "")[:10],
            "zip_url": varliklar.get(ZIP_ADI), "sha_url": varliklar.get(ZIP_ADI + ".sha256")}
    if not yeni["surum"] or not yeni["zip_url"] or not yeni["sha_url"]:
        raise GuncellemeHatasi("Son sürümde güncelleme dosyaları eksik; yayınlayan kişiye haber verin.")
    guncel = surum_demeti(yeni["surum"]) <= surum_demeti(SURUM)
    return {"guncel": guncel, "surum": SURUM, "yeni": None if guncel else yeni}


def paket_olustur(kaynak: Path) -> bytes:
    """'puantaj' klasörünü güncelleme zip'ine çevirir (yayınlama aracı ve testler kullanır)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(kaynak).rglob("*")):
            if p.is_file() and not (HARIC & set(p.relative_to(kaynak).parts)) and p.suffix != ".pyc":
                z.write(p, "puantaj/" + p.relative_to(kaynak).as_posix())
    return tampon.getvalue()


def sha256(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def _dogrula_ve_ac(zip_veri: bytes, beklenen_sha: str, hedef: Path) -> str:
    """Hash'i ve içeriği denetler, 'hedef/puantaj' olarak açar; zip'teki sürümü döndürür."""
    beklenen = (beklenen_sha or "").split()[0].strip().lower() if beklenen_sha else ""
    if not beklenen or sha256(zip_veri) != beklenen:
        raise GuncellemeHatasi("İndirilen dosya doğrulanamadı (doğrulama kodu tutmuyor). Güncelleme yapılmadı.")
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_veri))
    except zipfile.BadZipFile:
        raise GuncellemeHatasi("İndirilen dosya bozuk. Güncelleme yapılmadı.")
    adlar = z.namelist()
    for ad in adlar:
        if not ad.startswith("puantaj/") or ".." in Path(ad).parts or ad.startswith("/") or ":" in ad:
            raise GuncellemeHatasi("Güncelleme dosyasında beklenmeyen içerik var. Güncelleme yapılmadı.")
    if any(g not in adlar for g in GEREKLI):
        raise GuncellemeHatasi("Güncelleme dosyası eksik. Güncelleme yapılmadı.")
    z.extractall(hedef)
    m = re.search(r'SURUM\s*=\s*"([^"]+)"', (hedef / "puantaj" / "__init__.py").read_text(encoding="utf-8"))
    if not m:
        raise GuncellemeHatasi("Güncelleme dosyasında sürüm bilgisi yok. Güncelleme yapılmadı.")
    return m.group(1)


def _gelistirme_mi(proje: Path) -> bool:
    return (proje / ".git").exists()


def yedekler(proje: Path = PROJE) -> list:
    """Geri dönülebilecek eski kodlar, en yenisi önce: [{'klasor', 'surum', 'tarih'}]"""
    k = proje / "eski"
    sonuc = []
    for d in sorted(k.glob(YEDEK_ON_EK + "*"), reverse=True) if k.is_dir() else []:
        init = d / "puantaj" / "__init__.py"
        if not init.is_file():
            continue
        m = re.search(r'SURUM\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8"))
        sonuc.append({"klasor": d.name, "surum": m.group(1) if m else "eski sürüm",
                      "tarih": d.name[len(YEDEK_ON_EK):len(YEDEK_ON_EK) + 10]})
    return sonuc


def _degistir(proje: Path, yeni_puantaj: Path, yedek_adi: str):
    """Mevcut 'puantaj' klasörünü eski/<yedek_adi>/ altına taşır, yenisini yerine koyar. Hata olursa geri alır."""
    eski = proje / "eski" / yedek_adi
    eski.mkdir(parents=True)
    mevcut = proje / "puantaj"
    shutil.move(str(mevcut), str(eski / "puantaj"))
    try:
        shutil.move(str(yeni_puantaj), str(mevcut))
    except Exception:
        if mevcut.exists():
            shutil.rmtree(mevcut, ignore_errors=True)
        shutil.move(str(eski / "puantaj"), str(mevcut))
        raise GuncellemeHatasi("Yeni kod yerine konamadı; eski sürüm geri yüklendi. Uygulama klasörü açık olabilir.")


def kur(zip_veri: bytes, sha_metni: str, proje: Path = PROJE) -> str:
    """Doğrulanmış zip'i kurar, eski kodu yedekler. Kurulan sürümü döndürür."""
    if _gelistirme_mi(proje):
        raise GuncellemeHatasi("Bu, geliştirme klasörü (git deposu). Güncelleme yalnızca Elif Hanım'daki gibi kurulu paketlerde yapılır.")
    with tempfile.TemporaryDirectory(dir=proje) as gecici:
        surum = _dogrula_ve_ac(zip_veri, sha_metni, Path(gecici))
        _degistir(proje, Path(gecici) / "puantaj", f"{YEDEK_ON_EK}{datetime.now():%Y-%m-%d-%H%M%S}-{SURUM}")
    return surum


def indir_ve_kur(getir=_getir, proje: Path = PROJE) -> str:
    d = denetle(getir)
    if d["guncel"]:
        raise GuncellemeHatasi("Uygulama zaten güncel.")
    y = d["yeni"]
    return kur(getir(y["zip_url"], 60), getir(y["sha_url"]).decode("utf-8", "replace"), proje)


def geri_al(proje: Path = PROJE) -> str:
    """En son yedeğe döner; şu anki kod da yedeklenir. Dönülen sürümü döndürür."""
    if _gelistirme_mi(proje):
        raise GuncellemeHatasi("Bu, geliştirme klasörü (git deposu); geri alma yapılmaz.")
    y = yedekler(proje)
    if not y:
        raise GuncellemeHatasi("Geri dönülecek eski sürüm yok.")
    kaynak = proje / "eski" / y[0]["klasor"]
    with tempfile.TemporaryDirectory(dir=proje) as gecici:
        hedef = Path(gecici) / "puantaj"
        shutil.copytree(kaynak / "puantaj", hedef)
        _degistir(proje, hedef, f"{YEDEK_ON_EK}{datetime.now():%Y-%m-%d-%H%M%S}-{SURUM}-geri-alinan")
    shutil.rmtree(kaynak, ignore_errors=True)  # dönülen yedek artık kullanımda; kopyası kalmasın
    return y[0]["surum"]


def yeniden_baslat(port: int):
    """Sunucu kapandıktan sonra uygulamayı yeni kodla, tarayıcı açmadan yeniden başlatan ayrı bir süreç başlatır."""
    pyw = str(PROJE / "Puantaj.pyw")
    kod = ("import time,socket,subprocess,os\n"
           "for _ in range(80):\n"
           f"  try: socket.create_connection(('127.0.0.1',{port}),0.3).close(); time.sleep(0.25)\n"
           "  except OSError: break\n"
           f"subprocess.Popen([{sys.executable!r}, {pyw!r}], cwd={str(PROJE)!r}, env=dict(os.environ, PUANTAJ_TARAYICI_ACMA='1'))\n")
    bayrak = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([sys.executable, "-c", kod], cwd=str(PROJE), creationflags=bayrak, close_fds=True)
