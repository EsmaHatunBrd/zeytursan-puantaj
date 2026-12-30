"""Puantaj_Ayarlar.xlsx: prompt'taki tüm istisna ve kuralların kullanıcı tarafından düzenlenebilir hali.

Başlangıç/Bitiş sütunu olan her satır yalnızca o tarih aralığında uygulanır; boş bırakılan
taraf sınırsız kabul edilir. Böylece süresi dolan kurallar kendiliğinden devre dışı kalır.
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .metin import bos_mu, norm, tarih_oku, vardiya_ayristir

IZIN_KATEGORILERI = [
    "Yıllık İzin", "Raporlu (Sağlık Raporu)", "Raporlu (İş Kazası)", "Doğum İzni",
    "Doğum Sonrası Rapor", "Ücretsiz İzin", "Ücretli İzin", "Görevli İzinli", "Evlilik İzni",
]
DUZELTME_ISLEMLERI = ["MEVCUT", "İZİN", "VARDİYA", "AYRILDI", "GEÇ"]

_GRUPLAMA_2 = [
    ("Ar-Ge", "Ar-Ge / Ür-Ge"), ("Ür-Ge", "Ar-Ge / Ür-Ge"), ("ÜR-GE", "Ar-Ge / Ür-Ge"),
    ("Depo", "Lojistik"), ("Sevkiyat", "Lojistik"), ("Depo ve Sevkiyat", "Lojistik"),
    ("Depo - Forklift", "Lojistik"), ("Lojistik", "Lojistik"),
    ("Yurt İçi Satış", "Satış (Yurt İçi/Yurt Dışı/Bayiler)"),
    ("Yurt Dışı Satış", "Satış (Yurt İçi/Yurt Dışı/Bayiler)"),
    ("Bayiler Satış ve Operasyon", "Satış (Yurt İçi/Yurt Dışı/Bayiler)"),
    ("Satış", "Satış (Yurt İçi/Yurt Dışı/Bayiler)"),
    ("Obasan", "İnsan Kaynakları"), ("Obasan - Yemekhane", "İnsan Kaynakları"),
    ("Yemekhane Obasan", "İnsan Kaynakları"), ("Obasan Yemekhane", "İnsan Kaynakları"),
    ("Yemekhane - İnsan Kaynakları", "İnsan Kaynakları"), ("İnsan Kaynakları ve İdari İşler", "İnsan Kaynakları"),
    ("Mali İşler- İdari İşler", "Mali İşler"), ("Mali İşler - İdari İşler", "Mali İşler"),
    # Proses ve Kalite tek departman (İK isteği, 01.12.2026)
    ("Kalite", "Proses & Kalite"), ("Proses-Üretim", "Proses & Kalite"), ("Proses", "Proses & Kalite"),
    ("Proses & Kalite", "Proses & Kalite"),
] + [(d, d) for d in [
    "Bakım", "Etiket", "Muhasebe", "Satın Alma", "Sebze Kabul Operasyon", "Üretim",
    "İnsan Kaynakları", "Ziraat", "Planlama", "Genel Müdürlük", "Direktörlük", "Mali İşler",
    "Operasyon Direktörlüğü",
]]

# Kadro Dağılımı sekmesindeki (Power BI "Departman (Grup)" ekranı) üst gruplar. Ham departman adı -> özet grup.
# Burada olmayan departmanlar "Genel Yönetim" sayılır. Ayarlar dosyasındaki "Özet Grubu" sütunu bunu ezer.
GENEL_YONETIM = "Genel Yönetim"
OZET_VARSAYILAN = {
    # Üretim ve Etiket ayrı gruplar (İK isteği, 10.12.2026); Kadro Grupları ekranından birleştirilebilir
    "Üretim": "Üretim", "Etiket": "Etiket",
    "Sebze Kabul Operasyon": "Sebze Kabul Operasyon",
    **{d: "Bakım & Teknik" for d in ("Bakım", "Elektrik", "Mekanik", "Kazan", "Teknik", "Üretim Mekanik")},
    **{d: "Depo & Sevkiyat" for d in ("Depo", "Sevkiyat", "Depo ve Sevkiyat", "Depo - Forklift", "Lojistik")},
    **{d: "Ar-Ge & Ür-Ge" for d in ("Ar-Ge", "Ür-Ge", "ÜR-GE", "Ar-Ge / Ür-Ge")},
    # Proses ve Kalite birleşik grup; Ar-Ge / Ür-Ge ayrı kalır (İK isteği, 01.12.2026)
    **{d: "Proses & Kalite" for d in ("Kalite", "Proses-Üretim", "Proses", "Proses & Kalite")},
}
_OZET_NORM = {norm(k): v for k, v in OZET_VARSAYILAN.items()}
# Bakım alt birimleri rapor ve izin bakiyelerinde "Bakım" altında toplanır (ayarlardaki satır bunu ezer)
BAKIM_ALT_BIRIMLERI = ("Elektrik", "Mekanik", "Kazan", "Teknik", "Üretim Mekanik")
VARSAYILAN_GRUPLAMA = [(ham, grup, _OZET_NORM.get(norm(ham), GENEL_YONETIM)) for ham, grup in _GRUPLAMA_2] + [
    (d, "Bakım", _OZET_NORM[norm(d)]) for d in BAKIM_ALT_BIRIMLERI]

# Mavi yaka yıllık izin bakiyesi hareketleri (uygulamadan girilir; Excel'deki bakiyenin üstüne uygulanır)
# TUT: otomatik çıkarılmasın, HARİÇ: otomatik eklenmesin (personel listelerinden kendiliğinden güncelleme için)
IZIN_ISLEMLERI = ["KULLANIM", "DÜZELTME", "EKLE", "ÇIKAR", "TUT", "HARİÇ"]

# Sekme adı -> sütunlar
SEKMELER = {
    "Genel": ["Ayar", "Değer", "Açıklama"],
    "Vardiya İstisnaları": ["Ad Soyad", "Vardiya", "Başlangıç", "Bitiş", "Not"],
    "İzin-Rapor Kayıtları": ["Ad Soyad", "Departman", "Durum", "Açıklama", "Başlangıç", "Bitiş"],
    "Lise Stajyerleri": ["Ad Soyad", "Departman", "Vardiya"],
    "Sabit Departman": ["Ad Soyad", "Departman", "Vardiya", "Not"],
    "Ek Mevsimlik": ["Ad Soyad", "Not"],
    "Yeni Girişler": ["Ad Soyad", "Tür", "Departman", "Vardiya", "Giriş Tarihi", "Not"],
    "Departman Gruplama": ["Ham Departman Adı", "Rapordaki Grup", "Özet Grubu"],
    "Günlük Düzeltmeler": ["Tarih", "Ad Soyad", "İşlem", "Değer", "Açıklama"],
    "İzin Hareketleri": ["Tarih", "Ad Soyad", "Departman", "İşlem", "Gün", "Kıdem Tarihi", "Açıklama", "Excel'e Dahil"],
    "İşten Çıkışlar": ["Ad Soyad", "Departman", "Çıkış Tarihi", "Neden", "Açıklama"],
    "Resmi Tatiller": ["Tarih", "Ad", "Gün"],
}

# Yıllık izin gün hesabında düşülmeyen resmi tatiller (Gün: 1 tam gün, 0,5 arife). Dini bayramlar her yıl
# değişir; 2027 bayramları Diyanet takvimi açıklanınca Ayarlar > İstisnalar > Resmi Tatiller'den eklenmeli.
VARSAYILAN_TATILLER = [
    ("01.01.2026", "Yılbaşı", 1), ("19.03.2026", "Ramazan Bayramı Arifesi", 0.5),
    ("20.03.2026", "Ramazan Bayramı 1. Gün", 1), ("21.03.2026", "Ramazan Bayramı 2. Gün", 1),
    ("22.03.2026", "Ramazan Bayramı 3. Gün", 1), ("23.04.2026", "Ulusal Egemenlik ve Çocuk Bayramı", 1),
    ("01.05.2026", "Emek ve Dayanışma Günü", 1), ("19.05.2026", "Atatürk'ü Anma, Gençlik ve Spor Bayramı", 1),
    ("26.05.2026", "Kurban Bayramı Arifesi", 0.5), ("27.05.2026", "Kurban Bayramı 1. Gün", 1),
    ("28.05.2026", "Kurban Bayramı 2. Gün", 1), ("29.05.2026", "Kurban Bayramı 3. Gün", 1),
    ("30.05.2026", "Kurban Bayramı 4. Gün", 1), ("15.07.2026", "Demokrasi ve Milli Birlik Günü", 1),
    ("30.08.2026", "Zafer Bayramı", 1), ("28.10.2026", "Cumhuriyet Bayramı Arifesi", 0.5),
    ("29.10.2026", "Cumhuriyet Bayramı", 1),
    ("01.01.2027", "Yılbaşı", 1), ("23.04.2027", "Ulusal Egemenlik ve Çocuk Bayramı", 1),
    ("01.05.2027", "Emek ve Dayanışma Günü", 1), ("19.05.2027", "Atatürk'ü Anma, Gençlik ve Spor Bayramı", 1),
    ("15.07.2027", "Demokrasi ve Milli Birlik Günü", 1), ("30.08.2027", "Zafer Bayramı", 1),
    ("28.10.2027", "Cumhuriyet Bayramı Arifesi", 0.5), ("29.10.2027", "Cumhuriyet Bayramı", 1),
]

CIKIS_NEDENLERI = ["İstifa", "Sezon Sonu", "İşveren Feshi", "Emeklilik", "Askerlik", "Deneme Süresinde Çıkış",
                   "Devamsızlık", "Diğer"]

GENEL_VARSAYILAN = [
    ("Ana Klasör", str(Path.home() / "Desktop" / "NARSOFT- PUANTAJ"),
     "PERLİST, mevsimlik listesi ve vardiya planının bulunduğu klasör"),
    ("Ay Klasörü", "", "Boş bırakılırsa tarihten hesaplanır (örn. 'EKİM PUANTAJ')"),
    ("Çıktı Klasörü", "", "Boş bırakılırsa Ana Klasör\\GÜNLÜK PUANTAJ RAPORU"),
    ("Varsayılan Kadrolu Sayısı", 137, "PERLİST bulunamazsa kullanılır"),
    ("Varsayılan Mevsimlik Sayısı", 83, "Mevsimlik listesi bulunamazsa kullanılır"),
    ("Geç Giriş Eşiği (dk)", 15, "Vardiya başlangıcından bu kadar dakika ve fazlası geç sayılır"),
    ("Devamsızlığa Dahil Olmayan Kadrolar", "Stajyer",
     "Narsoft 'Kadro Adı' değerleri, virgülle ayırın (ör. Stajyer, Çırak). Bu kadrodakiler devamsız ve personel "
     "sayısına dahil edilmez. Hiçbiri için 'Yok' yazın."),
    ("Ayrı Devamsız ve Geç Giriş Sayfası", "Hayır",
     "Evet seçilirse rapora ayrıca 'Devamsız ve Geç Giriş' sayfası eklenir. Devamsızlar her durumda Yönetici "
     "Özeti'nde listelenir; geç girenlerin Excel'deki tek listesi bu sayfadır (uygulama ekranında her zaman görünür)."),
    ("Kadro Dağılımı Sayfası", "Evet", "Hayır seçilirse rapora 'Kadro Dağılımı' sayfası eklenmez."),
    ("Yıllık İzin Bakiyeleri Sayfası", "Evet", "Hayır seçilirse rapora 'Yıllık İzin Bakiyeleri' sayfası eklenmez."),
]
# Ayarlar ekranında Evet/Hayır seçim kutusuyla gösterilen ayarlar (İK isteği 30.12.2026)
EVET_HAYIR_AYARLARI = ("Ayrı Devamsız ve Geç Giriş Sayfası", "Kadro Dağılımı Sayfası", "Yıllık İzin Bakiyeleri Sayfası")

ACIKLAMA_SATIRLARI = {
    "Vardiya İstisnaları": "Vardiya planındaki saat yerine kullanılır. Vardiya örn. 16:00-00:00. Bitiş boşsa kalıcıdır.",
    "İzin-Rapor Kayıtları": "Narsoft DEVAMSIZ gösterse bile bu durum ve açıklama kullanılır. Bitiş boşsa süresizdir.",
    "Lise Stajyerleri": "Devamsızlığa ve personel sayılarına dahil edilmez.",
    "Sabit Departman": "Vardiya planında yer almayan kişiler için departman/vardiya.",
    "Ek Mevsimlik": "Mevsimlik listesinde Aktif olmasa bile mevsimlik sayısına eklenir.",
    "Yeni Girişler": "Henüz PERLİST/mevsimlik listesinde olmayan yeni personel. Giriş Tarihi'nden itibaren Tür'e göre "
                     "(Kadrolu/Mevsimlik) personel sayısına eklenir. Listeye girince iki kez sayılmaz.",
    "Departman Gruplama": "Vardiya planı/Narsoft departman adlarının rapordaki grubu. Özet Grubu: Kadro Dağılımı "
                          "sekmesindeki üst grup (boşsa varsayılan, o da yoksa Genel Yönetim).",
    "Günlük Düzeltmeler": "Sadece o tarihe uygulanır. İşlem: MEVCUT (Değer=giriş saati, boşsa vardiya başı), "
                          "İZİN (Değer=izin kategorisi), VARDİYA (Değer=örn. 16:00-00:00), AYRILDI, "
                          "GEÇ (Değer=geliş saati, kart okuttuysa boş; Açıklama=gecikmenin nedeni).",
    "İzin Hareketleri": "Mavi yaka yıllık izin bakiyesine uygulanır. KULLANIM: Gün kadar düşer. DÜZELTME: Gün kadar "
                        "ekler (eksi yazılırsa düşer). EKLE: listeye yeni kişi (Gün=başlangıç bakiyesi). ÇIKAR: listeden "
                        "çıkarır. TUT: personel listesinde olmasa da listede kalır. HARİÇ: otomatik eklenmez. "
                        "Yıl dönümü hakedişleri otomatik eklenir.",
    "Resmi Tatiller": "Yıllık izin gün hesabında sayılmaz. Gün: 1 (tam gün) veya 0,5 (arife). Dini bayram tarihleri "
                      "her yıl değişir, yeni yılın bayramlarını ekleyin.",
    "İşten Çıkışlar": "Çıkış Tarihi = son çalışma günü. Ertesi günden itibaren kişi personel sayılarına, devamsızlığa "
                      "ve izin listesine girmez; çıkış günü gelmezse devamsız sayılmaz.",
}


@dataclass
class Ayarlar:
    genel: dict = field(default_factory=dict)
    vardiya_istisnalari: list = field(default_factory=list)   # dict: ad, vardiya, bas, bit, not
    izin_kayitlari: list = field(default_factory=list)        # dict: ad, departman, durum, aciklama, bas, bit
    stajyerler: dict = field(default_factory=dict)            # norm ad -> dict
    sabit_departman: dict = field(default_factory=dict)       # norm ad -> dict
    ek_mevsimlik: dict = field(default_factory=dict)          # norm ad -> ad
    yeni_girisler: dict = field(default_factory=dict)         # norm ad -> dict: ad, tur (KADROLU/MEVSIMLIK), departman, vardiya, bas
    gruplama: dict = field(default_factory=dict)              # norm ham ad -> grup
    ozet_gruplama: dict = field(default_factory=dict)         # norm ham ad -> özet grup (ayarlarda yazılanlar)
    duzeltmeler: list = field(default_factory=list)           # dict: tarih, ad, islem, deger, aciklama
    izin_hareketleri: list = field(default_factory=list)      # dict: tarih, ad, departman, islem, gun, kidem, aciklama
    cikislar: dict = field(default_factory=dict)              # norm ad -> {ad, departman, tarih, neden, aciklama}
    tatiller: dict = field(default_factory=dict)              # date -> {ad, gun (1 / 0.5)}

    def deger(self, anahtar, varsayilan=None):
        v = self.genel.get(anahtar)
        return varsayilan if bos_mu(v) else v

    def evet_mi(self, anahtar) -> bool:
        """Evet/Hayır ayarı; boşsa GENEL_VARSAYILAN'daki değer geçerlidir."""
        varsayilan = next((v for k, v, _ in GENEL_VARSAYILAN if k == anahtar), "Hayır")
        return norm(self.deger(anahtar, varsayilan)) in {"EVET", "E", "1", "TRUE", "VAR"}

    def ayri_devamsiz_sayfasi(self) -> bool:
        """Raporda ayrı 'Devamsız ve Geç Giriş' sayfası olsun mu (varsayılan Hayır, İK isteği 10.12.2026)."""
        return self.evet_mi("Ayrı Devamsız ve Geç Giriş Sayfası")

    def kadro_dagilimi_sayfasi(self) -> bool:
        return self.evet_mi("Kadro Dağılımı Sayfası")

    def izin_bakiyeleri_sayfasi(self) -> bool:
        return self.evet_mi("Yıllık İzin Bakiyeleri Sayfası")

    def haric_kadrolar(self) -> set:
        """Devamsızlığa dahil edilmeyen Narsoft kadro adları (norm). Boşsa 'Stajyer', 'Yok' ise hiçbiri."""
        deger = str(self.deger("Devamsızlığa Dahil Olmayan Kadrolar", "Stajyer"))
        return set() if norm(deger) == "YOK" else {norm(x) for x in deger.split(",") if norm(x)}

    def ozet_grubu(self, ham_departman) -> str:
        """Ham departman adının Kadro Dağılımı grubu: ayarlar > varsayılan > Genel Yönetim."""
        n = norm(ham_departman)
        return self.ozet_gruplama.get(n) or _OZET_NORM.get(n) or GENEL_YONETIM


