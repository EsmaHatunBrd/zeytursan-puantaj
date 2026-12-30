"""Tarayıcı arayüzünün yerel sunucusu (yalnızca standart kütüphane).

Sadece 127.0.0.1'i dinler; veri bilgisayardan dışarı çıkmaz. Ekranlar arayuz_dosyalari/ klasöründedir,
hesaplama calistir/motor/rapor modüllerinde aynen kalır.
"""
import base64
import json
import mimetypes
import os
import re
import threading
import webbrowser
from collections import Counter
from datetime import date, datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ayarlar as ay
from . import uygulama
from .calistir import bilinen_adlar, cikti_klasoru, kaynak_durumu, rapor_uret
from .metin import GUN_ADLARI, dk_metin, norm, tarih_oku
from .motor import DEVAMSIZ, HENUZ, MEVCUT, NARSOFT_STAJYER, STAJYER
from . import SURUM, dosyalar, gecmis, guncelleme, motor, sgk, yedek
from . import okuyucular as ok
from .okuyucular import EksikDosya

DOSYALAR = Path(__file__).resolve().parent / "arayuz_dosyalari"
YAZMA_KILIDI = threading.Lock()  # tüm POST (kayıt) istekleri sırayla çalışır
PROJE = Path(__file__).resolve().parent.parent
ISTISNA_SEKMELERI = ["Vardiya İstisnaları", "İzin-Rapor Kayıtları", "Lise Stajyerleri",
                     "Sabit Departman", "Ek Mevsimlik", "Yeni Girişler", "Departman Gruplama", "Resmi Tatiller"]


class Durum:
    ayarlar_yolu: Path | None = None   # komut satırından verildiyse uygulama.json'dan önceliklidir
    son_rapor: Path | None = None
    son_belge: Path | None = None
    port: int = 8765


def ayarlar_yolu():
    yol = Durum.ayarlar_yolu or os.environ.get("PUANTAJ_AYARLAR") or uygulama.ayar_oku().get("ayarlar_yolu")
    return Path(yol) if yol and Path(yol).exists() else None


def _oneri():
    """İlk kurulum ekranı için proje klasöründeki deneme ayarlar dosyası (varsa)."""
    adaylar = [p for p in PROJE.glob("*/NARSOFT- PUANTAJ/Puantaj_Ayarlar.xlsx") if "test_verisi" not in p.parts]
    return str(adaylar[0]) if adaylar else str(Path.home() / "Desktop" / "NARSOFT- PUANTAJ" / "Puantaj_Ayarlar.xlsx")


def _gun(metin):
    return date.fromisoformat(metin) if metin else date.today()


# ----------------------------------------------------------------- yanıt biçimleri
def _kisi(k):
    return {"ad": k.ad, "departman": k.departman, "vardiya": k.vardiya_etiketi, "giris": dk_metin(k.giris),
            "cikis": dk_metin(k.cikis), "durum": k.durum, "aciklama": k.aciklama, "izin": k.izin,
            "gecikme": k.gecikme, "iceride": k.iceride,
            "tur": ("iceride" if k.iceride else "mevcut" if k.durum == MEVCUT else "devamsiz" if k.durum == DEVAMSIZ
                    else "henuz" if k.durum == HENUZ else "stajyer" if k.durum in (STAJYER, NARSOFT_STAJYER)
                    else "izin" if k.izin else "diger")}


def _sonuc(s, rapor_yolu):
    departmanlar = {}
    for k in s.kisiler:
        d = departmanlar.setdefault(k.departman or "Diğer", Counter())
        d["toplam"] += 1
        d["iceride"] += k.iceride
        d["devamsiz"] += k.durum == DEVAMSIZ
        d["izinli"] += bool(k.izin)
    return {
        "gun": f"{s.gun:%d.%m.%Y}", "gun_adi": GUN_ADLARI[s.gun.weekday()], "saat": f"{s.rapor_ani:%H:%M}",
        "toplam": s.toplam, "kadrolu": s.kadrolu, "mevsimlik": s.mevsimlik, "iceride": s.iceride,
        "henuz": sum(k.durum == HENUZ for k in s.kisiler), "gec_esik": s.gec_esik,
        "devamsizlar": [_kisi(k) for k in s.devamsizlar], "gec_girenler": [_kisi(k) for k in s.gec_girenler],
        "izinliler": [_kisi(k) for k in s.izinliler], "kisiler": [_kisi(k) for k in s.kisiler],
        "departmanlar": sorted(({"ad": a, **c} for a, c in departmanlar.items()), key=lambda d: -d["toplam"]),
        "notlar": s.notlar, "plan_notlari": s.plan_notu_kontrol, "rapor_yolu": str(rapor_yolu), "rapor_adi": rapor_yolu.name,
        "kadro": [{"grup": g, "kadrolu": k, "mevsimlik": m} for g, k, m in s.kadro_ozeti],
        "izin_kaynagi": s.izin_kaynagi.name if s.izin_kaynagi else None,
        "izin_departman": [{"departman": d, "kisi": n, "toplam": t, "kullanilan": ku, "kalan": ka, "eksi": e}
                           for d, n, t, ku, ka, e in s.izin_departman_ozeti()],
        "izin_kisiler": [{"ad": k["ad"], "departman": k["departman"], "gorev": k["gorev"],
                          "kidem": f"{k['kidem']:%d.%m.%Y}" if k["kidem"] else "", "devreden": k["devreden"],
                          "hakedilen": k["hakedilen"], "toplam": k["toplam"], "kullanilan": k["kullanilan"],
                          "kalan": k["kalan"]} for k in s.izin_bakiyeleri],
    }


def _meta():
    return {
        "izin_kategorileri": ay.IZIN_KATEGORILERI, "duzeltme_islemleri": ay.DUZELTME_ISLEMLERI,
        "istisna_sekmeleri": ISTISNA_SEKMELERI,
        "sekmeler": {s: {"sutunlar": c, "aciklama": ay.ACIKLAMA_SATIRLARI.get(s, ""), "zorunlu": ay.ZORUNLU[s]}
                     for s, c in ay.SEKMELER.items()},
        "genel": [{"ayar": k, "aciklama": a, "varsayilan": "" if k == "Ana Klasör" else str(d), "evet_hayir": k in ay.EVET_HAYIR_AYARLARI}
                  for k, d, a in ay.GENEL_VARSAYILAN],
        "tarih_sutunlari": sorted(ay.TARIH_SUTUNLARI),
    }


