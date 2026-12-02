"""Flash'tan çalışan (taşınabilir) uygulama paketi üretir. Gittiği bilgisayarda Python kurulu olması gerekmez.

  python araclar/12-01-2026-tasinabilir-paket-olustur.py [hedef klasör]

Varsayılan hedef: proje klasöründe AA-GG-YYYY-tasinabilir-puantaj. Hedef zaten varsa hiçbir şeye dokunmadan durur.
Python ve gerekli paketler bu bilgisayardaki Python kurulumundan kopyalanır (internet gerekmez).
Pakete personel verisi KONMAZ: yalnızca kod, Python ve boş bir 'veri' klasörü (bilgisayar başına klasör ayarı).
Oluşan klasörün tamamı flash'a kopyalanır; 'Puantaj Baslat.bat' çift tıklanarak açılır.
"""
import shutil
import sys
from datetime import date
from importlib import metadata
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent
PYTHON = Path(sys.base_prefix)
PAKETLER = ["pandas", "numpy", "python-dateutil", "pytz", "tzdata", "six", "openpyxl", "et-xmlfile", "xlrd", "pillow"]  # pillow: Excel raporundaki logo
# Uygulamanın kullanmadığı standart kütüphane bölümleri (boyutu küçültür)
LIB_HARIC = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data"}
DLL_HARIC = ("_tkinter", "tcl", "tk")

BASLAT = r"""@echo off
chcp 65001 >nul
rem Zeytursan Puantaj - flash'tan calistirir. Bilgisayarda Python kurulu olmasi gerekmez.
start "" "%~dp0python\pythonw.exe" -I "%~dp0Puantaj.pyw"
"""

OKU = """ZEYTURSAN PUANTAJ - TAŞINABİLİR (FLASH) SÜRÜM
==============================================

AÇMAK
  "Puantaj Baslat.bat" dosyasına çift tıklayın. Tarayıcıda uygulama açılır (http://127.0.0.1:8765).
  Bilgisayarda Python kurulu olması gerekmez. PDF için Microsoft Edge kullanılır (Windows'ta hazır gelir).

İLK AÇILIŞ (her bilgisayarda bir kez)
  Uygulama o bilgisayardaki NARSOFT- PUANTAJ klasöründeki Puantaj_Ayarlar.xlsx dosyasını sorar.
  Seçilen klasör bu flash'ta, bilgisayar adına göre hatırlanır; başka bilgisayarda kendi klasörü sorulur.

KİŞİSEL VERİ
  Personel Excel'leri ve raporlar bilgisayardaki klasörde kalır; flash'a yazılmaz.
  Flash'ta yalnızca uygulama ve 'veri' klasöründe hangi bilgisayarda hangi klasörün kullanıldığı bilgisi durur.

KAPATMAK
  Uygulamadaki "Kapat" düğmesini kullanın, sonra flash'ı "Güvenli kaldır" ile çıkarın.

BİLİNMESİ GEREKENLER
  - Flash'tan çalışırken her gün otomatik rapor görevi kurulamaz (flash çıkarılınca çalışmaz).
  - Aynı bilgisayarda uygulamanın kurulu sürümü zaten açıksa, açık olan sürümün sayfası gösterilir.
  - Bazı şirket bilgisayarlarında güvenlik politikası flash'tan program çalıştırmayı engelleyebilir; bu durumda BT'ye başvurun.
"""


def _kopyala(kaynak: Path, hedef: Path):
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(kaynak, hedef)


def python_kopyala(hedef: Path):
    for ad in ("python.exe", "pythonw.exe", "python3.dll", f"python{sys.version_info.major}{sys.version_info.minor}.dll",
               "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        if (PYTHON / ad).exists():
            _kopyala(PYTHON / ad, hedef / ad)
    for p in (PYTHON / "DLLs").iterdir():
        if p.is_file() and not p.name.lower().startswith(DLL_HARIC):
            _kopyala(p, hedef / "DLLs" / p.name)
    lib = PYTHON / "Lib"
    for p in lib.iterdir():
        if p.name in LIB_HARIC:
            continue
        if p.is_dir():
            shutil.copytree(p, hedef / "Lib" / p.name, ignore=shutil.ignore_patterns("__pycache__", "test", "tests"))
        else:
            _kopyala(p, hedef / "Lib" / p.name)
    site = hedef / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    for paket in PAKETLER:
        dagitim = metadata.distribution(paket)
        kok = Path(dagitim.locate_file(""))
        for f in dagitim.files or []:
            k = kok / f
            if "__pycache__" in f.parts or "tests" in f.parts or ".." in f.parts or not k.is_file():
                continue
            _kopyala(k, site / f)


def uygulama_kopyala(hedef: Path):
    shutil.copytree(PROJE / "puantaj", hedef / "puantaj", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "web.py", "arayuz.py"))
    _kopyala(PROJE / "Puantaj.pyw", hedef / "Puantaj.pyw")
    (hedef / "TASINABILIR").write_text("Bu dosya varsa uygulama taşınabilir (flash) modda çalışır. Silmeyin.\n", encoding="utf-8")
    (hedef / "veri").mkdir()
    (hedef / "Puantaj Baslat.bat").write_text(BASLAT.replace("\n", "\r\n"), encoding="utf-8")
    (hedef / "OKU BENI.txt").write_text(OKU, encoding="utf-8")


def main():
    hedef = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJE / f"{date.today():%m-%d-%Y}-tasinabilir-puantaj"
    if hedef.exists():
        print(f"DURDU: {hedef} zaten var. Üzerine yazılmadı; eski paketi taşıyın/silin ya da başka bir hedef verin.")
        return 1
    hedef.mkdir(parents=True)
    python_kopyala(hedef / "python")
    uygulama_kopyala(hedef)
    boyut = sum(p.stat().st_size for p in hedef.rglob("*") if p.is_file())
    print(f"Paket hazır: {hedef}  ({boyut / 1048576:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