def gecerli_mi(kayit: dict, gun: date) -> bool:
    bas, bit = kayit.get("bas"), kayit.get("bit")
    return (bas is None or bas <= gun) and (bit is None or gun <= bit)


_SEKME_ONBELLEK: dict = {}  # (yol, değişme zamanı, boyut) -> {sekme: DataFrame}


def _sekme_oku(yol: Path, sekme: str) -> pd.DataFrame:
    """Ayarlar dosyasının bir sekmesi. Dosya değişmedikçe tüm sekmeler tek seferde okunup bellekte tutulur."""
    try:
        st = Path(yol).stat()
        anahtar = (str(Path(yol).resolve()), st.st_mtime_ns, st.st_size)
    except OSError:
        anahtar = None
    sekmeler = _SEKME_ONBELLEK.get(anahtar) if anahtar else None
    if sekmeler is None:
        try:
            sekmeler = pd.read_excel(yol, sheet_name=None, header=1, dtype=object)  # 1. satır açıklama
        except (ValueError, FileNotFoundError):
            sekmeler = {}
        if anahtar:
            _SEKME_ONBELLEK.clear()  # yalnızca güncel sürüm tutulur
            _SEKME_ONBELLEK[anahtar] = sekmeler
    if sekme not in sekmeler:
        return pd.DataFrame(columns=SEKMELER[sekme])
    return sekmeler[sekme].dropna(how="all")