# ----------------------------------------------------------------- uç noktalar
class Hata(Exception):
    def __init__(self, kod, govde):
        super().__init__(govde)
        self.kod, self.govde = kod, govde


def _gerekli_yol():
    yol = ayarlar_yolu()
    if yol is None:
        raise Hata(409, {"hata": "Ayarlar dosyası seçilmedi."})
    return yol


def get_baslangic(_):
    yol = ayarlar_yolu()
    return {"ayarlar_yolu": str(yol) if yol else None, "oneri": _oneri(), "bugun": date.today().isoformat(),
            "simdi": datetime.now().strftime("%H:%M"), "meta": _meta()}


def get_kaynaklar(q):
    try:
        durumlar = kaynak_durumu(ay.yukle(_gerekli_yol()), _gun(q.get("gun")))
    except Hata:
        raise
    except Exception as e:
        durumlar = [("Kontrol", False, str(e))]
    liste = [{"etiket": e, "var": v, "ayrinti": a} for e, v, a in durumlar]
    for k in liste:
        if k["etiket"] == "Narsoft puantaj" and not k["var"]:
            ayarlar = ay.yukle(_gerekli_yol())
            gun = _gun(q.get("gun"))
            ana = Path(ayarlar.deger("Ana Klasör") or "")
            ay_k = dosyalar._ay_klasoru_adi(ana, gun, ayarlar.deger("Ay Klasörü"))
            k["gunler"] = [g.isoformat() for g in ok.narsoft_gunleri(ay_k)]
    return liste


def get_adlar(q):
    return bilinen_adlar(ay.yukle(_gerekli_yol()), _gun(q.get("gun")))


def get_kadro_adlari(q):
    """Ayarlar > Devamsızlığa Dahil Olmayan Kadrolar için seçenekler: bu ay ve geçen ayın Narsoft dosyalarından."""
    ayarlar = ay.yukle(_gerekli_yol())
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    bugun = date.today()
    onceki = bugun.replace(day=1) - timedelta(days=1)
    klasorler = [dosyalar._ay_klasoru_adi(ana, g, ayarlar.deger("Ay Klasörü")) for g in (bugun, onceki)]
    adlar = ok.narsoft_kadro_adlari(*klasorler) if ana.is_dir() else []
    return adlar or ["Beyaz Yaka", "Mavi Yaka", "Mavi Yaka (Mevsimlik)", "Stajyer"]


def get_tablo(q):
    sekme = q.get("sekme")
    if sekme not in ay.SEKMELER:
        raise Hata(404, {"hata": "Böyle bir tablo yok."})
    return {"sekme": sekme, "satirlar": ay.satirlari_oku(_gerekli_yol()).get(sekme, [])}


def get_notlar(q):
    gun = _gun(q.get("gun"))
    veriler = ay.satirlari_oku(_gerekli_yol())
    # Yeni işe giriş notundaki Departman kutusunun önerileri (Departman Gruplama'daki ham adlar)
    departmanlar = {norm(h): h for h, _, _ in ay.VARSAYILAN_GRUPLAMA}
    departmanlar.update({norm(r[0]): r[0] for r in veriler.get("Departman Gruplama", []) if r and r[0]})
    return {"notlar": ay.gunun_notlari(veriler, gun), "hafta_sonu": f"{ay.hafta_sonu(gun):%d.%m.%Y}",
            "departmanlar": sorted(departmanlar.values(), key=norm)}


def _kaydet(yol, veriler):
    # Yalnızca değiştirilen sekmeler denetlenir: elle düzenlenmiş başka bir sekmedeki hatalı satır,
    # ilgisiz kayıtları (çıkış, izin, not) engellemesin.
    mevcut = ay.satirlari_oku(yol)
    for sekme in veriler:
        if veriler[sekme] == mevcut.get(sekme):
            continue
        hatalar = ay.dogrula(sekme, veriler[sekme])
        if hatalar:
            raise Hata(422, {"hata": f"{sekme}: " + " ".join(hatalar)})
    try:
        ay.satirlari_kaydet(yol, veriler)
    except PermissionError as e:
        raise Hata(423, {"hata": str(e)})


def post_notlar(g):
    gun = _gun(g.get("gun"))
    notlar = [n for n in g.get("notlar") or [] if any(str(v or "").strip() for k, v in n.items() if k != "sure")]
    if not notlar:
        raise Hata(422, {"hata": "Kaydedilecek not yok."})
    ekler, hatalar = ay.notlari_cevir(gun, notlar)
    if hatalar:
        raise Hata(422, {"hatalar": [{"sira": i, "hata": h} for i, h in hatalar]})
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    for sekme, satirlar in ekler.items():
        veriler[sekme] = veriler.get(sekme, []) + satirlar
    _kaydet(yol, veriler)
    return {"eklenen": len(notlar), **get_notlar({"gun": gun.isoformat()})}


def post_not_sil(g):
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    satirlar = veriler.get(g.get("sekme"), [])
    no = g.get("no")
    if not isinstance(no, int) or not 0 <= no < len(satirlar) or satirlar[no] != g.get("satir"):
        raise Hata(409, {"hata": "Not bulunamadı; dosya başka yerde değişmiş olabilir. Sayfayı yenileyin."})
    del satirlar[no]
    _kaydet(yol, veriler)
    return get_notlar({"gun": g.get("gun")})


def get_gorev(_):
    return {"var": uygulama.gorev_var_mi(), "saat": uygulama.ayar_oku().get("gorev_saati", "09:30"),
            "gunluk": uygulama.son_gunluk_satirlari(8),
            "tasinabilir": uygulama.TASINABILIR, "tasinabilir_mesaj": uygulama.TASINABILIR_GOREV}


def post_ayarlar_dosyasi(g):
    yol = Path((g.get("yol") or "").strip().strip('"'))
    if g.get("yeni"):
        if yol.exists():
            raise Hata(422, {"hata": "Bu konumda zaten bir dosya var; üzerine yazılmadı. 'Bu dosyayı kullan' seçin."})
        if yol.suffix.lower() != ".xlsx":
            raise Hata(422, {"hata": "Dosya adı .xlsx ile bitmeli."})
        ay.sablon_olustur(yol)
    elif not yol.is_file():
        raise Hata(422, {"hata": "Bu konumda dosya bulunamadı."})
    Durum.ayarlar_yolu = None
    uygulama.ayar_yaz(ayarlar_yolu=str(yol))
    return {"ayarlar_yolu": str(yol)}


