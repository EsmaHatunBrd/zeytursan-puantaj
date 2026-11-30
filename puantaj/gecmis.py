"""Rapor geçmişi ve İK takip listesi.

Ayrı bir kayıt dosyası tutulmaz: GÜNLÜK PUANTAJ RAPORU klasöründeki üretilmiş raporların (uygulamanın ve
İK'nın aynı biçimli eski raporlarının) 'Günlük Giriş Puantajı' sekmesi okunur. Raporlar rapor saatindeki
anlık durumu gösterir; 'Vardiyası Henüz Başlamadı' olanlar devamsız sayılmaz.
"""
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .metin import norm

SEKME = "Günlük Giriş Puantajı"
MEVCUT, DEVAMSIZ = "MEVCUT", "DEVAMSIZ"
SAYILMAZ = {"VARDIYASI HENUZ BASLAMADI", "LISE STAJYERI DEVAMSIZLIGA DAHIL DEGIL", "STAJYER DEVAMSIZLIGA DAHIL DEGIL", "DURUM", "HAFTA TATILI", "CUMARTESI"}
_onbellek = {}  # yol -> (mtime, kayıtlar)


def _dosya_tarihi(ad: str):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", ad)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", ad)
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def _rapor_oku(yol: Path) -> dict:
    """norm ad -> {ad, departman, durum}"""
    mt = yol.stat().st_mtime
    if yol in _onbellek and _onbellek[yol][0] == mt:
        return _onbellek[yol][1]
    try:
        ham = pd.read_excel(yol, sheet_name=SEKME, header=None, dtype=object)
    except Exception:
        _onbellek[yol] = (mt, {})
        return {}
    bas = next((i for i in range(min(10, len(ham))) if norm(ham.iat[i, 0]) == "AD SOYAD"), None)
    kayit = {}
    if bas is not None:
        for _, s in ham.iloc[bas + 1:].iterrows():
            ad, dep, durum = s.iloc[0], s.iloc[1], s.iloc[4]
            if isinstance(ad, str) and ad.strip() and isinstance(durum, str):
                kayit[norm(ad)] = {"ad": ad.strip(), "departman": str(dep).strip() if isinstance(dep, str) else "-",
                                   "durum": durum.strip()}
    _onbellek[yol] = (mt, kayit)
    return kayit


def rapor_gecmisi(*klasorler) -> dict:
    """{tarih: {norm ad: {ad, departman, durum}}}. Aynı güne birden fazla rapor varsa en yenisi alınır."""
    adaylar = {}
    for k in klasorler:
        if not k or not Path(k).is_dir():
            continue
        for p in Path(k).glob("*.xlsx"):
            t = _dosya_tarihi(p.name)
            if t and not p.name.startswith("~$") and (t not in adaylar or p.stat().st_mtime > adaylar[t].stat().st_mtime):
                adaylar[t] = p
    return {t: _rapor_oku(p) for t, p in sorted(adaylar.items())}


def tur(durum: str) -> str | None:
    n = norm(durum)
    if n == MEVCUT:
        return "mevcut"
    if n == DEVAMSIZ:
        return "devamsiz"
    if n in SAYILMAZ:
        return None
    return "izinli"


def bugunu_ekle(gecmis: dict, sonuc) -> dict:
    """Henüz rapor dosyası üretilmemiş olsa da o günün hesaplanan sonucunu geçmişe katar."""
    # Bugün stajyer olarak tanınanlar eski raporlarda DEVAMSIZ yazılmış olabilir: geçmişten de çıkarılır
    stajyer = {k.anahtar for k in sonuc.kisiler if k.stajyer}
    g = {t: {a: k for a, k in kisiler.items() if a not in stajyer} for t, kisiler in gecmis.items()}
    g[sonuc.gun] = {k.anahtar: {"ad": k.ad, "departman": k.departman, "durum": k.durum if not k.izin else k.izin}
                    for k in sonuc.kisiler if not k.stajyer}
    return g