def _h(satir, sutun):
    v = satir.get(sutun)
    return None if bos_mu(v) else (v.strip() if isinstance(v, str) else v)


def yukle(yol) -> Ayarlar:
    yol = Path(yol)
    a = Ayarlar()

    for _, s in _sekme_oku(yol, "Genel").iterrows():
        if _h(s, "Ayar"):
            a.genel[_h(s, "Ayar")] = _h(s, "Değer")

    for _, s in _sekme_oku(yol, "Vardiya İstisnaları").iterrows():
        if _h(s, "Ad Soyad") and vardiya_ayristir(_h(s, "Vardiya")):
            a.vardiya_istisnalari.append({
                "ad": _h(s, "Ad Soyad"), "vardiya": vardiya_ayristir(_h(s, "Vardiya")),
                "bas": tarih_oku(_h(s, "Başlangıç")), "bit": tarih_oku(_h(s, "Bitiş")), "not": _h(s, "Not"),
            })

    for _, s in _sekme_oku(yol, "İzin-Rapor Kayıtları").iterrows():
        if _h(s, "Ad Soyad") and _h(s, "Durum"):
            a.izin_kayitlari.append({
                "ad": _h(s, "Ad Soyad"), "departman": _h(s, "Departman"), "durum": _h(s, "Durum"),
                "aciklama": _h(s, "Açıklama"),
                "bas": tarih_oku(_h(s, "Başlangıç")), "bit": tarih_oku(_h(s, "Bitiş")),
            })

    for _, s in _sekme_oku(yol, "Lise Stajyerleri").iterrows():
        if _h(s, "Ad Soyad"):
            a.stajyerler[norm(_h(s, "Ad Soyad"))] = {
                "ad": _h(s, "Ad Soyad"), "departman": _h(s, "Departman"),
                "vardiya": vardiya_ayristir(_h(s, "Vardiya")),
            }

    for _, s in _sekme_oku(yol, "Sabit Departman").iterrows():
        if _h(s, "Ad Soyad"):
            a.sabit_departman[norm(_h(s, "Ad Soyad"))] = {
                "ad": _h(s, "Ad Soyad"), "departman": _h(s, "Departman"),
                "vardiya": vardiya_ayristir(_h(s, "Vardiya")),
            }

    for _, s in _sekme_oku(yol, "Ek Mevsimlik").iterrows():
        if _h(s, "Ad Soyad"):
            a.ek_mevsimlik[norm(_h(s, "Ad Soyad"))] = _h(s, "Ad Soyad")

    for _, s in _sekme_oku(yol, "Yeni Girişler").iterrows():
        tur, bas = norm(_h(s, "Tür")), tarih_oku(_h(s, "Giriş Tarihi"))
        if _h(s, "Ad Soyad") and tur in YENI_GIRIS_TURLERI and bas:
            a.yeni_girisler[norm(_h(s, "Ad Soyad"))] = {
                "ad": _h(s, "Ad Soyad"), "tur": tur, "departman": _h(s, "Departman"),
                "vardiya": vardiya_ayristir(_h(s, "Vardiya")), "bas": bas,
            }

    gruplama = _sekme_oku(yol, "Departman Gruplama")
    satirlar = [(_h(s, "Ham Departman Adı"), _h(s, "Rapordaki Grup"), _h(s, "Özet Grubu"))
                for _, s in gruplama.iterrows()]
    # Önce varsayılanlar, sonra dosyadaki satırlar (dosyada yazılan her zaman kazanır)
    for ham, grup, ozet in VARSAYILAN_GRUPLAMA + satirlar:
        if ham and grup:
            a.gruplama[norm(ham)] = grup
        if ham and ozet:
            a.ozet_gruplama[norm(ham)] = ozet

    for _, s in _sekme_oku(yol, "Günlük Düzeltmeler").iterrows():
        if _h(s, "Ad Soyad") and _h(s, "İşlem") and tarih_oku(_h(s, "Tarih")):
            a.duzeltmeler.append({
                "tarih": tarih_oku(_h(s, "Tarih")), "ad": _h(s, "Ad Soyad"),
                "islem": norm(_h(s, "İşlem")), "deger": _h(s, "Değer"), "aciklama": _h(s, "Açıklama"),
            })

    for _, s in _sekme_oku(yol, "İzin Hareketleri").iterrows():
        if _h(s, "Ad Soyad") and _h(s, "İşlem") and tarih_oku(_h(s, "Tarih")):
            a.izin_hareketleri.append({
                "tarih": tarih_oku(_h(s, "Tarih")), "ad": _h(s, "Ad Soyad"), "departman": _h(s, "Departman"),
                "islem": norm(_h(s, "İşlem")), "gun": _gun_sayisi(_h(s, "Gün")),
                "kidem": tarih_oku(_h(s, "Kıdem Tarihi")), "aciklama": _h(s, "Açıklama"),
                # EVET: aynı gün yüklenen izin Excel'ine zaten yansımış, tekrar düşülmez; HAYIR: düşülür; boş: sorulur
                "dahil": norm(_h(s, "Excel'e Dahil")),
            })

    for _, s in _sekme_oku(yol, "İşten Çıkışlar").iterrows():
        if _h(s, "Ad Soyad") and tarih_oku(_h(s, "Çıkış Tarihi")):
            a.cikislar[norm(_h(s, "Ad Soyad"))] = {
                "ad": _h(s, "Ad Soyad"), "departman": _h(s, "Departman"), "tarih": tarih_oku(_h(s, "Çıkış Tarihi")),
                "neden": _h(s, "Neden"), "aciklama": _h(s, "Açıklama")}

    tatil_satirlari = [(_h(s, "Tarih"), _h(s, "Ad"), _h(s, "Gün")) for _, s in _sekme_oku(yol, "Resmi Tatiller").iterrows()]
    for t, ad, g in (tatil_satirlari if any(t for t, _, _ in tatil_satirlari) else VARSAYILAN_TATILLER):
        if tarih_oku(t):
            a.tatiller[tarih_oku(t)] = {"ad": ad or "Resmi tatil", "gun": _gun_sayisi(g) or 1.0}
    return a