def post_rapor(g):
    yol = _gerekli_yol()
    gun = _gun(g.get("gun"))
    # Saat verilmezse motor, panodaki gibi Narsoft'un çekildiği saati kullanır
    an = datetime.combine(gun, time.fromisoformat(g["saat"])) if g.get("saat") else None
    try:
        sonuc, rapor_yolu = rapor_uret(yol, gun, an, uzerine_yaz=bool(g.get("uzerine_yaz")))
    except FileExistsError:
        raise Hata(409, {"var": True, "hata": f"{gun:%d.%m.%Y} tarihli rapor zaten var."})
    except (EksikDosya, PermissionError) as e:
        raise Hata(422, {"hata": str(e)})
    Durum.son_rapor = rapor_yolu
    return _sonuc(sonuc, rapor_yolu)


def post_tablo(g):
    sekme, satirlar = g.get("sekme"), g.get("satirlar") or []
    if sekme not in ay.SEKMELER:
        raise Hata(404, {"hata": "Böyle bir tablo yok."})
    satirlar = [[str(h or "").strip() for h in s] for s in satirlar]
    satirlar = [s for s in satirlar if any(s)]
    hatalar = ay.dogrula(sekme, satirlar)
    if hatalar:
        raise Hata(422, {"hatalar": hatalar})
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    veriler[sekme] = satirlar
    try:
        ay.satirlari_kaydet(yol, veriler)
    except PermissionError as e:
        raise Hata(423, {"hata": str(e)})
    return {"satirlar": satirlar}


def post_genel(g):
    degerler = g.get("degerler") or {}
    hatalar = [f"'{k}' sayı olmalı." for k, v in degerler.items()
               if ("Sayısı" in k or "Eşiği" in k) and v and not str(v).isdigit()]
    if degerler.get("Ana Klasör") and not Path(degerler["Ana Klasör"]).is_dir():
        hatalar.append("Ana Klasör bulunamadı.")
    if hatalar:
        raise Hata(422, {"hatalar": hatalar})
    return post_tablo({"sekme": "Genel", "satirlar": [[k, str(degerler.get(k, "")), a]
                                                      for k, _, a in ay.GENEL_VARSAYILAN]})


def post_gorev(g):
    if g.get("islem") == "kaldir":
        ok, mesaj = uygulama.gorev_kaldir()
    else:
        ok, mesaj = uygulama.gorev_kur(g.get("saat") or "09:30", _gerekli_yol())
    if not ok:
        raise Hata(500, {"hata": mesaj})
    return get_gorev({})


def post_ac(g):
    hedef = {"rapor": Durum.son_rapor, "belge": Durum.son_belge,
             "klasor": (Durum.son_belge or Durum.son_rapor) and (Durum.son_belge or Durum.son_rapor).parent,
             "ayarlar": ayarlar_yolu()}.get(g.get("hedef"))
    if not hedef or not Path(hedef).exists():
        raise Hata(404, {"hata": "Açılacak dosya bulunamadı."})
    os.startfile(hedef)
    return {}


# ----------------------------------------------------------------- İK Panosu
def _bakiye_veri(s):
    return {
        "izin_kaynagi": s.izin_kaynagi.name if s.izin_kaynagi else None,
        "izin_bakiye_tarihi": f"{s.izin_bakiye_tarihi:%d.%m.%Y}" if s.izin_bakiye_tarihi else None,
        "izin_departman": [{"departman": d, "kisi": n, "toplam": t, "kullanilan": ku, "kalan": ka, "eksi": e}
                           for d, n, t, ku, ka, e in s.izin_departman_ozeti()],
        "izin_kisiler": [{"ad": k["ad"], "departman": k["departman"], "gorev": k["gorev"], "sicil": k.get("sicil", ""),
                          "kidem": f"{k['kidem']:%d.%m.%Y}" if k["kidem"] else "", "devreden": k["devreden"],
                          "hakedilen": k["hakedilen"], "toplam": k["toplam"], "kullanilan": k["kullanilan"],
                          "kalan": k["kalan"], "excel_kalan": k.get("excel_kalan"), "eklenen": k.get("eklenen", False),
                          "duzen": k.get("duzen", 6),
                          "hareketler": [{**h, "tarih": f"{h['tarih']:%d.%m.%Y}"} for h in k.get("hareketler", [])]}
                         for k in s.izin_bakiyeleri],
        "izin_hareket_kayitlari": _izin_hareket_kayitlari(),
        "izin_duzen_kaynagi": s.izin_duzen_kaynagi.name if s.izin_duzen_kaynagi else None,
        "tatiller": _tatiller(),
        "izin_oto": {
            "perlist_tarihi": f"{s.izin_oto['perlist_tarihi']:%d.%m.%Y}" if s.izin_oto.get("perlist_tarihi") else None,
            "eklenen": [{"ad": k["ad"], "departman": k["departman"], "kaynak": k.get("kaynak", ""),
                         "kidem": f"{k['kidem']:%d.%m.%Y}" if k.get("kidem") else ""}
                        for k in s.izin_oto.get("eklenen", [])],
            "cikan": [{"ad": k["ad"], "departman": k["departman"], "sebep": k["sebep"], "kalan": k["kalan"]}
                      for k in s.izin_oto.get("cikan", [])]},
    }


def _tatiller():
    """Resmi tatiller -> {YYYY-AA-GG: {ad, gun}} (izin gün hesabı arayüzde yapılır)."""
    yol = ayarlar_yolu()
    return {t.isoformat(): v for t, v in ay.yukle(yol).tatiller.items()} if yol else {}


def _izin_hareket_kayitlari():
    """Ayarlar dosyasındaki İzin Hareketleri satırları (silmek için sıra numarasıyla), en yeni en üstte."""
    yol = ayarlar_yolu()
    if yol is None:
        return []
    satirlar = ay.satirlari_oku(yol).get("İzin Hareketleri", [])
    sutun = ay.SEKMELER["İzin Hareketleri"]
    return [{"no": i, "satir": s, **dict(zip(sutun, s))} for i, s in enumerate(satirlar)][::-1]


def _tr_tarih(v):
    v = str(v or "").strip()
    return date.fromisoformat(v).strftime("%d.%m.%Y") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else v


class SatirHatasi(Exception):
    pass


