"""Kaynak dosyaları bulma ve okuma (ADIM 1-2).

Gerçek dosyalar geldiğinde ayar gerektirebilecek tek modül budur.
"""
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .metin import AY_ADLARI, baslik_harf, bos_mu, norm, tarih_oku

NARSOFT_SUTUNLARI = ["Sicil No", "Departman Adı", "Adı", "Kadro Adı", "Tarih", "Soyadı",
                     "Giriş Saat1", "Çıkış Saat1", "Durum", "Kart No"]
TABLO_UZANTILARI = {".xls", ".xlsx", ".xlsm", ".htm", ".html"}
PLAN_HARIC_SEKMELER = ("CUMARTESI", "PAZAR", "EKLENEN")


class EksikDosya(Exception):
    """Rapor üretimini durduran eksik/uygunsuz kaynak dosya."""


def _tablo_dosyalari(klasor: Path):
    return [p for p in klasor.iterdir()
            if p.is_file() and p.suffix.lower() in TABLO_UZANTILARI and not p.name.startswith("~$")]


_ONBELLEK: dict = {}   # (yol, değişme zamanı, boyut) -> {sayfa: DataFrame}
_ONBELLEK_EN_COK = 24


def sayfalari_oku(yol: Path) -> dict:
    """Tüm sayfaları başlıksız (header=None) okur. Narsoft'un HTML/metin '.xls' çıktılarını da dener.

    Aynı dosya değişmediği sürece bir kez okunur (büyük İK dosyası her okunuşta saniyeler sürüyor);
    dosya değişince (değişme zamanı / boyut) yeniden okunur. Dönen tablolar paylaşılır: değiştirmeyin."""
    try:
        st = Path(yol).stat()
        anahtar = (str(Path(yol).resolve()), st.st_mtime_ns, st.st_size)
    except OSError:
        anahtar = None
    if anahtar and anahtar in _ONBELLEK:
        return dict(_ONBELLEK[anahtar])
    sonuc = _sayfalari_oku(yol)
    if anahtar:
        if len(_ONBELLEK) >= _ONBELLEK_EN_COK:
            _ONBELLEK.pop(next(iter(_ONBELLEK)))
        _ONBELLEK[anahtar] = sonuc
    return dict(sonuc)


def _sayfalari_oku(yol: Path) -> dict:
    try:
        return pd.read_excel(yol, sheet_name=None, header=None, dtype=object)
    except Exception as excel_hatasi:
        try:
            tablolar = pd.read_html(yol, header=None)
            return {f"Tablo{i + 1}": t.astype(object) for i, t in enumerate(tablolar)}
        except Exception:
            pass
        for kodlama in ("utf-8", "cp1254", "utf-16"):
            try:
                return {"Sayfa1": pd.read_csv(yol, sep="\t", header=None, dtype=object, encoding=kodlama)}
            except Exception:
                continue
        raise EksikDosya(f"Dosya okunamadı: {yol.name} ({excel_hatasi})")


def basliklandir(ham: pd.DataFrame, anahtar_sutunlar, tarama=15):
    """İlk `tarama` satırda anahtar sütunların hepsini içeren satırı başlık yapar; yoksa None."""
    gerekli = {norm(s) for s in anahtar_sutunlar}
    for i in range(min(tarama, len(ham))):
        satir = [norm(v) for v in ham.iloc[i].tolist()]
        if gerekli <= set(satir):
            df = ham.iloc[i + 1:].copy()
            df.columns = [str(v).strip() if not bos_mu(v) else f"_{j}" for j, v in enumerate(ham.iloc[i])]
            df = df.dropna(how="all")
            # sütun adlarını eşleştirme anahtarına göre standartlaştır
            esles = {norm(s): s for s in anahtar_sutunlar}
            df.columns = [esles.get(norm(c), c) for c in df.columns]
            return df
    return None


def ay_klasoru(ana: Path, gun: date, ayar_degeri=None) -> Path:
    ad = ayar_degeri or f"{AY_ADLARI[gun.month]} PUANTAJ"
    yol = Path(ad) if Path(ad).is_absolute() else ana / ad
    if not yol.is_dir():
        raise EksikDosya(
            f"Güncel ay klasörü bulunamadı: {yol}\n"
            "Eski bir ay klasörü KULLANILMAZ. Klasörü oluşturun veya Ayarlar > Ay Klasörü değerini güncelleyin.")
    return yol