def _gun_sayisi(v):
    """'2', '1,5', 2.0 -> float; boş ya da sayı değilse None."""
    if bos_mu(v):
        return None
    try:
        return float(str(v).replace(",", ".").strip())
    except ValueError:
        return None


TARIH_SUTUNLARI = {"Tarih", "Başlangıç", "Bitiş", "Kıdem Tarihi", "Çıkış Tarihi", "Giriş Tarihi"}
YENI_GIRIS_TURLERI = {"KADROLU": "Kadrolu", "MEVSIMLIK": "Mevsimlik"}
ZORUNLU = {
    "Genel": ["Ayar"], "Vardiya İstisnaları": ["Ad Soyad", "Vardiya"], "İzin-Rapor Kayıtları": ["Ad Soyad", "Durum"],
    "Lise Stajyerleri": ["Ad Soyad"], "Sabit Departman": ["Ad Soyad", "Departman"], "Ek Mevsimlik": ["Ad Soyad"],
    "Yeni Girişler": ["Ad Soyad", "Tür", "Departman", "Giriş Tarihi"],
    "Departman Gruplama": ["Ham Departman Adı", "Rapordaki Grup"], "Günlük Düzeltmeler": ["Tarih", "Ad Soyad", "İşlem"],
    "İzin Hareketleri": ["Tarih", "Ad Soyad", "İşlem"],
    "İşten Çıkışlar": ["Ad Soyad", "Çıkış Tarihi"],
    "Resmi Tatiller": ["Tarih", "Ad"],
}