def _izin_satiri(g) -> list:
    """Formdan / yapıştırmadan gelen izin hareketi -> İzin Hareketleri satırı (hatalıysa SatirHatasi)."""
    islem = {"KULLANIM": "KULLANIM", "DUZELTME": "DÜZELTME", "EKLE": "EKLE", "CIKAR": "ÇIKAR", "TUT": "TUT",
             "HARIC": "HARİÇ"}.get(norm(g.get("islem")))
    if not islem:
        raise SatirHatasi("İşlem seçilmedi.")
    satir = [_tr_tarih(g.get("tarih")) or f"{date.today():%d.%m.%Y}", (g.get("ad") or "").strip(),
             (g.get("departman") or "").strip(), islem, str(g.get("gun") or "").strip().replace(".", ","),
             _tr_tarih(g.get("kidem")), (g.get("aciklama") or "").strip(), ""]
    hatalar = ay.dogrula("İzin Hareketleri", [satir])
    if hatalar:
        raise SatirHatasi(" ".join(h.split(": ", 1)[-1] for h in hatalar))
    return satir


def _toplu(kayitlar, satir_yap):
    """Her kaydı satıra çevirir; biri bile hatalıysa hiçbir şey yazılmaz -> satırlar ya da Hata(422, hatalar)."""
    satirlar, hatalar = [], []
    for i, k in enumerate(kayitlar or []):
        try:
            satirlar.append(satir_yap(k))
        except SatirHatasi as e:
            hatalar.append({"sira": i, "hata": str(e)})
    if not satirlar and not hatalar:
        raise Hata(422, {"hata": "Kaydedilecek satır yok."})
    if hatalar:
        raise Hata(422, {"hata": f"{len(hatalar)} satır hatalı, hiçbir şey kaydedilmedi.", "hatalar": hatalar})
    return satirlar


def post_izin_hareket(g):
    """İzin bakiyesine hareket ekler: {islem, ad, tarih (YYYY-AA-GG ya da GG.AA.YYYY), gun, departman, kidem, aciklama}."""
    try:
        satir = _izin_satiri(g)
    except SatirHatasi as e:
        raise Hata(422, {"hata": str(e)})
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    veriler["İzin Hareketleri"] = veriler.get("İzin Hareketleri", []) + [satir]
    _kaydet(yol, veriler)
    return {"kayitlar": _izin_hareket_kayitlari()}


def post_izin_hareket_toplu(g):
    """Excel'den yapıştırılan izin hareketleri: {kayitlar: [{islem, ad, tarih, gun, departman, aciklama}]}."""
    satirlar = _toplu(g.get("kayitlar"), _izin_satiri)
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    veriler["İzin Hareketleri"] = veriler.get("İzin Hareketleri", []) + satirlar
    _kaydet(yol, veriler)
    return {"eklenen": len(satirlar), "kayitlar": _izin_hareket_kayitlari()}


def post_izin_hareket_dahil(g):
    """Excel'le aynı gün girilmiş hareket için karar: {no, satir, deger: 'EVET' (Excel'de var, düşme) | 'HAYIR' (düş)}."""
    deger = {"EVET": "EVET", "HAYIR": "HAYIR"}.get(norm(g.get("deger")))
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    satirlar = veriler.get("İzin Hareketleri", [])
    no = g.get("no")
    if not deger or not isinstance(no, int) or not 0 <= no < len(satirlar) or satirlar[no] != g.get("satir"):
        raise Hata(409, {"hata": "Kayıt bulunamadı; dosya başka yerde değişmiş olabilir. Sayfayı yenileyin."})
    satirlar[no] = (satirlar[no] + [""] * 8)[:7] + [deger]
    _kaydet(yol, veriler)
    return {"kayitlar": _izin_hareket_kayitlari()}


# ----------------------------------------------------------------- İşten Çıkışlar
def _cikis_kayitlari():
    satirlar = ay.satirlari_oku(_gerekli_yol()).get("İşten Çıkışlar", [])
    sutun = ay.SEKMELER["İşten Çıkışlar"]
    return [{"no": i, "satir": s, **dict(zip(sutun, s))} for i, s in enumerate(satirlar)]


def get_cikislar(_):
    return {"kayitlar": _cikis_kayitlari(), "nedenler": ay.CIKIS_NEDENLERI}


def _cikis_satiri_yapici(yol):
    """Personel listelerini bir kez okuyup çıkış satırı üreten işlev (departman boşsa listeden bulunur)."""
    ana = Path(ay.yukle(yol).deger("Ana Klasör") or "")
    try:
        perlist, _, mevsim = ok.personel_detay(ana) if ana.is_dir() else (None, None, None)
    except ok.EksikDosya:
        perlist, mevsim = None, None

    def yap(g):
        ad = (g.get("ad") or "").strip()
        departman = (g.get("departman") or "").strip()
        if ad and not departman:
            departman = ((perlist or {}).get(norm(ad)) or (mevsim or {}).get(norm(ad)) or {}).get("departman") or ""
        satir = [ad, departman, _tr_tarih(g.get("tarih")), (g.get("neden") or "").strip(), (g.get("aciklama") or "").strip()]
        hatalar = ay.dogrula("İşten Çıkışlar", [satir])
        if hatalar:
            raise SatirHatasi(" ".join(h.split(": ", 1)[-1] for h in hatalar))
        return satir
    return yap


def _cikislari_yaz(yol, yeni):
    veriler = ay.satirlari_oku(yol)
    adlar = {norm(s[0]) for s in yeni}
    mevcut = [s for s in veriler.get("İşten Çıkışlar", []) if norm(s[0]) not in adlar]  # aynı kişinin eski kaydı güncellenir
    veriler["İşten Çıkışlar"] = mevcut + yeni
    _kaydet(yol, veriler)


def post_cikis(g):
    """{ad, tarih (YYYY-AA-GG), neden, departman?, aciklama?}. Departman boşsa personel listelerinden bulunur."""
    yol = _gerekli_yol()
    try:
        satir = _cikis_satiri_yapici(yol)(g)
    except SatirHatasi as e:
        raise Hata(422, {"hata": str(e)})
    _cikislari_yaz(yol, [satir])
    return get_cikislar({})


def post_cikis_toplu(g):
    """Excel'den yapıştırılan çıkışlar: {kayitlar: [{ad, tarih, neden, departman?, aciklama?}]}."""
    yol = _gerekli_yol()
    satirlar = _toplu(g.get("kayitlar"), _cikis_satiri_yapici(yol))
    _cikislari_yaz(yol, satirlar)
    return {"eklenen": len(satirlar), **get_cikislar({})}