def _hafta_no(ad: str) -> int:
    m = re.search(r"(\d{1,2})\s*\.?\s*HAFTA", norm(ad))
    return int(m.group(1)) if m else -1


def plan_adi_mi(ad) -> bool:
    """'43. hafta vardiya planı', '47. hafta vardiya listesi', '43. hafta servis vardiya listesi' ya da '45. Hafta'."""
    s = norm(Path(str(ad)).stem)
    return "HAFTA" in s and ("VARDIYA PLANI" in s or "VARDIYA LISTESI" in s
                             or re.fullmatch(r"\d{1,2}\s*\.?\s*HAFTA\W*", s) is not None)


def vardiya_plani_bul(ana: Path, ay: Path, hafta: int | None = None) -> Path:
    """En yeni haftanın planı; `hafta` verilirse o hafta numarasının planı (yoksa EksikDosya)."""
    for klasor in (ana, ay):
        if not Path(klasor).is_dir():
            continue
        adaylar = [p for p in _tablo_dosyalari(klasor) if plan_adi_mi(p.name)
                   and (hafta is None or _hafta_no(p.stem) == hafta)]
        if adaylar:
            return max(adaylar, key=lambda p: (_hafta_no(p.stem), p.stat().st_mtime))
    raise EksikDosya(f"Haftalık vardiya planı bulunamadı ({ana} ve {ay} klasörlerinde "
                     "'hafta vardiya planı' / 'hafta vardiya listesi' içeren dosya yok).")


def plan_pazartesi(p: Path) -> date | None:
    """Planın ait olduğu haftanın pazartesi günü. Adda yalnızca hafta numarası olduğundan yıl, dosyanın kayıt
    tarihine en yakın olan seçilir (geçen yılın '47. Hafta' planı bu yılınkiyle karışmasın)."""
    h = _hafta_no(p.stem)
    if h < 1:
        return None
    kayit = date.fromtimestamp(p.stat().st_mtime)
    adaylar = []
    for y in (kayit.year - 1, kayit.year, kayit.year + 1):
        try:
            adaylar.append(date.fromisocalendar(y, h, 1))
        except ValueError:  # o yılda 53. hafta yok
            pass
    return min(adaylar, key=lambda d: abs((d - kayit).days)) if adaylar else None


def _planlar(ana: Path, ay: Path) -> list:
    adaylar = []
    for klasor in (ana, ay):
        if Path(klasor).is_dir():
            adaylar += [p for p in _tablo_dosyalari(klasor) if plan_adi_mi(p.name)]
    return adaylar


def haftanin_plani(ana: Path, ay: Path, gun: date) -> Path | None:
    """Tam olarak T gününün haftasına ait plan (yoksa None)."""
    pzt = gun - timedelta(days=gun.weekday())
    uyan = [p for p in _planlar(ana, ay) if plan_pazartesi(p) == pzt]
    return max(uyan, key=lambda p: p.stat().st_mtime) if uyan else None


def gunun_plani(ana: Path, ay: Path, gun: date) -> Path:
    """T gününün haftasının planı. O hafta yoksa önceki en yakın haftanın (en çok 26 hafta öncesi; pazartesi sabahı
    yeni plan henüz gelmemişse geçen haftanınki), o da yoksa en yeni plan. Geçmiş bir günün raporu yeni haftanın,
    gelecek yılın raporu da geçen yılın aynı numaralı haftasının planıyla üretilmez."""
    adaylar = _planlar(ana, ay)
    if not adaylar:
        return vardiya_plani_bul(ana, ay)  # anlamlı hata mesajı için
    pzt = gun - timedelta(days=gun.weekday())
    uygun = [(plan_pazartesi(p), p) for p in adaylar]
    uygun = [(d, p) for d, p in uygun if d and d <= pzt and (pzt - d).days <= 26 * 7]
    if uygun:
        return max(uygun, key=lambda x: (x[0], x[1].stat().st_mtime))[1]
    return max(adaylar, key=lambda p: (plan_pazartesi(p) or date.min, p.stat().st_mtime))