def dogrula(sekme, satirlar) -> list:
    """Kaydetmeden önce satırları kontrol eder -> hata mesajları listesi (boşsa sorun yok)."""
    hatalar = []
    for i, satir in enumerate(satirlar, 1):
        d = dict(zip(SEKMELER[sekme], satir))
        on = f"{i}. satır"
        for s in ZORUNLU[sekme]:
            if not d.get(s):
                hatalar.append(f"{on}: '{s}' boş bırakılamaz.")
        for s in TARIH_SUTUNLARI & set(d):
            if d[s] and not tarih_oku(d[s]):
                hatalar.append(f"{on}: '{s}' GG.AA.YYYY biçiminde olmalı.")
        if d.get("Başlangıç") and d.get("Bitiş") and tarih_oku(d["Başlangıç"]) and tarih_oku(d["Bitiş"]) \
                and tarih_oku(d["Başlangıç"]) > tarih_oku(d["Bitiş"]):
            hatalar.append(f"{on}: Başlangıç, Bitiş tarihinden sonra olamaz.")
        if d.get("Vardiya") and not vardiya_ayristir(d["Vardiya"]):
            hatalar.append(f"{on}: Vardiya örn. 16:00-00:00 biçiminde olmalı.")
        if sekme == "İzin-Rapor Kayıtları" and d.get("Durum") and d["Durum"] not in IZIN_KATEGORILERI:
            hatalar.append(f"{on}: Durum listedeki izin kategorilerinden biri olmalı.")
        if sekme == "Günlük Düzeltmeler" and d.get("İşlem"):
            islem = norm(d["İşlem"])
            if islem not in {norm(x) for x in DUZELTME_ISLEMLERI}:
                hatalar.append(f"{on}: İşlem MEVCUT, İZİN, VARDİYA, AYRILDI veya GEÇ olmalı.")
            elif islem == "VARDIYA" and not vardiya_ayristir(d.get("Değer")):
                hatalar.append(f"{on}: VARDİYA işleminde Değer örn. 16:00-00:00 olmalı.")
            elif islem == "IZIN" and d.get("Değer") not in IZIN_KATEGORILERI:
                hatalar.append(f"{on}: İZİN işleminde Değer bir izin kategorisi olmalı "
                               f"({', '.join(IZIN_KATEGORILERI)}).")
            elif islem == "MEVCUT" and d.get("Değer") and not re.fullmatch(r"\s*\d{1,2}[:.]\d{2}\s*", d["Değer"]):
                hatalar.append(f"{on}: MEVCUT işleminde Değer giriş saati (örn. 08:30) olmalı ya da boş bırakılmalı.")
            elif islem == "GEC" and d.get("Değer") and not re.fullmatch(r"\s*\d{1,2}[:.]\d{2}\s*", d["Değer"]):
                hatalar.append(f"{on}: GEÇ işleminde Değer geliş saati (örn. 09:40) olmalı ya da boş bırakılmalı.")
        if sekme == "Yeni Girişler" and d.get("Tür") and norm(d["Tür"]) not in YENI_GIRIS_TURLERI:
            hatalar.append(f"{on}: Tür Kadrolu ya da Mevsimlik olmalı.")
        if sekme == "Resmi Tatiller" and d.get("Gün") and _gun_sayisi(d["Gün"]) not in (1.0, 0.5):
            hatalar.append(f"{on}: Gün 1 (tam gün) veya 0,5 (arife) olmalı.")
        if sekme == "İzin Hareketleri" and d.get("İşlem"):
            islem, gun = norm(d["İşlem"]), _gun_sayisi(d.get("Gün"))
            if islem not in {norm(x) for x in IZIN_ISLEMLERI}:
                hatalar.append(f"{on}: İşlem {', '.join(IZIN_ISLEMLERI)} olmalı.")
            elif d.get("Gün") and gun is None:
                hatalar.append(f"{on}: Gün sayı olmalı (örn. 2 ya da 0,5).")
            elif islem == "KULLANIM" and not (gun and gun > 0):
                hatalar.append(f"{on}: KULLANIM için Gün sıfırdan büyük olmalı.")
            elif islem == "DUZELTME" and not gun:
                hatalar.append(f"{on}: DÜZELTME için Gün boş ya da sıfır olamaz.")
            elif islem == "EKLE" and not d.get("Departman"):
                hatalar.append(f"{on}: EKLE için Departman boş bırakılamaz.")
    return hatalar


