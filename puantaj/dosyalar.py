"""Dosyalar sayfası: kaynak Excel'leri arayüzden yükleme ve durumlarını gösterme.

Yüklenen dosya önce geçici klasörde okunarak doğrulanır, sonra doğru yere konur:
Narsoft puantajı ay klasörüne (dosyadaki tarihten), vardiya planı / PERLİST / mevsimlik listesi ana klasöre,
yıllık izin raporu ve İK Personel Bilgileri 'İK PANO DOSYALARI' klasörüne. Eski dosya silinmez, aynı
klasördeki 'eski' alt klasörüne tarih damgasıyla taşınır.
"""
import os
import re
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path

from . import okuyucular as ok
from . import yedek
from .metin import AY_ADLARI, norm, tarih_oku

UZANTILAR = {".xls", ".xlsx", ".xlsm"}

# tür -> (etiket, açıklama, hedef klasör türü, tek dosya mı, ad anahtarları, ad uymazsa önek)
TURLER = {
    "narsoft": ("Narsoft Günlük Puantaj", "Narsoft'tan çekilen günlük puantaj (önceki günün tümü ve bugünün girişleri).",
                "ay", False, None, None),
    "plan": ("Haftalık Vardiya Planı", "Haftanın vardiya planı (ör. '45. Hafta').", "ana", False, None, None),
    "perlist": ("PERLİST (Kadrolu Liste)", "Narsoft personel listesi; kadrolu sayısı buradan alınır.", "ana", True,
                (["PERLIST"], ["PERSONEL", "LISTE"]), "PERLİST - "),
    "mevsimlik": ("Mevsimlik Çalışma Listesi", "Aktif mevsimlik personel listesi.", "ana", True,
                  (["MEVSIMLIK", "LISTE"],), "MEVSİMLİK ÇALIŞMA LİSTESİ - "),
    "izin": ("Yıllık İzin Raporu", "Mavi yaka yıllık izin bakiyeleri (İK Panosu).", "pano", True,
             ok.PANO_DOSYALARI["izin"][2], "Yıllık İzin Raporu - "),
    "ik": ("İK Personel Bilgileri", "Departman ve kadro bilgisi (İK Panosu, Power BI ile aynı gruplama).", "pano", True,
           ok.PANO_DOSYALARI["ik"][2], "İK Personel Bilgileri - "),
    "duzen": ("İzin Çalışma Düzeni (5 gün)", "Haftada 5 gün çalışanlar (beyaz yaka ve 08:00-18:00 mavi yaka); 1 hafta "
              "izinde 5 gün, diğerlerinde 6 gün düşülür.", "pano", True, ok.PANO_DOSYALARI["duzen"][2],
              "İzin Çalışma Düzeni - "),
    "sgk": ("SGK Rapor Listesi", "Sağlık raporları; SGK Raporları sayfasında görüntülenir ve düzenlenir.", "ana", True,
            (["SGK", "RAPOR"],), "SGK Rapor - "),
}


class DosyaHatasi(Exception):
    def __init__(self, mesaj, oneri_tur=None):
        super().__init__(mesaj)
        self.oneri_tur = oneri_tur


# Dosya yanlış karta bırakılırsa gerçek türü sütun başlıklarından tanınır (sıra önemli: en ayırt edici önce)
TANIMA_SUTUNLARI = [
    ("sgk", ["Ad Soyad", "Vaka", "Poliklinik Tarihi"]),
    ("duzen", ["Ad Soyad", "Vardiya Düzeni"]),
    ("narsoft", ok.NARSOFT_SUTUNLARI),
    ("ik", ["Adı Soyadı", "Departman", "Kadro Durumu"]),
    ("izin", ok.IZIN_SUTUNLARI),
    ("perlist", ["Adı Soyadı", "Statü"]),
    ("mevsimlik", ["Ad-Soyad", "Durumu"]),
]