HAFTA_SONU_SEKMELERI = {"CUMARTESI": 5, "PAZAR": 6}


def vardiya_plani_hafta_sonu(yol: Path) -> dict:
    """Plandaki 'CUMARTESİ ...' / 'PAZAR ÇALIŞMASI' sekmeleri -> {5|6: {norm ad: {ad, departman, vardiya_metni}}}."""
    sonuc = {}
    for sekme, ham in sayfalari_oku(yol).items():
        gun = next((g for k, g in HAFTA_SONU_SEKMELERI.items() if k in norm(sekme)), None)
        if gun is None:
            continue
        df = basliklandir(ham, ["Adı Soyadı"])
        if df is None:
            continue
        dep_sutun = next((c for c in df.columns if "DEPARTMAN" in norm(c) or "BOLUM" in norm(c)), None)
        var_sutun = next((c for c in df.columns if "VARDIYA" in norm(c)), None)
        for _, s in df.iterrows():
            ad = s.get("Adı Soyadı")
            if bos_mu(ad):
                continue
            sonuc.setdefault(gun, {})[norm(ad)] = {
                "ad": str(ad).strip(),
                "departman": None if dep_sutun is None or bos_mu(s.get(dep_sutun)) else str(s.get(dep_sutun)).strip(),
                "vardiya_metni": None if var_sutun is None or bos_mu(s.get(var_sutun)) else str(s.get(var_sutun)).strip()}
    return sonuc


def vardiya_plani_oku(yol: Path) -> dict:
    """norm ad -> {ad, departman, vardiya_metni, sekme}. Cumartesi/Pazar ek sekmeleri hariç."""
    kayitlar = {}
    for sekme, ham in sayfalari_oku(yol).items():
        if any(h in norm(sekme) for h in PLAN_HARIC_SEKMELER):
            continue
        df = basliklandir(ham, ["Adı Soyadı"])
        if df is None:
            continue
        dep_sutun = next((c for c in df.columns if "DEPARTMAN" in norm(c) or "BOLUM" in norm(c)), None)
        var_sutun = next((c for c in df.columns if "VARDIYA" in norm(c)), None)
        for _, s in df.iterrows():
            ad = s.get("Adı Soyadı")
            if bos_mu(ad) or norm(ad) in kayitlar:
                continue
            kayitlar[norm(ad)] = {
                "ad": str(ad).strip(),
                "departman": None if dep_sutun is None or bos_mu(s.get(dep_sutun)) else str(s.get(dep_sutun)).strip(),
                "vardiya_metni": None if var_sutun is None or bos_mu(s.get(var_sutun)) else str(s.get(var_sutun)).strip(),
                "sekme": sekme,
            }
    if not kayitlar:
        raise EksikDosya(f"Vardiya planında 'Adı Soyadı' sütunlu sekme bulunamadı: {yol.name}")
    return kayitlar


def narsoft_bul(ay: Path, gun: date):
    """T gününe ait satırları içeren, Narsoft sütun yapısındaki en son değiştirilmiş dosya -> (yol, DataFrame)."""
    uygunlar = []
    for p in _tablo_dosyalari(ay):
        try:
            sayfalar = sayfalari_oku(p)
        except EksikDosya:
            continue
        for ham in sayfalar.values():
            df = basliklandir(ham, NARSOFT_SUTUNLARI)
            if df is None:
                continue
            df["_tarih"] = df["Tarih"].map(tarih_oku)
            if (df["_tarih"] == gun).any():
                uygunlar.append((p.stat().st_mtime, p, df))
                break
    if not uygunlar:
        raise EksikDosya(f"{ay} klasöründe {gun:%d.%m.%Y} tarihli satır içeren tam Narsoft puantaj "
                         f"dosyası bulunamadı (gerekli sütunlar: {', '.join(NARSOFT_SUTUNLARI)}).")
    _, yol, df = max(uygunlar, key=lambda x: x[0])
    return yol, df