def post_cikis_sil(g):
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    satirlar = veriler.get("İşten Çıkışlar", [])
    no = g.get("no")
    if not isinstance(no, int) or not 0 <= no < len(satirlar) or satirlar[no] != g.get("satir"):
        raise Hata(409, {"hata": "Kayıt bulunamadı; dosya başka yerde değişmiş olabilir. Sayfayı yenileyin."})
    del satirlar[no]
    _kaydet(yol, veriler)
    return get_cikislar({})


# ----------------------------------------------------------------- SGK Raporları
def _sgk_yolu():
    ayarlar = ay.yukle(_gerekli_yol())
    yol = sgk.bul(Path(ayarlar.deger("Ana Klasör") or ""))
    if yol is None:
        raise Hata(404, {"hata": "SGK rapor listesi yüklenmedi. Dosyalar sayfasındaki 'SGK Rapor Listesi' kartına "
                                 "Excel dosyasını bırakın.", "dosya_yok": True})
    return yol


def get_sgk(_):
    yol = _sgk_yolu()
    try:
        kayitlar = sgk.oku(yol)
    except sgk.SgkHatasi as e:
        raise Hata(422, {"hata": str(e)})
    return {"dosya": yol.name, "vakalar": sgk.VAKALAR,
            "kayitlar": [{**{k: v for k, v in x.items() if k not in ("bas", "bit", "tc")},
                          "tc": sgk.maskele_tc(x["tc"]), "imza": sgk.imza(x),
                          "bas": x["bas"].isoformat() if x["bas"] else "", "bit": x["bit"].isoformat() if x["bit"] else ""}
                         for x in kayitlar]}


def post_sgk_kaydet(g):
    yol = _sgk_yolu()
    try:
        sgk.kaydet(yol, g.get("kayit") or {}, g.get("satir"), g.get("imza"))
    except sgk.SgkHatasi as e:
        raise Hata(422, {"hata": str(e)})
    return get_sgk({})


def post_sgk_toplu(g):
    """Excel'den yapıştırılan raporlar: {kayitlar: [{tc, sicil, ad, vaka, bas, bit, durum, bolum, kadro}]}.
    Hepsi denetlenir; biri bile hatalıysa hiçbir şey yazılmaz. Tek seferde, tek yedekle kaydedilir."""
    yol = _sgk_yolu()
    hatalar = []
    for i, k in enumerate(g.get("kayitlar") or []):
        try:
            sgk.dogrula(k)
        except sgk.SgkHatasi as e:
            hatalar.append({"sira": i, "hata": str(e)})
    if hatalar:
        raise Hata(422, {"hata": f"{len(hatalar)} satır hatalı, hiçbir şey kaydedilmedi.", "hatalar": hatalar})
    try:
        n = sgk.toplu_ekle(yol, g.get("kayitlar") or [])
    except sgk.SgkHatasi as e:
        raise Hata(422, {"hata": str(e)})
    return {"eklenen": n, **get_sgk({})}


def post_sgk_sil(g):
    yol = _sgk_yolu()
    try:
        sgk.sil(yol, g.get("satir"), g.get("imza"))
    except sgk.SgkHatasi as e:
        raise Hata(422, {"hata": str(e)})
    return get_sgk({})


def post_izin_hareket_sil(g):
    yol = _gerekli_yol()
    veriler = ay.satirlari_oku(yol)
    satirlar = veriler.get("İzin Hareketleri", [])
    no = g.get("no")
    if not isinstance(no, int) or not 0 <= no < len(satirlar) or satirlar[no] != g.get("satir"):
        raise Hata(409, {"hata": "Kayıt bulunamadı; dosya başka yerde değişmiş olabilir. Sayfayı yenileyin."})
    del satirlar[no]
    _kaydet(yol, veriler)
    return {"kayitlar": _izin_hareket_kayitlari()}


def _hafta_sonu_uyari(s):
    """Pazartesi raporunda Narsoft dosyası cumartesi/pazarı kapsamıyorsa uyarı metni."""
    if s.gun.weekday() != 0:
        return None
    dosyadaki = {t["gun"] for t in s.trend}
    eksik = [f"{g:%d.%m} {GUN_ADLARI[g.weekday()]}" for g in (s.gun - timedelta(days=2), s.gun - timedelta(days=1))
             if f"{g:%d.%m}" not in dosyadaki]
    return (f"Narsoft dosyasında {', '.join(eksik)} verisi yok; hafta sonu mesaisi eksik görünebilir. Pazartesi "
            "Narsoft'tan puantajı çekerken tarih aralığını cumartesiden başlatın.") if eksik else None


def _son_narsoft_gunu(ayarlar, gun):
    """gun ve öncesinde verisi olan en son Narsoft günü (bu ay ve önceki iki ayın klasörlerinde) ya da None."""
    ana = Path(ayarlar.deger("Ana Klasör") or "")
    gunler = set()
    ay_basi = gun.replace(day=1)
    for i in range(3):
        g = (ay_basi - timedelta(days=1)).replace(day=1) if i else ay_basi
        ay_basi = g
        gunler |= set(ok.narsoft_gunleri(dosyalar._ay_klasoru_adi(ana, g, ayarlar.deger("Ay Klasörü"))))
    onceki = [g for g in gunler if g <= gun]
    return max(onceki) if onceki else None


def _hesapla_yedekli(ayarlar, gun, an=None):
    try:
        return motor.hesapla(ayarlar, gun, an)
    except EksikDosya as e:
        # İstenen günün verisi yok: elimizdeki en son Narsoft gününü göster (kaç gün geride olursa olsun);
        # ekranda "X tarihli veri yok, en yakın gün Y gösteriliyor" uyarısı çıkar.
        g = _son_narsoft_gunu(ayarlar, gun)
        if g is None:
            raise Hata(422, {"hata": str(e)})
        try:
            return motor.hesapla(ayarlar, g, None)
        except EksikDosya:
            raise Hata(422, {"hata": str(e)})