def tur_tani(yol: Path, ad: str | None = None):
    """Excel'in hangi kaynak dosya olduğu (TURLER anahtarı) ya da None."""
    try:
        sayfalar = ok.sayfalari_oku(yol)
    except ok.EksikDosya:
        return None
    for tur, sutunlar in TANIMA_SUTUNLARI:
        if any(ok.basliklandir(ham, sutunlar) is not None for ham in sayfalar.values()):
            return tur
    if ok.plan_adi_mi(ad or yol.name):
        return "plan"
    for ham in sayfalar.values():
        df = ok.basliklandir(ham, ["Adı Soyadı"])
        if df is not None and any("VARDIYA" in norm(c) for c in df.columns):
            return "plan"
    return None


def _ad_uyar(ad, anahtarlar):
    return ok.ad_uyar(ad, anahtarlar)


def _plan_adi_uyar(ad):
    return ok.plan_adi_mi(ad)


def _ay_klasoru_adi(ana: Path, gun: date, ayar_degeri=None) -> Path:
    ad = ayar_degeri or f"{AY_ADLARI[gun.month]} PUANTAJ"
    return Path(ad) if Path(ad).is_absolute() else ana / ad


def _dogrula(tur, yol: Path):
    """-> (özet metni, ek bilgi). Dosya bu türde değilse DosyaHatasi."""
    try:
        if tur == "narsoft":
            sayfalar = ok.sayfalari_oku(yol)
            if any(norm(s) in ("YONETICI OZETI", "GUNLUK GIRIS PUANTAJI") for s in sayfalar):
                raise DosyaHatasi("Bu dosya Narsoft'un ham puantajı değil, hazırlanmış bir Günlük Puantaj Raporu "
                                  "(Yönetici Özeti sekmeli çıktı). Narsoft'tan çekilen, 'Sicil No, Adı, Soyadı, Tarih, "
                                  "Giriş Saat1…' sütunlu .xls dosyasını yükleyin (ör. '05.11.2026 Puantaj Raporu.xls').")
            for ham in sayfalar.values():
                df = ok.basliklandir(ham, ok.NARSOFT_SUTUNLARI)
                if df is None:
                    continue
                gunler = sorted({g for g in df["Tarih"].map(tarih_oku) if g})
                if gunler:
                    kisi = len({norm(f"{a} {s}") for a, s in zip(df["Adı"], df["Soyadı"])})
                    aralik = f"{gunler[0]:%d.%m}" + (f"–{gunler[-1]:%d.%m.%Y}" if len(gunler) > 1 else f".{gunler[0]:%Y}")
                    return f"{aralik} · {kisi} kişi", {"son_gun": gunler[-1], "gunler": gunler}
            raise DosyaHatasi("Bu dosya Narsoft günlük puantajı olarak tanınmadı: ilk satırlarda şu sütun başlıkları "
                              "bulunmalı: " + ", ".join(ok.NARSOFT_SUTUNLARI) + ". Narsoft'tan çekilen ham "
                              "puantaj dosyasını (genelde .xls) yüklediğinizden emin olun.")
        if tur == "plan":
            return f"{len(ok.vardiya_plani_oku(yol))} kişi", {}
        if tur in ("perlist", "mevsimlik"):
            sutunlar = ["Adı Soyadı", "Statü"] if tur == "perlist" else ["Ad-Soyad", "Durumu"]
            if not any(ok.basliklandir(ham, sutunlar) is not None for ham in ok.sayfalari_oku(yol).values()):
                raise DosyaHatasi(f"{TURLER[tur][0]} dosyasında {' ve '.join(sutunlar)} sütunları bulunamadı.")
            _, kisiler = (ok.perlist_oku if tur == "perlist" else ok.mevsimlik_oku)(yol.parent)
            return f"{len(kisiler or {})} {'kadrolu (stajyer hariç)' if tur == 'perlist' else 'aktif'}", {}
        if tur == "sgk":
            from . import sgk
            try:
                kayitlar = sgk.oku(yol)
            except sgk.SgkHatasi as e:
                raise DosyaHatasi(str(e))
            yillar = sorted({k["bas"].year for k in kayitlar if k["bas"]})
            return f"{len(kayitlar)} rapor" + (f" · {yillar[0]}–{yillar[-1]}" if yillar else ""), {}
        if tur == "duzen":
            _, veri = ok.calisma_duzeni_oku(yol.parent)
            if not veri:
                raise DosyaHatasi("Dosya çalışma düzeni listesi olarak tanınmadı ('AD SOYAD' sütunu bulunamadı).")
            return f"{len(veri)} kişi haftada 5 gün", {}
        okuyucu = ok.izin_bakiyesi_oku if tur == "izin" else ok.ik_personel_oku
        _, veri = okuyucu(yol.parent)
        if not veri:
            raise DosyaHatasi(f"Dosya {TURLER[tur][0]} olarak tanınmadı veya içinde kişi yok.")
        return f"{len(veri)} kişi", {}
    except ok.EksikDosya as e:
        raise DosyaHatasi(str(e))


