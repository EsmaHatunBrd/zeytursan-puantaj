"""Eski dosyalar ve uygulamanın aldığı yedekler.

İki ayrı yer vardır:
  <klasör>/eski/        Değiştirilen kaynak dosyalar (Dosyalar sayfasından yeni sürümü yüklenince). Kendiliğinden
                        hiç silinmez; yalnızca kullanıcı Dosyalar sayfasından boşaltabilir.
  <klasör>/eski/yedek/  Uygulamanın kendi yedekleri: üzerine yazılan rapor/PDF, her kayıttan önce ayarlar dosyası
                        ve SGK listesi. Kendiliğinden temizlik YALNIZCA bu klasörlerde çalışır: SAKLAMA_GUN'den
                        eskiler silinir ama her dosyanın en yeni EN_AZ yedeği kalır; bir dosyanın yedekleri
                        BOYUT_SINIRI'nı geçerse en eskileri silinir.
Ad biçimi: "YYYY-AA-GG-SSDD[SS][-n] özgün ad".
Elle boşaltma yalnızca uygulamanın kendi yazdığı klasörlere bakar (ana klasör, onun alt klasörleri, çıktı klasörü,
ayarlar dosyasının yedek klasörü); başka bir yerdeki 'eski' adlı klasöre dokunmaz.
"""
import glob
import os
import re
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

SAKLAMA_GUN = 365
EN_AZ = 20
BOYUT_SINIRI = 500 * 1024 * 1024
ESKI, YEDEK = "eski", "yedek"
_DAMGA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-\d{4}(?:\d{2})?(?:-\d+)? ")


def yedek_tarihi(p: Path) -> date:
    """Yedeğin alındığı gün (ad başındaki damgadan; yoksa dosya tarihinden)."""
    m = _DAMGA.match(p.name)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass
    return datetime.fromtimestamp(p.stat().st_mtime).date()


def ozgun_ad(p: Path) -> str:
    m = _DAMGA.match(p.name)
    return p.name[m.end():] if m else p.name


def benzersiz_yol(klasor: Path, ad: str) -> Path:
    """klasor içinde damgalı, var olan hiçbir dosyanın üzerine yazmayan yol (klasörü oluşturur)."""
    klasor.mkdir(parents=True, exist_ok=True)
    damga = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    hedef, n = klasor / f"{damga} {ad}", 1
    while hedef.exists():
        hedef, n = klasor / f"{damga}-{n} {ad}", n + 1
    return hedef


def yedek_klasoru(yol: Path) -> Path:
    return Path(yol).parent / ESKI / YEDEK


def eskiye_tasi(yol) -> Path | None:
    """Dosyayı (varsa) eski/yedek klasörüne taşır. Excel'de açıksa PermissionError fırlatır."""
    yol = Path(yol)
    if not yol.exists():
        return None
    hedef = benzersiz_yol(yedek_klasoru(yol), yol.name)
    yol.replace(hedef)
    temizle(hedef.parent, yol.name)
    return hedef


def yedekle(yol) -> Path | None:
    """Dosyanın bir kopyasını eski/yedek klasörüne alır (dosya yerinde kalır)."""
    yol = Path(yol)
    if not yol.exists():
        return None
    hedef = benzersiz_yol(yedek_klasoru(yol), yol.name)
    shutil.copy2(yol, hedef)
    temizle(hedef.parent, yol.name)
    return hedef


def _yedek_klasoru_mu(k: Path) -> bool:
    return k.name == YEDEK and k.parent.name == ESKI and k.is_dir()


def temizle(klasor, ad: str, bugun: date | None = None) -> int:
    """Kendiliğinden temizlik: yalnızca eski/yedek içinde, yalnızca `ad` dosyasının yedekleri -> silinen sayısı."""
    klasor = Path(klasor)
    if not _yedek_klasoru_mu(klasor):
        return 0
    bugun = bugun or date.today()
    dosyalar = sorted((p for p in klasor.glob(f"* {glob.escape(ad)}") if p.is_file() and ozgun_ad(p) == ad),
                      key=lambda p: (yedek_tarihi(p), p.name), reverse=True)  # en yeni başta
    sinir = bugun - timedelta(days=SAKLAMA_GUN)
    silinecek = [p for p in dosyalar[EN_AZ:] if yedek_tarihi(p) < sinir]
    kalan = [p for p in dosyalar if p not in silinecek]
    toplam = sum(p.stat().st_size for p in kalan)
    while toplam > BOYUT_SINIRI and len(kalan) > 1:  # emniyet: bir dosyanın yedekleri çok büyürse en eskiler gider
        p = kalan.pop()
        toplam -= p.stat().st_size
        silinecek.append(p)
    sayi = 0
    for p in silinecek:
        try:
            p.unlink()
            sayi += 1
        except OSError:
            pass
    return sayi