def get_kadro_gruplari(q):
    """Kadro Grupları ekranı: verideki her departman, kişi sayıları, varsayılan ve seçilen özet grubu."""
    yol = _gerekli_yol()
    ayarlar = ay.yukle(yol)
    s = _hesapla_yedekli(ayarlar, _gun(q.get("gun")))
    secimler = ay.ozet_secimleri(ay.satirlari_oku(yol).get("Departman Gruplama", []))
    deps = {}
    for kisiler in s.kadro_kisileri.values():
        for k in kisiler:
            ad = k["departman"] if k["departman"] != "-" else ""
            d = deps.setdefault(norm(ad), {"departman": ad, "kadrolu": 0, "mevsimlik": 0})
            d["kadrolu" if k["tur"] == "Kadrolu" else "mevsimlik"] += 1
    for n, grup in secimler.items():   # seçimi olup bugün kimsesi olmayan departman da görünsün (geri alınabilsin)
        if n not in deps:
            ham = next(r[0] for r in ay.satirlari_oku(yol)["Departman Gruplama"] if norm(r[0]) == n)
            deps[n] = {"departman": ham, "kadrolu": 0, "mevsimlik": 0}
    liste = []
    for n, d in deps.items():
        varsayilan = ay.varsayilan_ozet(d["departman"]) if d["departman"] else ay.GENEL_YONETIM
        liste.append({**d, "varsayilan": varsayilan, "grup": secimler.get(n) or varsayilan, "elle": n in secimler,
                      "duzenlenebilir": bool(d["departman"])})
    liste.sort(key=lambda d: (not d["duzenlenebilir"], -(d["kadrolu"] + d["mevsimlik"]), norm(d["departman"])))
    return {"gun": f"{s.gun:%d.%m.%Y}", "departmanlar": liste,
            "varsayilan_gruplar": sorted(set(ay.OZET_VARSAYILAN.values()) | {ay.GENEL_YONETIM}, key=norm)}


def post_kadro_gruplari(g):
    atamalar = [(a.get("departman"), a.get("grup")) for a in g.get("atamalar") or [] if a.get("departman")]
    if not atamalar:
        raise Hata(422, {"hata": "Kaydedilecek değişiklik yok."})
    yol = _gerekli_yol()
    ayarlar = ay.yukle(yol)
    veriler = ay.satirlari_oku(yol)
    veriler["Departman Gruplama"] = ay.ozet_atamalarini_uygula(
        veriler.get("Departman Gruplama", []), atamalar, lambda ham: motor._grupla(ayarlar, ham))
    _kaydet(yol, veriler)
    return get_kadro_gruplari({"gun": g.get("gun")})


def get_pano(q):
    """Rapor dosyası yazmadan panonun verisi. Bugünün Narsoft dosyası yoksa son 7 güne geri gider.
    q: gun (YYYY-MM-DD), saat (SS:DD, verilmezse Narsoft dosyasının çekildiği an)."""
    ayarlar = ay.yukle(_gerekli_yol())
    gun = _gun(q.get("gun"))
    an = datetime.combine(gun, time.fromisoformat(q["saat"])) if q.get("saat") else None
    s = _hesapla_yedekli(ayarlar, gun, an)
    gecmis_ = gecmis.bugunu_ekle(gecmis.rapor_gecmisi(cikti_klasoru(ayarlar)), s)
    return {"gun": f"{s.gun:%d.%m.%Y}", "gun_adi": GUN_ADLARI[s.gun.weekday()], "istenen": f"{gun:%d.%m.%Y}",
            "iso": s.gun.isoformat(), "toplam": s.toplam, "kadrolu": s.kadrolu, "mevsimlik": s.mevsimlik,
            "kadro": [{"grup": g, "kadrolu": k, "mevsimlik": m, "kisiler": s.kadro_kisileri.get(g, [])}
                      for g, k, m in s.kadro_ozeti],
            "ik_kaynagi": s.kaynaklar.get("İK Personel Bilgileri") and Path(s.kaynaklar["İK Personel Bilgileri"]).name,
            "trend": [({**t, "geldi": sum(k.durum == MEVCUT for k in s.kisiler if not k.stajyer),
                        "devamsiz": len(s.devamsizlar), "izinli": len(s.izinliler)} if t["kismi"] else t)
                      for t in s.trend],
            "grup_durum": s.grup_durum, "iceride": s.iceride, "devamsiz": len(s.devamsizlar),
            "izinli": len(s.izinliler), "henuz": sum(k.durum == HENUZ for k in s.kisiler), "saat": f"{s.rapor_ani:%H:%M}",
            "plan_notlari": s.plan_notu_kontrol,
            "devamsizlar": [_kisi(k) for k in s.devamsizlar], "gec_girenler": [_kisi(k) for k in s.gec_girenler],
            "izinliler": [_kisi(k) for k in s.izinliler], "gec_esik": s.gec_esik,
            "kisiler": [_kisi(k) for k in s.kisiler],
            "hafta_sonu": [{"iso": t.isoformat(), "gun": f"{t:%d.%m.%Y}", "gun_adi": GUN_ADLARI[t.weekday()],
                            "kisiler": [_kisi(k) for k in s.hafta_sonu.get(t, [])], "plan": s.hafta_sonu_plan.get(t)}
                           for t in sorted(set(s.hafta_sonu) | set(s.hafta_sonu_plan))],
            "hafta_sonu_uyari": _hafta_sonu_uyari(s),
            "kesin_gunler": [{"iso": g["gun"].isoformat(), "gun": f"{g['gun']:%d.%m.%Y}",
                              "gun_adi": GUN_ADLARI[g["gun"].weekday()],
                              "devamsiz_izinli": [_kisi(k) for k in g["devamsiz_izinli"]],
                              "eksik_kart": [_kisi(k) for k in g["eksik_kart"]],
                              "tatil": [{"departman": d, "sayi": n} for d, n in g["tatil"].items()]}
                             for g in s.kesin_gunler],
            "bugun_tatil": [{"departman": d, "sayi": n} for d, n in sorted(
                Counter(k.departman for k in s.kisiler if k.durum in motor.TATIL_KODLARI.values()).items(),
                key=lambda x: -x[1])],
            "aylik": gecmis.aylik_ozet(gecmis_, s.gun),
            "takip": gecmis.takip_listesi(gecmis_, s.gun, s.izin_bakiyeleri),
            **_bakiye_veri(s), "dosyalar": dosyalar.durum(ayarlar, gun)}


def _edge():
    for y in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(y).exists():
            return y
    raise Hata(422, {"hata": "PDF oluşturmak için Microsoft Edge bulunamadı."})