def aylik_ozet(gecmis: dict, gun: date) -> dict:
    gunler = [t for t in gecmis if t.year == gun.year and t.month == gun.month and t <= gun]
    gunluk, dep, kisi = [], {}, {}
    for t in gunler:
        sayac = {"mevcut": 0, "devamsiz": 0, "izinli": 0}
        for anahtar, k in gecmis[t].items():
            x = tur(k["durum"])
            if not x:
                continue
            sayac[x] += 1
            d = dep.setdefault(k["departman"], {"gun": 0, "devamsiz": 0, "izinli": 0})
            d["gun"] += 1
            if x != "mevcut":
                d[x] += 1
            if x == "devamsiz":
                kisi.setdefault(anahtar, {"ad": k["ad"], "departman": k["departman"], "gunler": []})["gunler"].append(t)
        gunluk.append({"gun": f"{t:%d.%m}", "iso": t.isoformat(), **sayac,
                       "oran": round(100 * sayac["devamsiz"] / max(1, sum(sayac.values())), 1)})
    departmanlar = sorted(({"departman": a, **v, "oran": round(100 * v["devamsiz"] / max(1, v["gun"]), 1)}
                           for a, v in dep.items()), key=lambda x: (-x["oran"], x["departman"]))
    en_cok = sorted(({"ad": v["ad"], "departman": v["departman"], "gun": len(v["gunler"]),
                      "tarihler": [f"{t:%d.%m}" for t in v["gunler"]]} for v in kisi.values()),
                    key=lambda x: (-x["gun"], x["ad"]))[:10]
    toplam = {k: sum(g[k] for g in gunluk) for k in ("mevcut", "devamsiz", "izinli")}
    return {"ay": f"{gun:%m.%Y}", "rapor_gunu": len(gunler), "gunluk": gunluk, "departmanlar": departmanlar,
            "en_cok_devamsiz": en_cok,
            "oran": round(100 * toplam["devamsiz"] / max(1, sum(toplam.values())), 1)}


def takip_listesi(gecmis: dict, gun: date, izin_bakiyeleri=()) -> list:
    """İK'nın takip etmesi gereken durumlar. Hukuki değerlendirme değildir, hatırlatma listesidir."""
    gunler = [t for t in sorted(gecmis) if t <= gun]
    if not gunler:
        return []
    son = gunler[-1]
    ay_gunleri = [t for t in gunler if (t.year, t.month) == (gun.year, gun.month)]
    sonuc = []
    adlar = {}
    for t in gunler:
        for a, k in gecmis[t].items():
            adlar[a] = k
    def bitisik(onceki, sonraki):
        """İki rapor günü arasında yalnızca hafta sonu var mı (Cuma -> Pazartesi bitişik; arada iş günü varsa değil)?
        Arada raporu olmayan iş günü varsa o günün durumu bilinmediği için seri orada kesilir."""
        g = onceki + timedelta(days=1)
        while g < sonraki:
            if g.weekday() < 5:
                return False
            g += timedelta(days=1)
        return True

    def seri(anahtar, uyar):
        """Son rapor gününden geriye, arada iş günü atlanmadan uyar() olan ardışık günler."""
        sonuc_ = []
        for t in reversed(gunler):
            d = gecmis[t].get(anahtar)
            if not d or not uyar(d) or (sonuc_ and not bitisik(t, sonuc_[-1])):
                break
            sonuc_.append(t)
        return sonuc_[::-1]

    for anahtar, k in adlar.items():
        dev_gunleri = seri(anahtar, lambda d: tur(d["durum"]) == "devamsiz")
        rap_gunleri = seri(anahtar, lambda d: norm(d["durum"]).startswith("RAPORLU"))
        seri_dev, seri_rap = len(dev_gunleri), len(rap_gunleri)
        ay_dev = [t for t in ay_gunleri if tur((gecmis[t].get(anahtar) or {}).get("durum", "")) == "devamsiz"]
        bilgi = {"ad": k["ad"], "departman": k["departman"]}
        if seri_dev >= 2 and son in {t for t in gunler if gecmis[t].get(anahtar)}:
            sonuc.append({**bilgi, "tur": "ardisik", "seviye": 3, "baslik": f"Üst üste {seri_dev} iş günü devamsız",
                          "ayrinti": "Günler: " + ", ".join(f"{t:%d.%m}" for t in dev_gunleri)})
        elif len(ay_dev) >= 3:
            sonuc.append({**bilgi, "tur": "aylik", "seviye": 2, "baslik": f"Bu ay {len(ay_dev)} gün devamsız",
                          "ayrinti": ", ".join(f"{t:%d.%m}" for t in ay_dev)})
        if seri_rap >= 5:
            sonuc.append({**bilgi, "tur": "rapor", "seviye": 1, "baslik": f"{seri_rap} iş günüdür raporlu",
                          "ayrinti": f"{rap_gunleri[0]:%d.%m} tarihinden beri"})
    bugun = gecmis.get(son, {})
    for b in izin_bakiyeleri:
        d = bugun.get(b["anahtar"])
        if b["kalan"] < 0 and d and norm(d["durum"]) == "YILLIK IZIN":
            sonuc.append({"ad": b["ad"], "departman": b["departman"], "tur": "bakiye", "seviye": 2,
                          "baslik": "Eksi bakiyede yıllık izin kullanıyor",
                          "ayrinti": f"Kalan bakiye {str(b['kalan']).replace('.', ',')} gün"})
    return sorted(sonuc, key=lambda x: (-x["seviye"], x["tur"], norm(x["ad"])))