def ad_uyar(ad, anahtarlar) -> bool:
    """Dosya adı anahtar gruplarından birine uyuyor mu? '!KELIME' o kelimenin adda GEÇMEMESİ gerektiğini söyler
    (ör. 'Yıllık izin istisna' dosyası yıllık izin bakiyesi sanılmasın)."""
    s = norm(Path(str(ad)).stem)
    return any(all((k[1:] not in s) if k.startswith("!") else (k in s) for k in a) for a in anahtarlar)


def _ada_gore_bul(ana: Path, *anahtarlar):
    adaylar = [p for p in _tablo_dosyalari(ana) if ad_uyar(p.name, anahtarlar)]
    return max(adaylar, key=lambda p: p.stat().st_mtime) if adaylar else None


HARIC_GOREVLER = {"STAJYER", "CIRAK"}


def perlist_oku(ana: Path, haric_gorev=None):
    """-> (yol, {norm ad: ad}) Statü='Kadrolu' olanlar; Görev='Stajyer'/'Çırak' (ve Ayarlar'da seçilen
    kadrolar, haric_gorev) olanlar sayılmaz. Dosya yoksa (None, None)."""
    haric = HARIC_GOREVLER | set(haric_gorev or ())
    yol = _ada_gore_bul(ana, ["PERLIST"], ["PERSONEL", "LISTE"])
    if yol is None:
        return None, None
    for ham in sayfalari_oku(yol).values():
        df = basliklandir(ham, ["Adı Soyadı", "Statü"])
        if df is not None:
            kadrolu = df[df["Statü"].map(norm) == "KADROLU"]
            if "Görev" in df.columns:
                kadrolu = kadrolu[~kadrolu["Görev"].map(norm).isin(haric)]
            return yol, {norm(a): str(a).strip() for a in kadrolu["Adı Soyadı"] if not bos_mu(a)}
    return None, None


def mevsimlik_oku(ana: Path):
    """-> (yol, {norm ad: ad}) Durumu='Aktif' olanlar. Dosya yoksa (None, None)."""
    yol = _ada_gore_bul(ana, ["MEVSIMLIK", "LISTE"])
    if yol is None:
        return None, None
    for ham in sayfalari_oku(yol).values():
        df = basliklandir(ham, ["Ad-Soyad", "Durumu"])
        if df is not None:
            aktif = df[df["Durumu"].map(norm) == "AKTIF"]
            return yol, {norm(a): str(a).strip() for a in aktif["Ad-Soyad"] if not bos_mu(a)}
    return None, None


def _str(v):
    return "" if bos_mu(v) else str(v).strip()


def personel_detay(ana: Path):
    """İzin listesinin otomatik güncellenmesi için güncel personel:
    -> (perlist: {norm ad: {ad, departman, gorev, giris}} | None, perlist_tarihi | None,
        mevsimlik: {norm ad: {ad, departman, giris, cikis, aktif}} | None).

    PERLİST'te kadrolu ve mevsimlik herkes vardır; mevsimlik listesinde bir kişinin birden çok sezonu olabilir,
    herhangi bir satırı Aktif ise aktif sayılır."""
    perlist, perlist_tarihi, mevsim = None, None, None
    yol = _ada_gore_bul(ana, ["PERLIST"], ["PERSONEL", "LISTE"])
    if yol is not None:
        for ham in sayfalari_oku(yol).values():
            df = basliklandir(ham, ["Adı Soyadı", "Statü"])
            if df is None:
                continue
            perlist = {}
            for _, s in df.iterrows():
                if not bos_mu(s.get("Adı Soyadı")):
                    perlist[norm(s.get("Adı Soyadı"))] = {
                        "ad": baslik_harf(_str(s.get("Adı Soyadı"))), "departman": _str(s.get("Departman")),
                        "gorev": _str(s.get("Görev")), "giris": tarih_oku(s.get("Giriş Tarihi"))}
            perlist_tarihi = date.fromtimestamp(yol.stat().st_mtime)
            break
    yol = _ada_gore_bul(ana, ["MEVSIMLIK", "LISTE"])
    if yol is not None:
        for ham in sayfalari_oku(yol).values():
            df = basliklandir(ham, ["Ad-Soyad", "Durumu"])
            if df is None:
                continue
            mevsim = {}
            for _, s in df.iterrows():
                if bos_mu(s.get("Ad-Soyad")):
                    continue
                a, aktif = norm(s.get("Ad-Soyad")), norm(s.get("Durumu")) == "AKTIF"
                onceki = mevsim.get(a)
                if onceki and onceki["aktif"] and not aktif:
                    continue  # aktif sezon satırı pasif eski sezonu ezer
                mevsim[a] = {"ad": baslik_harf(_str(s.get("Ad-Soyad"))), "departman": _str(s.get("Bölüm")),
                             "giris": tarih_oku(s.get("Giriş Tarihi")), "cikis": tarih_oku(s.get("Çıkış Tarihi")),
                             "aktif": aktif}
            break
    return perlist, perlist_tarihi, mevsim


