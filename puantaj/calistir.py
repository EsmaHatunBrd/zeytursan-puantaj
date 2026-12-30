"""Arayüzden ve komut satırından ortak kullanılan rapor üretim akışı."""
from datetime import date, datetime
from pathlib import Path

from . import ayarlar as ay
from . import motor, rapor
from . import okuyucular as ok
from .metin import baslik_harf, norm


def cikti_klasoru(ayarlar: ay.Ayarlar) -> Path:
    return Path(ayarlar.deger("Çıktı Klasörü") or Path(ayarlar.deger("Ana Klasör")) / "GÜNLÜK PUANTAJ RAPORU")


def rapor_uret(ayarlar_yolu, gun: date, rapor_ani: datetime | None = None, uzerine_yaz=False):
    """-> (Sonuc, rapor yolu). Eksik dosyada okuyucular.EksikDosya, dosya varsa FileExistsError fırlatır."""
    ayarlar = ay.yukle(ayarlar_yolu)
    sonuc = motor.hesapla(ayarlar, gun, rapor_ani)
    return sonuc, rapor.yaz(sonuc, cikti_klasoru(ayarlar), uzerine_yaz=uzerine_yaz,
                             ayri_devamsiz=ayarlar.ayri_devamsiz_sayfasi(),
                             kadro_dagilimi=ayarlar.kadro_dagilimi_sayfasi(),
                             izin_bakiyeleri=ayarlar.izin_bakiyeleri_sayfasi())


def kaynak_durumu(ayarlar: ay.Ayarlar, gun: date):
    """Rapor üretmeden önce kaynak dosyaları kontrol eder -> [(etiket, bulundu_mu, ayrıntı)]."""
    sonuc = []
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    if not ana.is_dir():
        return [("Ana klasör", False, f"Bulunamadı: {ana}")]
    try:
        ay_k = ok.ay_klasoru(ana, gun, ayarlar.deger("Ay Klasörü"))
        sonuc.append(("Ay klasörü", True, ay_k.name))
    except ok.EksikDosya as e:
        return [("Ay klasörü", False, str(e))]
    for etiket, fn in (("Vardiya planı", lambda: ok.gunun_plani(ana, ay_k, gun)),
                       ("Narsoft puantaj", lambda: ok.narsoft_bul(ay_k, gun)[0])):
        try:
            sonuc.append((etiket, True, fn().name))
        except ok.EksikDosya as e:
            sonuc.append((etiket, False, str(e)))
    for etiket, fn in (("PERLİST", ok.perlist_oku), ("Mevsimlik listesi", ok.mevsimlik_oku)):
        yol, _ = fn(ana)
        sonuc.append((etiket, yol is not None, yol.name if yol else "Bulunamadı, son bilinen sayı kullanılacak"))
    return sonuc


def bilinen_adlar(ayarlar: ay.Ayarlar, gun: date) -> list:
    """Form önerileri için vardiya planı + PERLİST + mevsimlik listesindeki adlar (Title Case, sıralı)."""
    adlar = {}
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    if not ana.is_dir():
        return []
    try:
        ay_k = ok.ay_klasoru(ana, gun, ayarlar.deger("Ay Klasörü"))
        for k, v in ok.vardiya_plani_oku(ok.vardiya_plani_bul(ana, ay_k)).items():
            adlar[k] = v["ad"]
    except ok.EksikDosya:
        pass
    for fn in (ok.perlist_oku, ok.mevsimlik_oku):
        try:
            adlar.update({k: v for k, v in (fn(ana)[1] or {}).items() if k not in adlar})
        except ok.EksikDosya:
            pass
    return sorted({baslik_harf(v) for v in adlar.values()}, key=norm)


def ozet_metni(sonuc: motor.Sonuc) -> str:
    return (f"Toplam Personel: {sonuc.toplam} (Kadrolu {sonuc.kadrolu} + Mevsimlik {sonuc.mevsimlik}) | "
            f"Bugün İçeride: {sonuc.iceride} | Devamsız: {len(sonuc.devamsizlar)} | "
            f"Geç Giriş: {len(sonuc.gec_girenler)} | İzinli/Raporlu: {len(sonuc.izinliler)}")