def _hedef_klasor(tur, ana: Path, ayarlar, ek):
    yer = TURLER[tur][2]
    if yer == "ay":
        return _ay_klasoru_adi(ana, ek["son_gun"], ayarlar.deger("Ay Klasörü"))
    return ok.pano_klasoru(ana) if yer == "pano" else ana


def _hedef_ad(tur, ad):
    _, _, _, _, anahtarlar, onek = TURLER[tur]
    if tur == "plan" and not _plan_adi_uyar(ad):
        return f"{date.today().isocalendar().week}. Hafta Vardiya Planı - {ad}"
    if anahtarlar and not _ad_uyar(ad, anahtarlar):
        return onek + ad
    return ad


def yukle(ayarlar, tur: str, ad: str, icerik: bytes, degisme_ms=None) -> dict:
    """Dosyayı doğrular ve yerine koyar -> {ad, klasor, ozet, tasinan: [eski adlar]}."""
    if tur not in TURLER:
        raise DosyaHatasi("Bilinmeyen dosya türü.")
    ad = Path(ad or "").name
    if Path(ad).suffix.lower() not in UZANTILAR:
        raise DosyaHatasi("Yalnızca Excel dosyası (.xls, .xlsx) yüklenebilir.")
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    if not ana.is_dir():
        raise DosyaHatasi(f"Ana klasör bulunamadı: {ana}. Ayarlar sayfasından düzeltin.")
    hedef_ad = _hedef_ad(tur, ad)
    with tempfile.TemporaryDirectory() as d:
        gecici = Path(d) / hedef_ad
        gecici.write_bytes(icerik)
        try:
            ozet, ek = _dogrula(tur, gecici)
        except DosyaHatasi as e:
            gercek = tur_tani(gecici, ad)
            if gercek and gercek != tur:
                raise DosyaHatasi(f"Bu dosya {TURLER[tur][0]} değil, {TURLER[gercek][0]} dosyası. "
                                  f"Yanlış karta bırakılmış olabilir.", oneri_tur=gercek) from e
            raise
        klasor = _hedef_klasor(tur, ana, ayarlar, ek)
        klasor.mkdir(parents=True, exist_ok=True)
        tasinacak = [p for p in ok._tablo_dosyalari(klasor)
                     if p.name == hedef_ad or (TURLER[tur][3] and _ad_uyar(p.name, TURLER[tur][4]))]
        tasinan = []
        for p in tasinacak:
            try:
                p.replace(yedek.benzersiz_yol(klasor / "eski", p.name))  # aynı dakikada iki yüklemede de üzerine yazmaz
            except PermissionError:
                raise DosyaHatasi(f"{p.name} Excel'de açık olduğu için değiştirilemedi, lütfen kapatıp tekrar deneyin.")
            tasinan.append(p.name)
        shutil.copyfile(gecici, klasor / hedef_ad)
        if degisme_ms:
            # Dosyanın kendi kayıt saati korunur (Narsoft dosyasında rapor saati buradan anlaşılır)
            try:
                t = float(degisme_ms) / 1000
                os.utime(klasor / hedef_ad, (t, t))
            except (ValueError, OSError):
                pass
    return {"ad": hedef_ad, "klasor": klasor.name, "ozet": ozet, "tasinan": tasinan,
            "gunler": [g.isoformat() for g in ek.get("gunler", [])]}


