"""İsim normalleştirme, saat/tarih ayrıştırma ve Türkçe büyük-küçük harf yardımcıları."""
import re
from datetime import date, datetime, time
from functools import lru_cache

import pandas as pd

_SADELESTIR = str.maketrans("İIŞĞÜÖÇÂÎÛ", "IISGUOCAIU")

AY_ADLARI = {1: "OCAK", 2: "ŞUBAT", 3: "MART", 4: "NİSAN", 5: "MAYIS", 6: "HAZİRAN", 7: "TEMMUZ",
             8: "AĞUSTOS", 9: "EYLÜL", 10: "EKİM", 11: "KASIM", 12: "ARALIK"}
GUN_ADLARI = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def bos_mu(deger) -> bool:
    if deger is None:
        return True
    if isinstance(deger, float) and pd.isna(deger):
        return True
    return str(deger).strip() in ("", "nan", "NaT", "None", "-")


def tr_buyuk(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_kucuk(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def norm(deger) -> str:
    """Eşleştirme anahtarı: büyük harf, Türkçe karakterler sadeleştirilmiş, tek boşluk."""
    if isinstance(deger, str):
        return _norm_metin(deger)
    if bos_mu(deger):
        return ""
    return _norm_metin(str(deger))


@lru_cache(maxsize=65536)
def _norm_metin(s: str) -> str:
    if bos_mu(s):
        return ""
    s = tr_buyuk(s).translate(_SADELESTIR)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def baslik_harf(s: str) -> str:
    """'BURCU CAM' -> 'Burcu Cam' (Türkçe kurallarla)."""
    if bos_mu(s):
        return ""
    return " ".join(tr_buyuk(w[0]) + tr_kucuk(w[1:]) for w in str(s).split())


def saat_dk(deger):
    """Hücredeki saati gece yarısından itibaren dakikaya çevirir; okunamazsa None."""
    if bos_mu(deger):
        return None
    if isinstance(deger, (datetime, pd.Timestamp)):
        return deger.hour * 60 + deger.minute
    if isinstance(deger, time):
        return deger.hour * 60 + deger.minute
    if isinstance(deger, (int, float)) and 0 <= deger < 1:  # Excel gün kesri
        return round(deger * 24 * 60) % (24 * 60)
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(deger))
    if not m:
        return None
    return (int(m.group(1)) * 60 + int(m.group(2))) % (24 * 60)


def dk_metin(dk) -> str:
    return "-" if dk is None else f"{dk // 60:02d}:{dk % 60:02d}"


def vardiya_ayristir(deger):
    """'08:00 16:00', '16.00/00.00', '16:00 24:00' -> (480, 960). Saat yoksa None."""
    if bos_mu(deger):
        return None
    saatler = re.findall(r"(\d{1,2})[:.](\d{2})", str(deger))
    if len(saatler) < 2:
        return None
    (h1, m1), (h2, m2) = saatler[:2]
    return (int(h1) * 60 + int(m1)) % 1440, (int(h2) * 60 + int(m2)) % 1440


def vardiya_etiketi(vardiya) -> str:
    if vardiya is None:
        return "Vardiya Bilgisi Yok/Eşleşmedi"
    return f"{dk_metin(vardiya[0])}-{dk_metin(vardiya[1])}"


def tarih_oku(deger, varsayilan_yil=None):
    """datetime, Excel seri sayısı veya 'GG.AA.YYYY' metnini date'e çevirir; okunamazsa None."""
    if bos_mu(deger):
        return None
    if isinstance(deger, (datetime, pd.Timestamp)):
        return deger.date()
    if isinstance(deger, date):
        return deger
    if isinstance(deger, (int, float)) and 20000 < deger < 80000:
        return (pd.Timestamp("1899-12-30") + pd.Timedelta(days=int(deger))).date()
    s = str(deger).strip()
    try:  # 31.11.2026 gibi olmayan tarihler hata vermez, "okunamadı" (None) sayılır
        m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", s)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def metindeki_tarihler(s: str, yil: int):
    """Serbest metindeki 'GG.AA.YYYY' veya 'GG.AA' tarihlerini bulur."""
    sonuc = []
    for g, a, y in re.findall(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?", str(s)):
        try:
            sonuc.append(date(int(y) if y else yil, int(a), int(g)))
        except ValueError:
            pass
    return sonuc


def tarih_metin(t: date) -> str:
    return t.strftime("%d.%m.%Y")