IZIN_SUTUNLARI = ["Adı Soyadı", "Departman", "Kalan Gün"]


def _sayi(v):
    if bos_mu(v):
        return 0.0
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return 0.0


def izin_bakiyesi_oku(*klasorler):
    """Yıllık izin raporu (Narsoft 'yıllık izin raporu' çıktısı) -> (yol, [kayıt dict]). Dosya yoksa (None, None).

    Klasörler sırayla aranır, adında 'YILLIK İZİN' veya 'İZİN BAKİYE' geçen en yeni dosya alınır.
    Görevi Stajyer/Çırak olanlar alınmaz."""
    adaylar = [_ada_gore_bul(k, *PANO_DOSYALARI["izin"][2]) for k in klasorler if k and Path(k).is_dir()]
    adaylar = [a for a in adaylar if a]
    if not adaylar:
        return None, None
    yol = max(adaylar, key=lambda p: p.stat().st_mtime)
    for ham in sayfalari_oku(yol).values():
        df = basliklandir(ham, IZIN_SUTUNLARI)
        if df is None:
            continue
        kayitlar = []
        for _, s in df.iterrows():
            ad = s.get("Adı Soyadı")
            if bos_mu(ad) or norm(s.get("Görev")) in {"STAJYER", "CIRAK"}:
                continue
            kayitlar.append({
                "ad": baslik_harf(str(ad).strip()), "anahtar": norm(ad),
                "sicil": "" if bos_mu(s.get("Sicil No")) else str(s.get("Sicil No")).strip().removesuffix(".0"),
                "departman": str(s.get("Departman")).strip() if not bos_mu(s.get("Departman")) else "Belirsiz",
                "gorev": "" if bos_mu(s.get("Görev")) else str(s.get("Görev")).strip(),
                "kidem": tarih_oku(s.get("İzin Kıdem Tarihi")),
                "devreden": _sayi(s.get("Devreden Gün")), "hakedilen": _sayi(s.get("Hakedilen Gün")),
                "toplam": _sayi(s.get("Toplam Hakedilen Gün")), "kullanilan": _sayi(s.get("Top. İzin Günü")),
                "kalan": _sayi(s.get("Kalan Gün")),
            })
        return yol, kayitlar
    raise EksikDosya(f"Yıllık izin raporunda 'Adı Soyadı', 'Departman', 'Kalan Gün' sütunları bulunamadı: {yol.name}")


PANO_KLASORU = "İK PANO DOSYALARI"
PANO_DOSYALARI = {  # tür -> (ekranda görünen ad, kaydedilen dosya adı öneki, ad anahtarları)
    "izin": ("Yıllık İzin Raporu", "Yıllık İzin Raporu", (["YILLIK", "IZIN", "!ISTISNA", "!DUZEN"],
                                                           ["IZIN", "BAKIYE", "!ISTISNA", "!DUZEN"])),
    # Haftada 5 gün çalışanlar listesi (İK'nın 'Yıllık izin istisna' dosyası): izin kesintisi 5 / 6 gün
    "duzen": ("İzin Çalışma Düzeni", "İzin Çalışma Düzeni", (["IZIN", "ISTISNA"], ["CALISMA", "DUZEN"])),
    "ik": ("İK Personel Bilgileri", "İK Personel Bilgileri", (["IK", "PERSONEL", "BILGI"], ["PERSONEL", "BILGILERI"])),
}