def post_rapor_belgesi(g):
    """Tek dosyalık rapor belgesi (PDF): pano + devamsızlar + aylık görünüm + İK takip + izin bakiyeleri.
    belge.html sayfası yerel Edge ile (görünmez) PDF'e yazdırılır; veri bilgisayardan çıkmaz."""
    import subprocess
    import tempfile
    ayarlar = ay.yukle(_gerekli_yol())
    gun = _gun(g.get("gun"))
    klasor = cikti_klasoru(ayarlar)
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / f"{gun:%Y-%m-%d}-puantaj-rapor-belgesi.pdf"
    if hedef.exists() and not g.get("uzerine_yaz"):
        raise Hata(409, {"var": True, "hata": f"{gun:%d.%m.%Y} tarihli rapor belgesi zaten var."})
    adres = f"http://127.0.0.1:{Durum.port}/belge.html?gun={gun.isoformat()}" + (f"&saat={g['saat']}" if g.get("saat") else "")
    with tempfile.TemporaryDirectory() as profil:
        gecici = Path(profil) / "belge.pdf"
        try:
            subprocess.run([_edge(), "--headless=new", "--disable-gpu", f"--user-data-dir={profil}", "--no-pdf-header-footer",
                            "--virtual-time-budget=20000", "--run-all-compositor-stages-before-draw",
                            f"--print-to-pdf={gecici}", adres],
                           timeout=90, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise Hata(500, {"hata": "PDF oluşturma zaman aşımına uğradı."})
        if not gecici.exists() or gecici.stat().st_size < 2000:
            raise Hata(500, {"hata": "PDF oluşturulamadı."})
        try:
            tasinan = yedek.eskiye_tasi(hedef)  # eski belge silinmez, eski/yedek klasörüne taşınır
            try:
                hedef.write_bytes(gecici.read_bytes())
            except OSError:
                hedef.unlink(missing_ok=True)
                if tasinan:
                    tasinan.replace(hedef)  # yenisi yazılamadıysa eskisi yerine döner
                raise
        except PermissionError:
            raise Hata(423, {"hata": f"{hedef.name} açık olduğu için yazılamadı, lütfen kapatıp tekrar deneyin."})
    Durum.son_belge = hedef
    if g.get("ac", True):
        os.startfile(hedef)
    return {"yol": str(hedef), "ad": hedef.name}


YEDEK_SURELERI = {"30": 30, "90": 90, "180": 180, "tumu": None}


def _eski_klasorleri():
    """Yalnızca uygulamanın kendi yazdığı eski/ ve eski/yedek/ klasörleri (başka 'eski' klasörlerine dokunulmaz)."""
    yol = _gerekli_yol()
    ayarlar = ay.yukle(yol)
    return yedek.eski_klasorleri(ayarlar.deger("Ana Klasör"), cikti_klasoru(ayarlar), Path(yol).parent)


def get_guncelleme(_):
    """Ayarlar > Güncelleme kartı: kullanılan sürüm ve geri dönülebilecek eski sürümler."""
    return {"surum": SURUM, "yedekler": guncelleme.yedekler()[:5], "gelistirme": guncelleme._gelistirme_mi(guncelleme.PROJE)}


def post_guncelleme_denetle(_):
    try:
        return guncelleme.denetle()
    except guncelleme.GuncellemeHatasi as e:
        raise Hata(502, {"hata": str(e)})


def post_guncelleme_uygula(_):
    try:
        return {"surum": guncelleme.indir_ve_kur()}
    except guncelleme.GuncellemeHatasi as e:
        raise Hata(422, {"hata": str(e)})


def post_guncelleme_geri_al(_):
    try:
        return {"surum": guncelleme.geri_al()}
    except guncelleme.GuncellemeHatasi as e:
        raise Hata(422, {"hata": str(e)})


# Başarılı olursa yanıttan sonra uygulamayı yeni kodla yeniden başlatan istekler
YENIDEN_BASLATAN = {"/api/guncelleme/uygula": post_guncelleme_uygula, "/api/guncelleme/geri-al": post_guncelleme_geri_al}


def get_yedekler(_):
    """Dosyalar sayfasındaki yedek özeti: toplam ve her süre seçeneği için silinecek miktar."""
    return {**yedek.ozetler(_eski_klasorleri(), YEDEK_SURELERI), "saklama_gun": yedek.SAKLAMA_GUN}


def post_yedek_bosalt(g):
    """{sure: 30|90|180|tumu}. Yalnızca 'eski' klasörlerindeki dosyaları siler; kullanılan dosyalara dokunmaz."""
    sure = str(g.get("sure"))
    if sure not in YEDEK_SURELERI:
        raise Hata(400, {"hata": "Geçersiz süre."})
    k = _eski_klasorleri()
    sonuc = yedek.bosalt(k, YEDEK_SURELERI[sure])
    return {**sonuc, **get_yedekler(None)}


def post_dosya_kaldir(g):
    """{tur, gun}. Kartta bağlı dosyayı 'eski' klasörüne taşır (silmez)."""
    ayarlar = ay.yukle(_gerekli_yol())
    gun = _gun(g.get("gun"))
    try:
        ad = dosyalar.kaldir(ayarlar, g.get("tur"), gun)
    except dosyalar.DosyaHatasi as e:
        raise Hata(422, {"hata": str(e)})
    return {"kaldirilan": ad, "dosyalar": dosyalar.durum(ayarlar, gun)}


def get_dosyalar(q):
    return dosyalar.durum(ay.yukle(_gerekli_yol()), _gun(q.get("gun")))


def post_dosya_yukle(g):
    """{tur, ad, icerik: base64, gun}. Dosyayı doğrulayıp doğru klasöre koyar, eskisini eski/ altına taşır."""
    try:
        icerik = base64.b64decode(g.get("icerik") or "", validate=True)
    except ValueError:
        raise Hata(400, {"hata": "Dosya içeriği okunamadı."})
    try:
        sonuc = dosyalar.yukle(ay.yukle(_gerekli_yol()), g.get("tur"), g.get("ad"), icerik, g.get("degisme"))
    except dosyalar.DosyaHatasi as e:
        govde = {"hata": str(e)}
        if e.oneri_tur:
            govde.update(oneri_tur=e.oneri_tur, oneri_etiket=dosyalar.TURLER[e.oneri_tur][0])
        raise Hata(422, govde)
    if g.get("tur") == "narsoft" and g.get("gun") and sonuc["gunler"] and g["gun"] not in sonuc["gunler"]:
        ilk, son = (date.fromisoformat(sonuc["gunler"][i]) for i in (0, -1))
        sonuc["uyari"] = (f"Dikkat: bu dosyada {ilk:%d.%m}–{son:%d.%m.%Y} günlerinin verisi var, "
                          f"{_gun(g['gun']):%d.%m.%Y} için rapor bu dosyayla üretilemez. Rapor ekranında tarihi "
                          f"{son:%d.%m.%Y} seçin ya da Narsoft'tan bugünün dosyasını çekip yükleyin.")
    return {**sonuc, "dosyalar": get_dosyalar(g)}


GET = {"/api/baslangic": get_baslangic, "/api/kaynaklar": get_kaynaklar, "/api/adlar": get_adlar, "/api/kadro-adlari": get_kadro_adlari,
       "/api/tablo": get_tablo, "/api/gorev": get_gorev, "/api/notlar": get_notlar, "/api/pano": get_pano, "/api/dosyalar": get_dosyalar,
       "/api/cikislar": get_cikislar, "/api/sgk": get_sgk, "/api/yedekler": get_yedekler,
       "/api/kadro-gruplari": get_kadro_gruplari, "/api/guncelleme": get_guncelleme}
POST = {"/api/guncelleme/denetle": post_guncelleme_denetle, "/api/ayarlar-dosyasi": post_ayarlar_dosyasi, "/api/rapor": post_rapor, "/api/tablo": post_tablo,
        "/api/genel": post_genel, "/api/gorev": post_gorev, "/api/ac": post_ac, "/api/notlar": post_notlar,
        "/api/not-sil": post_not_sil, "/api/dosya-yukle": post_dosya_yukle, "/api/rapor-belgesi": post_rapor_belgesi,
        "/api/izin-hareket": post_izin_hareket, "/api/izin-hareket-sil": post_izin_hareket_sil,
        "/api/cikis": post_cikis, "/api/cikis-sil": post_cikis_sil,
        "/api/sgk-kaydet": post_sgk_kaydet, "/api/sgk-sil": post_sgk_sil,
        "/api/izin-hareket-toplu": post_izin_hareket_toplu, "/api/izin-hareket-dahil": post_izin_hareket_dahil,
        "/api/cikis-toplu": post_cikis_toplu, "/api/sgk-toplu": post_sgk_toplu,
        "/api/yedek-bosalt": post_yedek_bosalt, "/api/dosya-kaldir": post_dosya_kaldir,
        "/api/kadro-gruplari": post_kadro_gruplari}


# ----------------------------------------------------------------- HTTP
class Isleyici(BaseHTTPRequestHandler):
    server_version = "ZeytursanPuantaj"

    def log_message(self, *_):  # pythonw altında konsol yok
        pass

    def _yanit(self, kod, govde, tur="application/json; charset=utf-8", ek=None):
        veri = json.dumps(govde, ensure_ascii=False).encode() if tur.startswith("application/json") else govde
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (ek or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(veri)

    def _guvenli_mi(self):
        # Başka bir sitenin tarayıcı üzerinden bu sunucuya istek atmasını engeller (DNS rebinding / CSRF).
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _calistir(self, fn, arg):
        try:
            self._yanit(200, fn(arg))
        except Hata as h:
            self._yanit(h.kod, h.govde)
        except Exception as e:
            self._yanit(500, {"hata": f"Beklenmeyen hata: {type(e).__name__}: {e}"})

    def do_GET(self):
        if not self._guvenli_mi():
            return self._yanit(403, {"hata": "Yasak"})
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in GET:
            return self._calistir(GET[url.path], q)
        if url.path == "/api/indir":
            if not Durum.son_rapor or not Durum.son_rapor.exists():
                return self._yanit(404, {"hata": "Rapor yok."})
            ad = Durum.son_rapor.name
            return self._yanit(200, Durum.son_rapor.read_bytes(),
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               {"Content-Disposition": f'attachment; filename="{ad}"'})
        ad = "index.html" if url.path in ("/", "") else url.path.lstrip("/")
        dosya = (DOSYALAR / ad).resolve()
        if DOSYALAR not in dosya.parents or not dosya.is_file():
            return self._yanit(404, {"hata": "Bulunamadı"})
        tur = mimetypes.guess_type(dosya.name)[0] or "application/octet-stream"
        if tur.startswith("text/") or tur.endswith("javascript"):
            tur += "; charset=utf-8"
        self._yanit(200, dosya.read_bytes(), tur)

    def do_POST(self):
        if not self._guvenli_mi() or self.headers.get("X-Puantaj") != "1":
            return self._yanit(403, {"hata": "Yasak"})
        url = urlparse(self.path)
        try:
            govde = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._yanit(400, {"hata": "Geçersiz istek"})
        if url.path == "/api/kapat":
            self._yanit(200, {})
            return threading.Thread(target=self.server.shutdown, daemon=True).start()
        if url.path in YENIDEN_BASLATAN:
            with YAZMA_KILIDI:
                try:
                    sonuc = YENIDEN_BASLATAN[url.path](govde)
                except Hata as h:
                    return self._yanit(h.kod, h.govde)
                except Exception as e:
                    return self._yanit(500, {"hata": f"Beklenmeyen hata: {type(e).__name__}: {e}"})
                self._yanit(200, sonuc)
            guncelleme.yeniden_baslat(Durum.port)
            return threading.Thread(target=self.server.shutdown, daemon=True).start()
        if url.path in POST:
            # Kayıtlar sırayla işlenir: iki sekmeden aynı anda yapılan kayıtlarda biri diğerini ezmesin
            with YAZMA_KILIDI:
                return self._calistir(POST[url.path], govde)
        self._yanit(404, {"hata": "Bulunamadı"})


def _on_yukle():
    """Açılışta Excel'leri arka planda bir kez okur (önbelleğe alır); ilk ekran beklemeden açılır."""
    try:
        get_pano({})
        get_dosyalar({})
    except Exception:
        pass  # dosya eksikse vb. ekran açılınca zaten gösterilir


def calistir(port: int, ayarlar=None, tarayici_ac=True):
    """Sunucuyu başlatır (kapatılana kadar bekler)."""
    if ayarlar:
        Durum.ayarlar_yolu = Path(ayarlar).resolve()
    Durum.port = port
    sunucu = ThreadingHTTPServer(("127.0.0.1", port), Isleyici)
    if tarayici_ac:
        threading.Timer(0.3, webbrowser.open, (f"http://127.0.0.1:{port}",)).start()
    threading.Thread(target=_on_yukle, daemon=True).start()
    try:
        sunucu.serve_forever()
    finally:
        sunucu.server_close()