def _alt(k: Path, ad: str) -> Path | None:
    """k içinde adı tam olarak `ad` olan (büyük/küçük harf dahil) gerçek klasör; kısayol/bağlantı değil."""
    try:
        if ad not in os.listdir(k):
            return None
    except OSError:
        return None
    p = k / ad
    return p if p.is_dir() and not p.is_symlink() and not getattr(p, "is_junction", lambda: False)() else None


def eski_klasorleri(ana=None, cikti=None, ayarlar_klasoru=None) -> list:
    """Uygulamanın yazdığı eski/ ve eski/yedek/ klasörleri (tekrarsız). Özyinelemeli arama yapılmaz."""
    kokler = []
    if ana and Path(ana).is_dir():
        ana = Path(ana)
        kokler.append(ana)
        kokler += [c for c in ana.iterdir() if c.is_dir() and not c.is_symlink() and c.name != ESKI]
    if cikti and Path(cikti).is_dir():
        kokler.append(Path(cikti))
    bulunan = {}
    for k in kokler:
        e = _alt(k, ESKI)
        if e:
            bulunan[str(e.resolve()).lower()] = e
            y = _alt(e, YEDEK)
            if y:
                bulunan[str(y.resolve()).lower()] = y
    if ayarlar_klasoru and Path(ayarlar_klasoru).is_dir():  # ayarlar başka bir yerdeyse yalnızca kendi yedekleri
        e = _alt(Path(ayarlar_klasoru), ESKI)
        y = _alt(e, YEDEK) if e else None
        if y:
            bulunan[str(y.resolve()).lower()] = y
    return list(bulunan.values())


def _secilen(klasorler, gun_once: int | None, bugun: date | None):
    bugun = bugun or date.today()
    sinir = None if gun_once is None else bugun - timedelta(days=gun_once)
    for k in klasorler:
        for p in k.iterdir():
            if p.is_file() and not p.is_symlink() and (sinir is None or yedek_tarihi(p) < sinir):
                yield p, p.stat().st_size, yedek_tarihi(p)


def ozet(klasorler, gun_once: int | None = None, bugun: date | None = None) -> dict:
    """{adet, bayt, en_eski} — gun_once verilirse yalnızca o kadar günden eski dosyalar."""
    adet = bayt = 0
    en_eski = None
    for _, boy, t in _secilen(klasorler, gun_once, bugun):
        adet += 1
        bayt += boy
        en_eski = t if en_eski is None or t < en_eski else en_eski
    return {"adet": adet, "bayt": bayt, "en_eski": en_eski.strftime("%d.%m.%Y") if en_eski else None}


def ozetler(klasorler, sureler: dict, bugun: date | None = None) -> dict:
    """Tek taramada toplam ve her süre seçeneğinin özeti."""
    bugun = bugun or date.today()
    dosyalar = list(_secilen(klasorler, None, bugun))
    def say(gun_once):
        sinir = None if gun_once is None else bugun - timedelta(days=gun_once)
        sec = [(b, t) for _, b, t in dosyalar if sinir is None or t < sinir]
        en_eski = min((t for _, t in sec), default=None)
        return {"adet": len(sec), "bayt": sum(b for b, _ in sec), "en_eski": en_eski.strftime("%d.%m.%Y") if en_eski else None}
    return {"toplam": say(None), "secenekler": {ad: say(g) for ad, g in sureler.items()}}


def bosalt(klasorler, gun_once: int | None = None, bugun: date | None = None) -> dict:
    """Kullanıcının istediği elle temizlik. gun_once=None ise bu klasörlerdeki her şey -> {adet, bayt, acik}."""
    adet = bayt = 0
    acik = []
    for p, boy, _ in list(_secilen(klasorler, gun_once, bugun)):
        try:
            p.unlink()
            adet += 1
            bayt += boy
        except OSError:
            acik.append(p.name)
    return {"adet": adet, "bayt": bayt, "acik": acik}