def satirlari_oku(yol) -> dict:
    """Arayüzde düzenlemek için: {sekme: [[hücre metni, ...], ...]}. Tarihler 'GG.AA.YYYY' metnidir."""
    sonuc = {}
    for sekme, sutunlar in SEKMELER.items():
        satirlar = []
        for _, s in _sekme_oku(Path(yol), sekme).iterrows():
            satir = []
            for sut in sutunlar:
                v = s.get(sut)
                if bos_mu(v):
                    satir.append("")
                elif sut in TARIH_SUTUNLARI and tarih_oku(v):
                    satir.append(tarih_oku(v).strftime("%d.%m.%Y"))
                elif isinstance(v, float) and v.is_integer():
                    satir.append(str(int(v)))
                else:
                    satir.append(str(v).strip())
            if any(satir):
                satirlar.append(satir)
        if sekme == "Resmi Tatiller" and not satirlar:  # dosyada yoksa düzenlenmek üzere varsayılanlar gösterilir
            satirlar = [[t, ad, str(g).replace(".", ",")] for t, ad, g in VARSAYILAN_TATILLER]
        sonuc[sekme] = satirlar
    return sonuc


def satirlari_kaydet(yol, veriler: dict):
    """satirlari_oku() biçimindeki veriyi dosyaya yazar (tarih metinleri gerçek tarihe çevrilir)."""
    hazir = {}
    for sekme, satirlar in veriler.items():
        sutunlar = SEKMELER[sekme]
        hazir[sekme] = [
            [(tarih_oku(v) or v) if sut in TARIH_SUTUNLARI and v else (v if v != "" else None)
             for sut, v in zip(sutunlar, satir)]
            for satir in satirlar
        ]
    import os
    gecici = Path(yol).with_name(f"{Path(yol).stem}.{os.getpid()}-{id(veriler)}.tmp.xlsx")  # her kayda ayrı geçici dosya
    sablon_olustur(gecici, hazir)
    try:
        from . import yedek
        yedek.yedekle(yol)  # her kayıttan önce 'eski' klasörüne yedek (1 yıl saklanır)
        gecici.replace(yol)
    except PermissionError:
        gecici.unlink(missing_ok=True)
        raise PermissionError(f"Ayarlar dosyası Excel'de açık olduğu için kaydedilemedi, lütfen kapatın: {yol}")