def kaldir(ayarlar, tur: str, gun: date) -> str:
    """Kartta bağlı görünen dosyayı kaldırır: SİLİNMEZ, aynı klasördeki 'eski' alt klasörüne taşınır -> dosya adı.
    Yalnızca ana klasörün içindeki, kartın şu an kullandığı dosya taşınabilir."""
    if tur not in TURLER:
        raise DosyaHatasi("Bilinmeyen dosya türü.")
    kart = next(d for d in durum(ayarlar, gun) if d["tur"] == tur)
    if not kart["yol"]:
        raise DosyaHatasi(f"{TURLER[tur][0]} kartında bağlı dosya yok.")
    yol = Path(kart["yol"])
    ana = Path(ayarlar.deger("Ana Klasör") or "").resolve()
    try:
        yol.resolve().relative_to(ana)
    except ValueError:
        raise DosyaHatasi("Bu dosya ana klasörün dışında olduğu için uygulamadan kaldırılamaz.")
    try:
        yol.replace(yedek.benzersiz_yol(yol.parent / "eski", yol.name))
    except PermissionError:
        raise DosyaHatasi(f"{yol.name} Excel'de açık olduğu için kaldırılamadı, lütfen kapatıp tekrar deneyin.")
    return yol.name


def durum(ayarlar, gun: date) -> list:
    """Her tür için şu an kullanılan dosya -> [{tur, etiket, aciklama, ad, klasor, tarih, ozet, hata, tek}]."""
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    pano = ok.pano_klasoru(ana)
    ay = _ay_klasoru_adi(ana, gun, ayarlar.deger("Ay Klasörü"))
    sonuc = []
    for tur, (etiket, aciklama, _, tek, _, _) in TURLER.items():
        yol, ozet, hata = None, None, None
        try:
            if not ana.is_dir():
                raise DosyaHatasi(f"Ana klasör bulunamadı: {ana}")
            if tur == "narsoft":
                if not ay.is_dir():
                    raise DosyaHatasi(f"{ay.name} klasörü yok; Narsoft dosyasını yükleyince oluşturulur.")
                try:
                    yol, df = ok.narsoft_bul(ay, gun)
                except ok.EksikDosya:
                    raise DosyaHatasi(f"{gun:%d.%m.%Y} tarihli Narsoft dosyası {ay.name} klasöründe yok. Narsoft'tan çekip buraya bırakın.")
                gunler = sorted({g for g in df["_tarih"] if g})
                ozet = f"{gunler[0]:%d.%m}–{gunler[-1]:%d.%m.%Y} · {len({norm(f'{a} {s}') for a, s in zip(df['Adı'], df['Soyadı'])})} kişi"
            elif tur == "plan":
                yol = ok.gunun_plani(ana, ay if ay.is_dir() else ana, gun)
            elif tur == "perlist":
                yol = ok._ada_gore_bul(ana, *TURLER[tur][4])
            elif tur in ("mevsimlik", "sgk"):
                yol = ok._ada_gore_bul(ana, *TURLER[tur][4])
            else:
                okuyucu = {"izin": ok.izin_bakiyesi_oku, "duzen": ok.calisma_duzeni_oku}.get(tur, ok.ik_personel_oku)
                yol, _ = okuyucu(pano, ana)
            if yol and tur != "narsoft":
                ozet, _ = _dogrula(tur, yol)
        except (ok.EksikDosya, DosyaHatasi) as e:
            hata = str(e)
        sonuc.append({"tur": tur, "etiket": etiket, "aciklama": aciklama, "tek": tek,
                      "ad": yol.name if yol else None, "klasor": yol.parent.name if yol else None,
                      "yol": str(yol) if yol else None,
                      "tarih": f"{datetime.fromtimestamp(yol.stat().st_mtime):%d.%m.%Y %H:%M}" if yol else None,
                      "ozet": ozet, "hata": None if yol else hata})
    return sonuc