def calisma_duzeni_oku(*klasorler):
    """Haftada 5 gün çalışanlar ('Yıllık izin istisna' dosyası; her sayfada 'AD SOYAD' sütunu)
    -> (yol, {norm ad: {ad, sekme}}). Dosya yoksa (None, None)."""
    adaylar = [_ada_gore_bul(k, *PANO_DOSYALARI["duzen"][2]) for k in klasorler if k and Path(k).is_dir()]
    adaylar = [a for a in adaylar if a]
    if not adaylar:
        return None, None
    yol = max(adaylar, key=lambda p: p.stat().st_mtime)
    kisiler = {}
    for sekme, ham in sayfalari_oku(yol).items():
        df = basliklandir(ham, ["Ad Soyad"])
        if df is None:
            continue
        for ad in df["Ad Soyad"]:
            if not bos_mu(ad):
                kisiler[norm(ad)] = {"ad": baslik_harf(str(ad).strip()), "sekme": sekme}
    if not kisiler:
        raise EksikDosya(f"Çalışma düzeni dosyasında 'Ad Soyad' sütunu bulunamadı: {yol.name}")
    return yol, kisiler


def pano_klasoru(ana: Path) -> Path:
    return Path(ana) / PANO_KLASORU


def ik_personel_oku(*klasorler):
    """İK Personel Bilgileri -> (yol, {norm ad: {ad, departman, kadro}}) yalnızca çıkış tarihi boş olanlar.
    Dosya yoksa (None, None)."""
    anahtarlar = PANO_DOSYALARI["ik"][2]
    adaylar = [_ada_gore_bul(k, *anahtarlar) for k in klasorler if k and Path(k).is_dir()]
    adaylar = [a for a in adaylar if a]
    if not adaylar:
        return None, None
    yol = max(adaylar, key=lambda p: p.stat().st_mtime)
    for ham in sayfalari_oku(yol).values():
        df = basliklandir(ham, ["Adı Soyadı", "Departman", "Kadro Durumu"])
        if df is None:
            continue
        kisiler = {}
        for _, s in df.iterrows():
            ad = s.get("Adı Soyadı")
            if bos_mu(ad) or not bos_mu(s.get("Çıkış Tarihi")):
                continue
            kisiler[norm(ad)] = {"ad": baslik_harf(str(ad).strip()),
                                 "departman": None if bos_mu(s.get("Departman")) else str(s.get("Departman")).strip(),
                                 "kadro": None if bos_mu(s.get("Kadro Durumu")) else str(s.get("Kadro Durumu")).strip()}
        return yol, kisiler
    raise EksikDosya(f"İK Personel Bilgileri dosyasında 'Adı Soyadı', 'Departman', 'Kadro Durumu' sütunları bulunamadı: {yol.name}")


def narsoft_gunleri(ay: Path) -> list:
    """Ay klasöründeki Narsoft biçimli dosyalarda geçen tüm günler (sıralı)."""
    gunler = set()
    if not Path(ay).is_dir():
        return []
    for p in _tablo_dosyalari(Path(ay)):
        try:
            sayfalar = sayfalari_oku(p)
        except EksikDosya:
            continue
        for ham in sayfalar.values():
            df = basliklandir(ham, NARSOFT_SUTUNLARI)
            if df is not None:
                gunler |= {g for g in df["Tarih"].map(tarih_oku) if g}
                break
    return sorted(gunler)


def narsoft_kadro_adlari(*klasorler) -> list:
    """Klasörlerdeki Narsoft dosyalarında geçen 'Kadro Adı' değerleri (en yeni dosyadan başlayarak, sıralı)."""
    adlar = {}
    for k in klasorler:
        if not k or not Path(k).is_dir():
            continue
        for p in sorted(_tablo_dosyalari(Path(k)), key=lambda x: -x.stat().st_mtime)[:3]:
            try:
                sayfalar = sayfalari_oku(p)
            except EksikDosya:
                continue
            for ham in sayfalar.values():
                df = basliklandir(ham, NARSOFT_SUTUNLARI)
                if df is not None:
                    for v in df["Kadro Adı"]:
                        if not bos_mu(v):
                            adlar.setdefault(norm(v), str(v).strip())
                    break
    return sorted(adlar.values(), key=norm)