def sablon_olustur(yol, veriler: dict | None = None):
    """Boş (veya `veriler` ile doldurulmuş) bir ayarlar dosyası yazar.

    veriler: {sekme adı: [satır tuple'ları]}. Genel ve Departman Gruplama verilmezse varsayılanlar yazılır.
    """
    veriler = dict(veriler or {})
    veriler.setdefault("Genel", GENEL_VARSAYILAN)
    # Özet Grubu boş yazılır: kodun varsayılanı geçerli olur, dosyada yalnızca kullanıcının elle seçtikleri durur
    veriler.setdefault("Departman Gruplama", [(ham, grup, "") for ham, grup, _ in VARSAYILAN_GRUPLAMA])
    veriler.setdefault("Resmi Tatiller", [(tarih_oku(t), ad, g) for t, ad, g in VARSAYILAN_TATILLER])

    wb = Workbook()
    wb.remove(wb.active)
    baslik_font = Font(name="Arial", bold=True, color="FFFFFF")
    baslik_dolgu = PatternFill("solid", fgColor="404040")
    for sekme, sutunlar in SEKMELER.items():
        ws = wb.create_sheet(sekme)
        ws.append([ACIKLAMA_SATIRLARI.get(sekme, "Genel ayarlar")])
        ws["A1"].font = Font(name="Arial", italic=True, color="595959")
        ws.append(sutunlar)
        for hucre in ws[2]:
            hucre.font, hucre.fill = baslik_font, baslik_dolgu
        for satir in veriler.get(sekme, []):
            ws.append(list(satir))
        for i, _ in enumerate(sutunlar):
            ws.column_dimensions[chr(65 + i)].width = 45 if sutunlar[i] in ("Açıklama", "Değer", "Not") else 24
        ws.freeze_panes = "A3"
        if sekme == "İzin-Rapor Kayıtları":
            dv = DataValidation(type="list", formula1='"' + ",".join(IZIN_KATEGORILERI) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add("C3:C2000")
        if sekme == "Günlük Düzeltmeler":
            dv = DataValidation(type="list", formula1='"' + ",".join(DUZELTME_ISLEMLERI) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add("C3:C2000")
        if sekme == "İzin Hareketleri":
            dv = DataValidation(type="list", formula1='"' + ",".join(IZIN_ISLEMLERI) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add("D3:D2000")
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    wb.save(yol)


# ----------------------------------------------------------------- Günün Notları ekranı
# Tek satırlık notu (kim, ne oldu, ne kadar süre) doğru sekmeye çevirir: sadece bugün -> Günlük Düzeltmeler,
# bu hafta / tarih aralığı -> Vardiya İstisnaları veya İzin-Rapor Kayıtları.
NOT_TURLERI = {"VARDIYA": "Vardiya değişti", "IZIN": "İzinli / raporlu", "MEVCUT": "Kart okutmadan içeride",
               "AYRILDI": "İşten ayrıldı", "GEC": "Geç geldi", "YENI": "Yeni işe giriş"}
SURELI_TURLER = {"VARDIYA": "Vardiya İstisnaları", "IZIN": "İzin-Rapor Kayıtları"}
IZIN_FIILI = {"Yıllık İzin": "yıllık izinlidir", "Ücretsiz İzin": "ücretsiz izinlidir", "Ücretli İzin": "ücretli izinlidir",
              "Doğum İzni": "doğum iznindedir", "Görevli İzinli": "görevli izinlidir", "Evlilik İzni": "evlilik iznindedir"}


def hafta_sonu(gun: date) -> date:
    return gun + timedelta(days=6 - gun.weekday())


def _izin_aciklamasi(kategori, bas, bit):
    fiil = IZIN_FIILI.get(kategori, "raporludur" if "Rapor" in kategori else "izinlidir")
    if bas == bit:
        return f"{bas:%d.%m.%Y} tarihinde {fiil}."
    return f"{bas:%d.%m.%Y}-{bit:%d.%m.%Y} tarihleri arasında {fiil}."


def notlari_cevir(gun: date, notlar: list):
    """-> ({sekme: [eklenecek satırlar]}, [(not sırası, hata)]). Satırlar satirlari_oku() biçimindedir."""
    ekler, hatalar = {}, []
    for i, n in enumerate(notlar):
        ad, tur = (n.get("ad") or "").strip(), norm(n.get("tur"))
        deger, sure = (n.get("deger") or "").strip(), n.get("sure") or "bugun"
        aciklama = (n.get("aciklama") or "").strip()
        if not ad:
            hatalar.append((i, "Ad Soyad boş bırakılamaz."))
            continue
        if tur not in NOT_TURLERI:
            hatalar.append((i, "'Ne oldu?' seçilmedi."))
            continue
        if tur == "VARDIYA" and not vardiya_ayristir(deger):
            hatalar.append((i, "Vardiya örn. 16:00-00:00 biçiminde olmalı."))
            continue
        if tur == "IZIN" and deger not in IZIN_KATEGORILERI:
            hatalar.append((i, "İzin türü seçilmedi."))
            continue
        if tur == "MEVCUT" and deger and not re.fullmatch(r"\d{1,2}[:.]\d{2}", deger):
            hatalar.append((i, "Giriş saati örn. 08:30 olmalı ya da boş bırakılmalı."))
            continue
        if tur == "GEC" and deger and not re.fullmatch(r"\d{1,2}[:.]\d{2}", deger):
            hatalar.append((i, "Geliş saati örn. 09:40 olmalı; kart okuttuysa boş bırakın."))
            continue
        if tur == "GEC" and not aciklama:
            hatalar.append((i, "Geç gelme nedenini Açıklama'ya yazın."))
            continue
        if tur == "YENI":
            departman, vardiya = (n.get("departman") or "").strip(), (n.get("vardiya") or "").strip()
            if norm(deger) not in YENI_GIRIS_TURLERI:
                hatalar.append((i, "Kadrolu mu mevsimlik mi, seçin."))
            elif not departman:
                hatalar.append((i, "Departmanı yazın."))
            elif vardiya and not vardiya_ayristir(vardiya):
                hatalar.append((i, "Vardiya örn. 08:00-16:00 biçiminde olmalı ya da boş bırakılmalı."))
            else:
                # kalıcı kayıt: giriş tarihinden itibaren personel sayısına eklenir
                ekler.setdefault("Yeni Girişler", []).append(
                    [ad, YENI_GIRIS_TURLERI[norm(deger)], departman, vardiya, gun.strftime("%d.%m.%Y"), aciklama])
            continue
        if tur not in SURELI_TURLER:
            sure = "bugun"
        bas, bit = gun, gun
        if sure == "hafta":
            bit = hafta_sonu(gun)
        elif sure == "aralik":
            bas, bit = tarih_oku(n.get("bas")), tarih_oku(n.get("bit"))
            if not bas or not bit:
                hatalar.append((i, "Tarih aralığı için başlangıç ve bitiş seçin."))
                continue
            if bas > bit:
                hatalar.append((i, "Başlangıç, bitiş tarihinden sonra olamaz."))
                continue
        if tur == "IZIN" and not aciklama:
            aciklama = _izin_aciklamasi(deger, bas, bit)
        tr = lambda t: t.strftime("%d.%m.%Y")  # noqa: E731
        if sure == "bugun":
            islem = {"VARDIYA": "VARDİYA", "IZIN": "İZİN", "GEC": "GEÇ"}.get(tur, tur)
            ekler.setdefault("Günlük Düzeltmeler", []).append([tr(gun), ad, islem, deger, aciklama])
        elif tur == "VARDIYA":
            ekler.setdefault("Vardiya İstisnaları", []).append([ad, deger, tr(bas), tr(bit), aciklama])
        else:
            ekler.setdefault("İzin-Rapor Kayıtları", []).append([ad, "", deger, aciklama, tr(bas), tr(bit)])
    return ekler, hatalar


def gunun_notlari(veriler: dict, gun: date) -> list:
    """O tarihte geçerli, süreli notlar (satirlari_oku() verisinden). Tarihsiz kalıcı kurallar dahil değildir."""
    sonuc = []
    for no, s in enumerate(veriler.get("Günlük Düzeltmeler", [])):
        if tarih_oku(s[0]) == gun:
            ne = {"VARDIYA": "VARDIYA", "IZIN": "IZIN"}.get(norm(s[2]), norm(s[2]))
            sonuc.append({"sekme": "Günlük Düzeltmeler", "no": no, "satir": s, "ad": s[1],
                          "ne": NOT_TURLERI.get(ne, s[2]), "deger": s[3], "aciklama": s[4], "bas": s[0], "bit": s[0]})
    for sekme, (ad_i, deger_i, bas_i, bit_i, ac_i) in (("Vardiya İstisnaları", (0, 1, 2, 3, 4)),
                                                      ("İzin-Rapor Kayıtları", (0, 2, 4, 5, 3))):
        for no, s in enumerate(veriler.get(sekme, [])):
            bas, bit = tarih_oku(s[bas_i]), tarih_oku(s[bit_i])
            if (bas or bit) and gecerli_mi({"bas": bas, "bit": bit}, gun):
                sonuc.append({"sekme": sekme, "no": no, "satir": s, "ad": s[ad_i],
                              "ne": NOT_TURLERI["VARDIYA" if sekme == "Vardiya İstisnaları" else "IZIN"],
                              "deger": s[deger_i], "aciklama": s[ac_i], "bas": s[bas_i], "bit": s[bit_i]})
    for no, satir in enumerate(veriler.get("Yeni Girişler", [])):   # yalnızca giriş günü listelenir
        s = list(satir) + [""] * (6 - len(satir))
        if tarih_oku(s[4]) == gun:
            sonuc.append({"sekme": "Yeni Girişler", "no": no, "satir": satir, "ad": s[0], "ne": NOT_TURLERI["YENI"],
                          "deger": " · ".join(x for x in (s[1], s[2], s[3]) if x), "aciklama": s[5], "bas": s[4], "bit": ""})
    return sorted(sonuc, key=lambda x: norm(x["ad"]))


# ---------------------------------------------------------------- Kadro Grupları ekranı
def varsayilan_ozet(ham_departman) -> str:
    """Kodda tanımlı özet grup (ayarlar dosyasındaki seçim hesaba katılmadan)."""
    return _OZET_NORM.get(norm(ham_departman)) or GENEL_YONETIM


def ozet_secimleri(satirlar) -> dict:
    """Departman Gruplama satırlarından kullanıcının elle seçtiği özet gruplar: norm ham ad -> grup.
    Varsayılanla aynı olan değerler seçim sayılmaz."""
    sonuc = {}
    for s in satirlar:
        ham = str(s[0] if len(s) > 0 else "").strip()
        ozet = str(s[2] if len(s) > 2 else "").strip()
        if ham and ozet and norm(ozet) != norm(varsayilan_ozet(ham)):
            sonuc[norm(ham)] = ozet
    return sonuc


def ozet_atamalarini_uygula(satirlar, atamalar, rapordaki_grup) -> list:
    """Kadro Grupları ekranındaki seçimleri Departman Gruplama satırlarına yazar.

    atamalar: [(ham departman, özet grup)]; grup boşsa ya da varsayılanla aynıysa seçim silinir.
    rapordaki_grup(ham): satırı olmayan departman için eklenecek 'Rapordaki Grup' (günlük raporu değiştirmez).
    """
    satirlar = [[str(h or "").strip() for h in s] + [""] * (3 - len(s)) for s in satirlar]
    for ham, grup in atamalar:
        ham, grup = str(ham or "").strip(), " ".join(str(grup or "").split())
        if not ham:
            continue
        deger = "" if not grup or norm(grup) == norm(varsayilan_ozet(ham)) else grup
        eslesen = [s for s in satirlar if norm(s[0]) == norm(ham)]
        for s in eslesen:
            s[2] = deger
        if not eslesen and deger:
            satirlar.append([ham, rapordaki_grup(ham), deger])
    return satirlar

