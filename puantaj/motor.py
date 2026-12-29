"""Eşleştirme, durum sınıflandırma ve hesaplamalar (ADIM 3-5)."""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from . import izin as izin_mod
from . import okuyucular as ok
from .ayarlar import IZIN_KATEGORILERI, YENI_GIRIS_TURLERI, Ayarlar, gecerli_mi
from .metin import (GUN_ADLARI, baslik_harf, bos_mu, dk_metin, norm, saat_dk,
                    tarih_metin, vardiya_ayristir, vardiya_etiketi)

MEVCUT = "MEVCUT"
DEVAMSIZ = "DEVAMSIZ"
HENUZ = "Vardiyası Henüz Başlamadı"
STAJYER = "Lise Stajyeri (Devamsızlığa Dahil Değil)"
NARSOFT_STAJYER = "Stajyer (Devamsızlığa Dahil Değil)"  # Kadro Adı Ayarlar'daki hariç kadrolardan biri
CIKIS_GUNU = "İşten Çıkış (Son Gün)"                    # İşten Çıkışlar'daki tarih bugün ve giriş yok
TATIL_KODLARI = {"HAFTA TATILI": "HAFTA TATİLİ", "CUMARTESI": "CUMARTESİ"}

# Narsoft durum kodu (norm) -> izin kategorisi
IZIN_KODLARI = {
    "ISTIRAHAT": "Raporlu (Sağlık Raporu)", "RAPORLU": "Raporlu (Sağlık Raporu)",
    "IS KAZASI": "Raporlu (İş Kazası)", "ANALIK": "Doğum İzni", "YILLIK": "Yıllık İzin",
    "UCRSIZ": "Ücretsiz İzin", "UCRTLI": "Ücretli İzin", "UCRETLI": "Ücretli İzin",
    "GOREVLI": "Görevli İzinli", "GOREV": "Görevli İzinli",
    "EVLENME": "Evlilik İzni",
}


@dataclass
class Kisi:
    ad: str                     # rapordaki görünen ad (Title Case)
    anahtar: str                # norm ad
    departman: str
    vardiya: tuple | None
    giris: int | None
    cikis: int | None
    durum: str
    aciklama: str = "-"
    izin: str | None = None     # izin kategorisi (Raporlu-İzinli sekmesi için)
    stajyer: bool = False
    saatlik_izin: tuple = ()    # Narsoft 'SAATLİK İZİN' aralıkları: ((baş dk, bitiş dk), ...)

    @property
    def vardiya_etiketi(self):
        return vardiya_etiketi(self.vardiya)

    @property
    def iceride(self):
        return self.durum == MEVCUT and self.giris is not None and self.cikis is None

    @property
    def gecikme(self):
        if self.durum != MEVCUT or self.giris is None or self.vardiya is None:
            return None
        if any(bas <= self.vardiya[0] + 15 and bit >= self.giris - 15 for bas, bit in self.saatlik_izin):
            return None  # vardiya başını kapsayan saatlik izin: geç giriş sayılmaz
        # Gece yarısı: 00:00 vardiyasına 23:33'te okutan 27 dk ERKEN gelmiştir (1413 dk geç değil). 12 saatten fazla
        # "geç" görünen giriş önceki akşamdan yapılmış erken giriştir -> negatif (erken) değer.
        fark = (self.giris - self.vardiya[0]) % 1440
        return fark - 1440 if fark > 720 else fark


@dataclass
class Sonuc:
    gun: date
    rapor_ani: datetime
    kisiler: list
    kadrolu: int
    mevsimlik: int
    gec_esik: int
    notlar: list = field(default_factory=list)
    kaynaklar: dict = field(default_factory=dict)
    hafta_sonu: dict = field(default_factory=dict)   # date -> [Kisi]
    hafta_sonu_plan: dict = field(default_factory=dict)  # date -> {plan_dosyasi, planli, plansiz} (_hafta_sonu_plani)
    kadro_ozeti: list = field(default_factory=list)  # [(özet grup, kadrolu, mevsimlik)] çok kalabalıktan aza
    izin_bakiyeleri: list = field(default_factory=list)  # mavi yaka yıllık izin kayıtları (okuyucular.izin_bakiyesi_oku)
    izin_kaynagi: Path | None = None
    izin_bakiye_tarihi: date | None = None              # Excel bakiyesinin geçerli olduğu gün (izin.bakiye_tarihi)
    izin_oto: dict = field(default_factory=dict)        # personel listelerinden otomatik eklenen / çıkarılanlar
    izin_duzen_kaynagi: Path | None = None              # haftada 5 gün çalışanlar listesi (izin gün hesabı)
    kadro_kisileri: dict = field(default_factory=dict)  # özet grup -> [{ad, departman, tur}]
    plan_notu_kontrol: list = field(default_factory=list)  # [{ad, metin, oneri}] vardiya listesinde izin/rapor yazan, Narsoft'ta kodu olmayan
    grup_durum: dict = field(default_factory=dict)      # özet grup -> {iceride, cikti, devamsiz, izinli, henuz, diger}
    trend: list = field(default_factory=list)           # Narsoft dosyasındaki günler -> günlük sayım
    kesin_gunler: list = field(default_factory=list)    # rapor gününden önceki tamamlanmış günler (_kesin_gunler)

    def izin_departman_ozeti(self):
        """[(departman, kişi, toplam hakedilen, kullanılan, kalan, eksi bakiyeli kişi)] kalan bakiyesi çoktan aza."""
        ozet = {}
        for k in self.izin_bakiyeleri:
            d = ozet.setdefault(k["departman"], [0, 0.0, 0.0, 0.0, 0])
            d[0] += 1
            d[1] += k["toplam"]
            d[2] += k["kullanilan"]
            d[3] += k["kalan"]
            d[4] += k["kalan"] < 0
        return sorted(((dep, *v) for dep, v in ozet.items()), key=lambda x: (-x[4], norm(x[0])))

    @property
    def toplam(self):
        return self.kadrolu + self.mevsimlik

    @property
    def iceride(self):
        return sum(k.iceride for k in self.kisiler)

    @property
    def devamsizlar(self):
        return [k for k in self.kisiler if k.durum == DEVAMSIZ]

    @property
    def gec_girenler(self):
        gec = [k for k in self.kisiler if k.gecikme is not None and self.gec_esik <= k.gecikme <= 300]
        return sorted(gec, key=lambda k: -k.gecikme)

    @property
    def izinliler(self):
        sira = {k: i for i, k in enumerate(IZIN_KATEGORILERI)}
        return sorted([k for k in self.kisiler if k.izin],
                      key=lambda k: (sira.get(k.izin, 99), norm(k.departman), norm(k.ad)))

    def vardiya_bazinda_devamsizlik(self):
        sayac = {}
        for k in self.devamsizlar:
            sayac[k.vardiya] = sayac.get(k.vardiya, 0) + 1
        return [(vardiya_etiketi(v), n) for v, n in
                sorted(sayac.items(), key=lambda x: (x[0] is None, x[0] or (0, 0)))]

    def izin_ozeti(self):
        sayac = {}
        for k in self.izinliler:
            sayac[k.izin] = sayac.get(k.izin, 0) + 1
        return [(kat, sayac[kat]) for kat in IZIN_KATEGORILERI if sayac.get(kat)] + \
               [(kat, n) for kat, n in sayac.items() if kat not in IZIN_KATEGORILERI]

    def departman_devamsizlik(self):
        toplam, devamsiz = {}, {}
        for k in self.kisiler:
            if k.stajyer:
                continue
            toplam[k.departman] = toplam.get(k.departman, 0) + 1
            if k.durum == DEVAMSIZ:
                devamsiz[k.departman] = devamsiz.get(k.departman, 0) + 1
        satirlar = [(d, toplam[d], n, round(100 * n / toplam[d], 1)) for d, n in devamsiz.items()]
        return sorted(satirlar, key=lambda x: (-x[2], -x[3], norm(x[0])))

    def departman_iceride(self):
        sayac = {}
        for k in self.kisiler:
            if k.iceride:
                sayac[k.departman] = sayac.get(k.departman, 0) + 1
        return sorted(sayac.items(), key=lambda x: (-x[1], norm(x[0])))


def _grupla(ayarlar: Ayarlar, departman) -> str:
    if bos_mu(departman):
        return "Belirsiz"
    return ayarlar.gruplama.get(norm(departman), baslik_harf(departman))


_SAAT_ARALIGI = re.compile(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*-\s*(\d{1,2}):(\d{2})")


def saatlik_izin(durum) -> tuple:
    """'SAATLİK İZİN (UCRTLI - 08:00:00 - 09:05:00) (...)' -> ((480, 545), ...). Saatlik izin değilse ()."""
    if not norm(durum).startswith("SAATLIK"):
        return ()
    return tuple((int(a) * 60 + int(b), int(c) * 60 + int(d)) for a, b, c, d in _SAAT_ARALIGI.findall(str(durum)))


def saatlik_izin_metni(araliklar) -> str:
    return "Saatlik izin " + ", ".join(f"{dk_metin(a)}–{dk_metin(b)}" for a, b in araliklar)


def plan_aciklama_turu(metin) -> str | None:
    """Vardiya listesindeki açıklamanın (RAPORLU, İZİNLİ...) karşılığı olabilecek izin türü. Durumu DEĞİŞTİRMEZ;
    yalnızca 'kontrol edin' uyarısı ve Günün Notları önerisi için kullanılır (durum Narsoft puantajından belirlenir)."""
    n = norm(metin)
    if "RAPOR" in n:
        return "Raporlu (İş Kazası)" if "KAZA" in n else "Raporlu (Sağlık Raporu)"
    if "UCRETSIZ" in n or "UCRSIZ" in n:
        return "Ücretsiz İzin"
    if "IZIN" in n:
        return "Yıllık İzin"
    return None


def _narsoft_satirlari(df, gun):
    """T günü için kişi başına tek satır: giriş saati olan satır önceliklidir."""
    kisiler = {}
    for _, s in df[df["_tarih"] == gun].iterrows():
        ad = f"{s.get('Adı') or ''} {s.get('Soyadı') or ''}".strip()
        if bos_mu(ad):
            continue
        anahtar = norm(ad)
        if anahtar not in kisiler or (saat_dk(s.get("Giriş Saat1")) is not None
                                      and saat_dk(kisiler[anahtar].get("Giriş Saat1")) is None):
            kisiler[anahtar] = s
    return kisiler


STANDART_VARDIYALAR = [(0, 480), (480, 960), (480, 1080), (960, 0)]


def _fiili_vardiya(df, anahtar, kosul):
    """`kosul` tarihlerinden en sonuncu tam (giriş+çıkış) güne en yakın standart vardiya; uymuyorsa None."""
    def fark(a, b):
        d = abs(a - b) % 1440
        return min(d, 1440 - d)

    gecmis = df[df["_tarih"].map(kosul) & ((df["Adı"].fillna("") + " " + df["Soyadı"].fillna("")).map(norm) == anahtar)]
    for _, s in gecmis.sort_values("_tarih", ascending=False).iterrows():
        giris, cikis = saat_dk(s.get("Giriş Saat1")), saat_dk(s.get("Çıkış Saat1"))
        if giris is None or cikis is None:
            continue
        maliyet, vardiya = min((fark(giris, v[0]) + fark(cikis, v[1]), v) for v in STANDART_VARDIYALAR)
        return vardiya if maliyet <= 120 else None
    return None


def _vardiya_tahmin(df, gun, anahtar, kadro):
    """Planda olmayan kişinin vardiyası: T'den önceki son tam güne en yakın standart vardiya.

    Uyan vardiya yoksa Beyaz Yaka için 08:00-18:00, diğerleri için None.
    """
    vardiya = _fiili_vardiya(df, anahtar, lambda t: t is not None and t < gun)
    return vardiya or ((480, 1080) if "BEYAZ" in norm(kadro) else None)


def _dunku_vardiya(df, gun, anahtar):
    """Dün (aynı plan haftası içinde) fiilen çalışılan standart vardiya; yoksa None."""
    dun = gun - timedelta(days=1)
    if dun.isocalendar()[:2] != gun.isocalendar()[:2]:
        return None  # pazartesi: geçen haftanın vardiyası yeni planın yerine geçmez
    return _fiili_vardiya(df, anahtar, lambda t: t == dun)


def hesapla(ayarlar: Ayarlar, gun: date, rapor_ani: datetime | None = None) -> Sonuc:
    notlar, kaynaklar = [], {}

    ana = Path(ayarlar.deger("Ana Klasör"))
    if not ana.is_dir():
        raise ok.EksikDosya(f"Ana klasör bulunamadı: {ana}")
    ay = ok.ay_klasoru(ana, gun, ayarlar.deger("Ay Klasörü"))
    plan_yolu = ok.gunun_plani(ana, ay, gun)  # geçmiş bir gün yeniden üretilirse o haftanın planı
    plan = ok.vardiya_plani_oku(plan_yolu)
    narsoft_yolu, narsoft = ok.narsoft_bul(ay, gun)
    if rapor_ani is None:
        # Saat verilmezse veri, Narsoft dosyasının çekildiği an itibarıyla değerlendirilir
        cekim = datetime.fromtimestamp(Path(narsoft_yolu).stat().st_mtime)
        if cekim.date() == gun:
            rapor_ani = cekim
        else:
            # Dosya sonradan kopyalanmış/yüklenmiş: T dosyanın son günüyse çekim saati verideki son okutmalardan bulunur
            son_gun = max((t for t in narsoft["_tarih"] if t is not None), default=gun)
            tahmin = _cekim_saati(narsoft, gun) if son_gun == gun else None
            rapor_ani = (datetime.combine(gun, datetime.min.time()) + timedelta(minutes=tahmin)
                         if tahmin is not None else datetime.now())
    simdi = rapor_ani.hour * 60 + rapor_ani.minute if rapor_ani.date() == gun else 24 * 60
    kaynaklar.update({"Vardiya planı": plan_yolu, "Narsoft puantaj": narsoft_yolu})

    gunluk = [d for d in ayarlar.duzeltmeler if d["tarih"] == gun]
    ayrilanlar = {norm(d["ad"]) for d in gunluk if d["islem"] == "AYRILDI"}
    # İşten Çıkışlar: çıkış tarihi (son çalışma günü) geçmişse kişi hiç sayılmaz; o gün gelmezse devamsız sayılmaz
    ayrilanlar |= {a for a, c in ayarlar.cikislar.items() if c["tarih"] < gun}
    cikis_gunu = {a for a, c in ayarlar.cikislar.items() if c["tarih"] == gun}
    duzeltme = {}
    for d in gunluk:
        duzeltme.setdefault(norm(d["ad"]), []).append(d)

    # --- Personel sayıları -------------------------------------------------------
    perlist_yolu, kadrolular = ok.perlist_oku(ana, ayarlar.haric_kadrolar())
    mevsimlik_yolu, mevsimlikler = ok.mevsimlik_oku(ana)
    # Günün Notları > Yeni işe giriş: listeye girene kadar giriş tarihinden itibaren türüne göre sayılır.
    # Kişi listede zaten varsa (ad eşleşmesi) dokunulmaz, iki kez sayılmaz.
    yeni_giris = {a: y for a, y in ayarlar.yeni_girisler.items() if y["bas"] <= gun and a not in ayrilanlar}
    if yeni_giris:  # okuyucuların önbelleğindeki sözlükler değişmesin
        kadrolular = dict(kadrolular) if kadrolular is not None else None
        mevsimlikler = dict(mevsimlikler) if mevsimlikler is not None else None
    for a, y in yeni_giris.items():
        if a in (kadrolular or {}) or a in (mevsimlikler or {}) or a in ayarlar.ek_mevsimlik:
            continue
        hedef = kadrolular if y["tur"] == "KADROLU" else mevsimlikler
        if hedef is not None:
            hedef[a] = y["ad"]
    if any(y["bas"] == gun for y in yeni_giris.values()):
        notlar.append("Bugün işe başlayanlar (Günün Notları): " + ", ".join(
            f"{baslik_harf(y['ad'])} ({YENI_GIRIS_TURLERI[y['tur']]}, {y['departman']})"
            for y in yeni_giris.values() if y["bas"] == gun) + ".")
    if kadrolular is None:
        kadrolu_sayi = int(ayarlar.deger("Varsayılan Kadrolu Sayısı", 0))
        notlar.append(f"PERLİST dosyası bulunamadı; Kadrolu sayısı için son bilinen değer ({kadrolu_sayi}) kullanıldı.")
    else:
        kaynaklar["PERLİST"] = perlist_yolu
        kadrolu_sayi = len(set(kadrolular) - set(ayarlar.stajyerler) - ayrilanlar)
    if mevsimlikler is None:
        mevsimlik_sayi = int(ayarlar.deger("Varsayılan Mevsimlik Sayısı", 0))
        notlar.append(f"MEVSİMLİK ÇALIŞMA LİSTESİ bulunamadı; Mevsimlik sayısı için son bilinen değer "
                      f"({mevsimlik_sayi}) kullanıldı.")
    else:
        kaynaklar["Mevsimlik listesi"] = mevsimlik_yolu
        mevsimlik_sayi = len((set(mevsimlikler) | set(ayarlar.ek_mevsimlik)) - set(ayarlar.stajyerler) - ayrilanlar)
    bilinenler = set(kadrolular or {}) | set(mevsimlikler or {}) | set(ayarlar.ek_mevsimlik)

    # --- Kişi bazında sınıflandırma ----------------------------------------------
    vardiya_ist = [v for v in ayarlar.vardiya_istisnalari if gecerli_mi(v, gun)]
    izin_kay = {norm(k["ad"]): k for k in ayarlar.izin_kayitlari if gecerli_mi(k, gun)}
    eslesmeyen, listede_olmayan, teyit, uygulanan_ist, duzeltme_notlari, plan_kontrol = [], [], [], [], [], []
    plan_disi = []
    elle_vardiya = {norm(v["ad"]) for v in vardiya_ist} | {norm(d["ad"]) for d in gunluk if d["islem"] == "VARDIYA"}
    henuz_sayisi = 0
    cikis_notlari = []
    haric_kadro = ayarlar.haric_kadrolar()  # Ayarlar > Devamsızlığa Dahil Olmayan Kadrolar
    kisiler = []

    for anahtar, s in _narsoft_satirlari(narsoft, gun).items():
        if anahtar in ayrilanlar:
            continue
        p = plan.get(anahtar) or plan.get(anahtar.replace(" ", ""))
        sabit, staj, izin_k = ayarlar.sabit_departman.get(anahtar), ayarlar.stajyerler.get(anahtar), izin_kay.get(anahtar)
        ad = baslik_harf(p["ad"] if p else f"{s.get('Adı')} {s.get('Soyadı')}")
        plan_aciklama = None
        # Narsoft'ta Kadro Adı 'Stajyer' olanlar da (lise stajyeri listesinde olmasalar bile) devamsızlığa girmez
        n_staj = not staj and norm(s.get("Kadro Adı")) in haric_kadro

        if sabit:
            departman, vardiya = _grupla(ayarlar, sabit["departman"] or s.get("Departman Adı")), sabit["vardiya"]
        elif p:
            departman = _grupla(ayarlar, p["departman"] or s.get("Departman Adı"))
            vardiya = vardiya_ayristir(p["vardiya_metni"])
            if vardiya is None and p["vardiya_metni"]:
                # Plandaki açıklama (İZİNLİ, RAPORLU vb.) dikkate alınmaz: durum puantajdan (Narsoft), vardiya da
                # önceki günlerin giriş-çıkışından belirlenir
                vardiya = _vardiya_tahmin(narsoft, gun, anahtar, s.get("Kadro Adı"))
                plan_aciklama = p["vardiya_metni"]
            elif vardiya and saat_dk(s.get("Giriş Saat1")) is None and anahtar not in elle_vardiya:
                # Bu haftanın planındaki vardiya esastır (İK'nın uygulaması); dün farklı vardiyada çalıştıysa
                # yalnızca 'planı teyit edin' uyarısı verilir
                dunku = _dunku_vardiya(narsoft, gun, anahtar)
                if dunku and dunku[0] != vardiya[0]:
                    plan_disi.append(f"{ad} (plan {vardiya_etiketi(vardiya)}, dün {vardiya_etiketi(dunku)})")
        elif anahtar in yeni_giris:
            y = yeni_giris[anahtar]
            departman = _grupla(ayarlar, y["departman"] or s.get("Departman Adı"))
            vardiya = y["vardiya"] or _vardiya_tahmin(narsoft, gun, anahtar, s.get("Kadro Adı"))
        elif staj and staj["departman"]:
            departman, vardiya = _grupla(ayarlar, staj["departman"]), staj["vardiya"]
        elif izin_k and izin_k["departman"]:
            departman, vardiya = _grupla(ayarlar, izin_k["departman"]), None
        else:
            departman = _grupla(ayarlar, s.get("Departman Adı"))
            vardiya = _vardiya_tahmin(narsoft, gun, anahtar, s.get("Kadro Adı")) if not staj else None
            if not staj:
                eslesmeyen.append(f"{ad} ({vardiya_etiketi(vardiya)})" if vardiya else ad)

        for v in vardiya_ist:
            if norm(v["ad"]) == anahtar:
                vardiya = v["vardiya"]
                sure = f" ({tarih_metin(v['bit'])} tarihine kadar)" if v["bit"] else ""
                uygulanan_ist.append(f"{ad}: {vardiya_etiketi(vardiya)}{sure}")

        giris, cikis = saat_dk(s.get("Giriş Saat1")), saat_dk(s.get("Çıkış Saat1"))
        kod = norm(s.get("Durum"))
        izin, aciklama, durum = None, "-", None
        gec_nedeni = None
        saatlik = saatlik_izin(s.get("Durum"))
        if saatlik:
            aciklama = saatlik_izin_metni(saatlik)
            kod = "" if giris is not None else "UCRTLI"  # girişi varsa MEVCUT, yoksa ücretli izinli

        for d in duzeltme.get(anahtar, []):
            if d["islem"] == "VARDIYA" and vardiya_ayristir(d["deger"]):
                vardiya = vardiya_ayristir(d["deger"])
                duzeltme_notlari.append(f"{ad}: bugün {vardiya_etiketi(vardiya)} vardiyasında.")
            elif d["islem"] == "MEVCUT":
                giris = saat_dk(d["deger"]) if saat_dk(d["deger"]) is not None else (vardiya[0] if vardiya else 8 * 60)
                cikis = None
                duzeltme_notlari.append(f"{ad}: kart okutmadan içeride, MEVCUT işlendi (giriş {dk_metin(giris)}).")
            elif d["islem"] == "IZIN":
                izin = d["deger"] or "Yıllık İzin"
                aciklama = d["aciklama"] or "-"
                duzeltme_notlari.append(f"{ad}: bugün {izin} olarak işlendi.")
            elif d["islem"] == "GEC":
                # Günün Notları 'Geç geldi': geç giriş listesinde kalır, nedeni açıklamada yazar.
                # Kart okutmadan geldiyse notta yazılan geliş saati giriş sayılır.
                if giris is None and saat_dk(d["deger"]) is not None:
                    giris, cikis = saat_dk(d["deger"]), None
                gec_nedeni = d["aciklama"] or "-"
                if giris is None:
                    duzeltme_notlari.append(f"{ad}: 'Geç geldi' notu var ama Narsoft'ta girişi yok; "
                                            "Günün Notları'nda geliş saatini yazın.")

        if staj or n_staj:
            durum = MEVCUT if giris is not None else (STAJYER if staj else NARSOFT_STAJYER)
        elif anahtar in cikis_gunu and giris is None:
            durum = CIKIS_GUNU
            cikis_notlari.append(ad)
        elif giris is not None:
            durum, izin = MEVCUT, None
        elif izin:
            durum = izin
        elif izin_k:
            izin, aciklama = izin_k["durum"], izin_k["aciklama"] or "-"
            durum = izin
        elif cikis is not None and not kod:
            durum = MEVCUT
            teyit.append(f"{ad} ({dk_metin(cikis)} çıkış)")
        elif kod in TATIL_KODLARI:
            durum = TATIL_KODLARI[kod]
        else:
            if kod in IZIN_KODLARI:  # puantajdaki izin/rapor kodu esastır; vardiyası başlamamış olsa da izinlidir
                izin = IZIN_KODLARI[kod]
                durum = izin
            elif vardiya is not None and vardiya[0] > simdi:
                durum = HENUZ
                henuz_sayisi += 1
            elif kod in ("", "DEVAMSIZ"):
                durum = DEVAMSIZ
            else:
                durum = str(s.get("Durum")).strip()

        if gec_nedeni and durum == MEVCUT:
            aciklama = f"Geç geldi: {gec_nedeni}" + (f" · {aciklama}" if aciklama not in ("-", "") else "")
        oneri = plan_aciklama_turu(plan_aciklama) if plan_aciklama else None
        if oneri and durum in (DEVAMSIZ, HENUZ):
            aciklama = f"Vardiya listesinde: {plan_aciklama}"
            plan_kontrol.append({"ad": ad, "metin": plan_aciklama, "oneri": oneri})

        if staj or norm(s.get("Kadro Adı")) in haric_kadro:
            pass  # stajyerler personel sayısına zaten dahil değil
        elif anahtar not in bilinenler:
            listede_olmayan.append(ad)

        kisiler.append(Kisi(ad=ad, anahtar=anahtar, departman=departman, vardiya=vardiya, giris=giris,
                            cikis=cikis, durum=durum, aciklama=aciklama, izin=None if n_staj else izin,
                            stajyer=bool(staj) or n_staj, saatlik_izin=saatlik))

    kisiler.sort(key=lambda k: (norm(k.departman), norm(k.ad)))

    # --- Notlar ------------------------------------------------------------------
    plan_pzt = ok.plan_pazartesi(Path(plan_yolu))
    if plan_pzt and plan_pzt != gun - timedelta(days=gun.weekday()):
        notlar.append(f"DİKKAT: {gun.isocalendar().week}. hafta vardiya planı bulunamadı, {plan_pzt:%d.%m.%Y} haftasının "
                      f"planı kullanıldı ({Path(plan_yolu).name}). Bu haftanın planını Dosyalar sayfasından yükleyin.")
    if cikis_notlari:
        notlar.append("Bugün son çalışma günü olan (İşten Çıkışlar) ve gelmeyenler, devamsız sayılmadı: "
                      + ", ".join(cikis_notlari) + ".")
    if henuz_sayisi:
        notlar.append(f"{henuz_sayisi} kişinin vardiyası rapor saatinde ({dk_metin(simdi % 1440)}) henüz başlamadığı "
                      "için devamsızlığa dahil edilmedi.")
    if plan_disi:
        notlar.append("Dün planındakinden farklı vardiyada çalışanlar (bugün plandaki vardiya esas alındı), "
                      "lütfen planı teyit ediniz: " + ", ".join(plan_disi) + ".")
    if uygulanan_ist:
        notlar.append("Vardiya istisnası uygulananlar: " + "; ".join(uygulanan_ist) + ".")
    notlar.extend(duzeltme_notlari)
    if plan_kontrol:
        notlar.append("Vardiya listesinde izin/rapor yazan ama Narsoft'ta kodu olmayanlar Narsoft'a göre değerlendirildi; "
                      "doğruysa Günün Notları'ndan izin/rapor girin: "
                      + ", ".join(f"{x['ad']} (\"{x['metin']}\")" for x in plan_kontrol) + ".")
    if teyit:
        notlar.append("Giriş kaydı olmadan çıkış kaydı olan (gece vardiyası olabilir) ve MEVCUT işlenen kişiler, "
                      "lütfen teyit ediniz: " + ", ".join(teyit) + ".")
    stajyerler = [k.ad for k in kisiler if k.stajyer]
    if stajyerler:
        notlar.append("Stajyerler (devamsızlığa ve personel sayısına dahil değil): " + ", ".join(stajyerler) + ".")
    if eslesmeyen:
        notlar.append(f"Vardiya planında eşleşmeyen Narsoft kayıtları ({len(eslesmeyen)} kişi, departman Narsoft'tan "
                      "alındı, vardiya önceki günün giriş-çıkışından tahmin edildi): " + ", ".join(eslesmeyen) + ".")
    if listede_olmayan:
        notlar.append(f"PERLİST/MEVSİMLİK listesinde bulunmayanlar ({len(listede_olmayan)} kişi, toplam personel "
                      "sayısına dahil edilmedi): " + ", ".join(listede_olmayan) + ".")
    notlar.append("Veri kaynağı: " + "; ".join(f"{k}: {Path(v).parent.name}\\{Path(v).name}" for k, v in kaynaklar.items()) + ".")

    sonuc = Sonuc(gun=gun, rapor_ani=rapor_ani, kisiler=kisiler, kadrolu=kadrolu_sayi, mevsimlik=mevsimlik_sayi,
                  gec_esik=int(ayarlar.deger("Geç Giriş Eşiği (dk)", 15)), notlar=notlar, kaynaklar=kaynaklar,
                  plan_notu_kontrol=plan_kontrol)
    # Geçmiş günler (trend, önceki gün, hafta sonu) için: kişi yalnızca çıkış tarihinden SONRAKİ günlerde düşer;
    # AYRILDI notu yalnızca kendi gününe uygulanır. Böylece bugün girilen bir çıkış geçmiş günleri değiştirmez.
    cikis_t = {a: c["tarih"] for a, c in ayarlar.cikislar.items()}
    ayrildi_notu = {(norm(d["ad"]), d["tarih"]) for d in ayarlar.duzeltmeler if d["islem"] == "AYRILDI"}

    def gun_disi(a, t):
        return (a in cikis_t and t > cikis_t[a]) or (a, t) in ayrildi_notu
    sonuc.hafta_sonu = _hafta_sonu_mesaisi(narsoft, gun, plan, ayarlar, gun_disi)
    sonuc.hafta_sonu_plan = _hafta_sonu_plani(ana, ay, gun, narsoft, sonuc.hafta_sonu, ayarlar)

    # --- Kadro dağılımı ve yıllık izin bakiyeleri --------------------------------
    narsoft_bilgi = _narsoft_bilgi(narsoft)
    haric = set(ayarlar.stajyerler) | ayrilanlar
    pano = ok.pano_klasoru(ana)
    ik_yolu, ik = ok.ik_personel_oku(pano, ana)
    if ik_yolu:
        kaynaklar["İK Personel Bilgileri"] = ik_yolu
    if kadrolular is not None and mevsimlikler is not None:
        def ham_departman(a):
            # Power BI ile aynı sonuç için önce İK Personel Bilgileri, sonra Narsoft, en son vardiya planı
            sabit = ayarlar.sabit_departman.get(a)
            p = plan.get(a) or plan.get(a.replace(" ", ""))
            return ((sabit or {}).get("departman") or (ik or {}).get(a, {}).get("departman")
                    or yeni_giris.get(a, {}).get("departman")
                    or narsoft_bilgi.get(a, (None, None))[0] or (p or {}).get("departman"))
        sayac = {}
        adlar_sozluk = {**(mevsimlikler or {}), **(kadrolular or {})}
        for tur, adlar in ((0, set(kadrolular)), (1, set(mevsimlikler) | set(ayarlar.ek_mevsimlik))):
            for a in adlar - haric:
                dep = ham_departman(a)
                grup = ayarlar.ozet_grubu(dep)
                sayac.setdefault(grup, [0, 0])[tur] += 1
                sonuc.kadro_kisileri.setdefault(grup, []).append(
                    {"ad": baslik_harf(adlar_sozluk.get(a) or ayarlar.ek_mevsimlik.get(a) or a),
                     "departman": baslik_harf(dep) if dep else "-", "tur": "Mevsimlik" if tur else "Kadrolu"})
        # Power BI "Departman (Grup) Aktif Çalışan Kişi Sayıları" ile aynı sıra: kadrolu sayısı çoktan aza
        sonuc.kadro_ozeti = sorted(((g, k, m) for g, (k, m) in sayac.items()), key=lambda x: (-x[1], -x[2], x[0]))
        for liste in sonuc.kadro_kisileri.values():
            liste.sort(key=lambda x: (x["tur"], norm(x["departman"]), norm(x["ad"])))
        # Bugünün durumu, özet gruplara göre (İK Panosu)
        for k in kisiler:
            if k.stajyer:
                continue
            d = sonuc.grup_durum.setdefault(ayarlar.ozet_grubu(ham_departman(k.anahtar)),
                                            {"iceride": 0, "cikti": 0, "devamsiz": 0, "izinli": 0, "henuz": 0, "diger": 0})
            d["iceride" if k.iceride else "cikti" if k.durum == MEVCUT else "devamsiz" if k.durum == DEVAMSIZ
              else "izinli" if k.izin else "henuz" if k.durum == HENUZ else "diger"] += 1
    sonuc.trend = _gunluk_trend(narsoft, gun, set(ayarlar.stajyerler), haric_kadro, gun_disi)
    sonuc.kesin_gunler = _kesin_gunler(narsoft, gun, plan, ayarlar, set(ayarlar.stajyerler), haric_kadro, gun_disi)

    izin_yolu, izinler = ok.izin_bakiyesi_oku(pano, ana, ay)
    if izinler is not None:
        # Uygulamadan girilen hareketler (kullanım, ekleme, çıkarma) ve yıl dönümü hakedişleri; departmanlar gruplanır
        sonuc.izin_bakiye_tarihi = izin_mod.bakiye_tarihi(izin_yolu)
        # Personel listesine girenler eklenir, çıkanlar / mevsimlikte pasife alınanlar düşer (Excel'e dokunmadan)
        perlist_d, perlist_t, mevsim_d = ok.personel_detay(ana)

        def mavi_mi(a):
            kadro = norm(narsoft_bilgi.get(a, (None, None))[1])
            return "MAVI" in kadro and kadro not in haric_kadro and a not in haric
        izinler, oto_eklenen, oto_cikan = izin_mod.senkronize(izinler, perlist_d, perlist_t, mevsim_d, mavi_mi,
                                                             ayarlar.izin_hareketleri)
        # İşten Çıkışlar'a girilenler izin listesinden düşer (personel listesi henüz güncellenmemiş olsa da).
        # Çıkış personel listesindeki yazımla girilmiş olabilir: birebir yoksa aynı soyad + çok benzer ad (tek aday).
        gecmis_cikis = {a: c for a, c in ayarlar.cikislar.items() if c["tarih"] < gun}

        def cikisi(a):
            if a in gecmis_cikis:
                return gecmis_cikis[a]
            uyan = [c for b, c in gecmis_cikis.items() if izin_mod.ayni_kisi_olabilir(a, b)]
            return uyan[0] if len(uyan) == 1 else None
        cikan_ad = {k["anahtar"] for k in oto_cikan}
        for k in [k for k in izinler if cikisi(k["anahtar"])]:
            izinler.remove(k)
            if k["anahtar"] not in cikan_ad:
                oto_cikan.append({**k, "sebep": f"İşten çıkış ({cikisi(k['anahtar'])['tarih']:%d.%m.%Y})"})
        izinler = izin_mod.uygula(izinler, ayarlar.izin_hareketleri, sonuc.izin_bakiye_tarihi, gun)
        # Elle eklenen kişiler de pasife çekilince / personel listesinden silinince düşer
        izinler, dusen = izin_mod.elle_eklenenleri_denetle(izinler, perlist_d, perlist_t, mevsim_d, ayarlar.izin_hareketleri)
        izinler = [k for k in izinler if not cikisi(k["anahtar"])]  # elle eklenip sonra işten çıkanlar
        oto_cikan += dusen
        son_liste = {k["anahtar"] for k in izinler}
        sonuc.izin_oto = {"eklenen": [k for k in oto_eklenen if k["anahtar"] in son_liste],  # sonradan ÇIKAR edilen gösterilmez
                          "cikan": oto_cikan, "perlist_tarihi": perlist_t}
        for k in izinler:
            k["departman"] = _grupla(ayarlar, k["departman"]) if k["departman"] != "Belirsiz" else "Belirsiz"

        def mavi_yaka(k):
            kadro = norm(narsoft_bilgi.get(k["anahtar"], (None, None))[1])
            return k["anahtar"] not in haric and "BEYAZ" not in kadro and kadro not in haric_kadro
        sonuc.izin_bakiyeleri = sorted(filter(mavi_yaka, izinler), key=lambda k: (norm(k["departman"]), k["kalan"]))
        sonuc.izin_kaynagi = izin_yolu
        kaynaklar["Yıllık izin raporu"] = izin_yolu
        # Çalışma düzeni: listede olan (beyaz yaka, 08:00-18:00 mavi yaka) ya da Narsoft'ta beyaz yaka -> haftada 5 gün
        try:
            duzen_yolu, bes_gun = ok.calisma_duzeni_oku(pano, ana)
        except ok.EksikDosya:
            duzen_yolu, bes_gun = None, None
        sonuc.izin_duzen_kaynagi = duzen_yolu
        for k in sonuc.izin_bakiyeleri:
            beyaz = "BEYAZ" in norm(narsoft_bilgi.get(k["anahtar"], (None, None))[1])
            # ad iki listede farklı yazılmış olabilir: aynı soyad + çok benzer ad ve tek aday olmalı
            listede = bool(bes_gun) and (k["anahtar"] in bes_gun or
                                         sum(izin_mod.ayni_kisi_olabilir(k["anahtar"], b) for b in bes_gun) == 1)
            k["duzen"] = 5 if listede or beyaz else 6
    notlar[-1] = "Veri kaynağı: " + "; ".join(f"{k}: {Path(v).parent.name}\\{Path(v).name}"
                                              for k, v in kaynaklar.items()) + "."
    return sonuc


def _gunluk_trend(df, gun, haric, haric_kadro=frozenset(), gun_disi=lambda a, t: False) -> list:
    """Narsoft dosyasındaki her gün için Narsoft'un kendi kodlarına göre sayım (düzeltmeler uygulanmaz)
    -> [{gun, geldi, devamsiz, izinli, tatil}]. Rapor günü kısmi veridir. gun_disi(ad, t): o gün işten çıkmış."""
    gunler = {}
    for _, s in df.iterrows():
        t = s["_tarih"]
        ad = norm(f"{s.get('Adı') or ''} {s.get('Soyadı') or ''}")
        if t is None or t > gun or not ad or ad in haric or norm(s.get("Kadro Adı")) in haric_kadro or gun_disi(ad, t):
            continue
        kod = norm(s.get("Durum"))
        alan = ("geldi" if saat_dk(s.get("Giriş Saat1")) is not None or saat_dk(s.get("Çıkış Saat1")) is not None
                else "tatil" if kod in TATIL_KODLARI else "devamsiz" if kod == DEVAMSIZ
                else "izinli" if kod else "diger")
        gunler.setdefault(t, {}).setdefault(ad, alan)
    sonuc = []
    for t in sorted(gunler):
        sayac = {"geldi": 0, "devamsiz": 0, "izinli": 0, "tatil": 0, "diger": 0}
        for alan in gunler[t].values():
            sayac[alan] += 1
        sonuc.append({"gun": f"{t:%d.%m}", "gun_adi": GUN_ADLARI[t.weekday()][:3], "kismi": t == gun, **sayac})
    return sonuc


def _cekim_saati(df, gun):
    """Narsoft dosyasının çekildiği saatin tahmini (dakika): T günündeki son yoğun kart okutma anı.

    Gece vardiyasının önceki akşamki girişleri (20:00 sonrası) sayılmaz; tek tük sıra dışı okutmalar yanıltmasın diye
    son 60 dakikasında en az 3 okutma bulunan en geç an alınır. Bulunamazsa None."""
    d = df[df["_tarih"] == gun]
    olaylar = sorted([x for x in map(saat_dk, d["Giriş Saat1"]) if x is not None and x < 20 * 60]
                     + [x for x in map(saat_dk, d["Çıkış Saat1"]) if x is not None])
    for t in reversed(olaylar):
        if sum(1 for x in olaylar if t - 60 <= x <= t) >= 3:
            return t
    return None


def _kesin_gunler(df, gun, plan, ayarlar, haric, haric_kadro=frozenset(), gun_disi=lambda a, t: False) -> list:
    """Rapor gününden önceki (tamamlanmış) Narsoft günleri, en yeniden eskiye:
    [{gun, devamsiz_izinli: [Kisi], eksik_kart: [Kisi], tatil: {departman: sayı}}].

    - Devamsız/izinli: o gün girişi ve çıkışı olmayıp DEVAMSIZ ya da izin kodu olanlar; saatlik izin kullananlar da.
      O güne girilmiş izin kayıtları ve düzeltmeler (İZİN, MEVCUT, AYRILDI) uygulanır.
    - Olası eksik kart: durum kodu boş, giriş ile çıkıştan yalnızca biri olanlar. aciklama'da gece vardiyası uyarısı.
    - Hafta tatili: CUMARTESİ / HAFTA TATİLİ kodlu kişi sayısı, departman bazında (devamsızlık sayılmaz)."""
    sonuc = []
    gunler = sorted({t for t in df["_tarih"] if t is not None and t < gun}, reverse=True)
    for t in gunler:
        duz = {}
        for d in ayarlar.duzeltmeler:
            if d["tarih"] == t:
                duz.setdefault(norm(d["ad"]), []).append(d)
        izin_kay = {norm(k["ad"]): k for k in ayarlar.izin_kayitlari if gecerli_mi(k, t)}
        devamsiz, eksik, tatil = [], [], {}
        for anahtar, s in _narsoft_satirlari(df, t).items():
            if (anahtar in haric or anahtar in ayarlar.stajyerler or norm(s.get("Kadro Adı")) in haric_kadro
                    or gun_disi(anahtar, t)):
                continue
            islemler = {d["islem"]: d for d in duz.get(anahtar, [])}
            if "AYRILDI" in islemler:
                continue
            p = plan.get(anahtar) or plan.get(anahtar.replace(" ", ""))
            sabit = ayarlar.sabit_departman.get(anahtar)
            departman = _grupla(ayarlar, (sabit or {}).get("departman") or (p or {}).get("departman")
                                or s.get("Departman Adı"))
            ad = baslik_harf(p["ad"] if p else f"{s.get('Adı')} {s.get('Soyadı')}")
            giris, cikis = saat_dk(s.get("Giriş Saat1")), saat_dk(s.get("Çıkış Saat1"))
            kod = norm(s.get("Durum"))
            saatlik = saatlik_izin(s.get("Durum"))

            def kisi(durum, aciklama="-", izin=None):
                return Kisi(ad=ad, anahtar=anahtar, departman=departman, vardiya=None, giris=giris, cikis=cikis,
                            durum=durum, aciklama=aciklama, izin=izin, saatlik_izin=saatlik)

            if kod in TATIL_KODLARI and giris is None and cikis is None:
                tatil[departman] = tatil.get(departman, 0) + 1
            elif "MEVCUT" in islemler:
                continue
            elif saatlik:
                devamsiz.append(kisi("Saatlik İzin", saatlik_izin_metni(saatlik), "Ücretli İzin"))
            elif giris is not None or cikis is not None:
                if not kod and (giris is None) != (cikis is None):
                    gece = (giris is not None and giris >= 15 * 60) or (cikis is not None and cikis <= 10 * 60)
                    eksik.append(kisi("Olası Eksik Kart", "Gece vardiyası olabilir, kontrol ediniz." if gece
                                      else ("Çıkış kaydı yok." if cikis is None else "Giriş kaydı yok.")))
            elif "IZIN" in islemler:
                d = islemler["IZIN"]
                devamsiz.append(kisi(d["deger"] or "Yıllık İzin", d["aciklama"] or "-", d["deger"] or "Yıllık İzin"))
            elif anahtar in izin_kay:
                k = izin_kay[anahtar]
                devamsiz.append(kisi(k["durum"], k["aciklama"] or "-", k["durum"]))
            elif kod in IZIN_KODLARI:
                devamsiz.append(kisi(IZIN_KODLARI[kod], "-", IZIN_KODLARI[kod]))
            elif kod == "DEVAMSIZ":
                devamsiz.append(kisi(DEVAMSIZ))
            elif kod:
                devamsiz.append(kisi(str(s.get("Durum")).strip()))
        sira = lambda k: (k.durum != DEVAMSIZ, norm(k.departman), norm(k.ad))
        sonuc.append({"gun": t, "devamsiz_izinli": sorted(devamsiz, key=sira),
                      "eksik_kart": sorted(eksik, key=lambda k: (norm(k.departman), norm(k.ad))),
                      "tatil": dict(sorted(tatil.items(), key=lambda x: (-x[1], norm(x[0]))))})
    return sonuc


def _narsoft_bilgi(df) -> dict:
    """norm ad -> (Departman Adı, Kadro Adı); kişinin en son tarihli satırından."""
    bilgi = {}
    for _, s in df.sort_values("_tarih", na_position="first").iterrows():
        ad = f"{s.get('Adı') or ''} {s.get('Soyadı') or ''}".strip()
        if not bos_mu(ad):
            bilgi[norm(ad)] = (None if bos_mu(s.get("Departman Adı")) else s.get("Departman Adı"), s.get("Kadro Adı"))
    return bilgi


def _hafta_sonu_mesaisi(df, gun, plan, ayarlar, gun_disi=lambda a, t: False):
    """Narsoft penceresinde (T ve öncesi) tatil kodlu olup giriş kaydı olanlar ile T'den önceki cumartesi/pazar
    günü giriş kaydı olanlar -> {tarih: [Kisi]}."""
    sonuc = {}
    for _, s in df.iterrows():
        t = s["_tarih"]
        if t is None or t > gun:
            continue
        if norm(s.get("Durum")) not in TATIL_KODLARI and not (t < gun and t.weekday() >= 5):
            continue
        giris = saat_dk(s.get("Giriş Saat1"))
        anahtar = norm(f"{s.get('Adı')} {s.get('Soyadı')}")
        if giris is None or gun_disi(anahtar, t):
            continue
        p = plan.get(anahtar)
        sabit = ayarlar.sabit_departman.get(anahtar)
        dep = (sabit or {}).get("departman") or (p or {}).get("departman") or s.get("Departman Adı")
        sonuc.setdefault(t, []).append(Kisi(
            ad=baslik_harf(p["ad"] if p else f"{s.get('Adı')} {s.get('Soyadı')}"), anahtar=anahtar,
            departman=_grupla(ayarlar, dep), vardiya=None, giris=giris, cikis=saat_dk(s.get("Çıkış Saat1")),
            durum=MEVCUT))
    for t in sonuc:
        sonuc[t].sort(key=lambda k: (norm(k.departman), norm(k.ad)))
    return dict(sorted(sonuc.items()))


def _hafta_sonu_plani(ana, ay, gun, df, hafta_sonu, ayarlar) -> dict:
    """Hafta sonu günleri için plandaki CUMARTESİ / PAZAR ÇALIŞMASI sekmesiyle gelenlerin karşılaştırması:
    {tarih: {plan_dosyasi, planli: [{ad, departman, vardiya, geldi}], plansiz: [ad]}}.
    Her gün kendi haftasının planına bakılır (pazartesi raporunda geçen haftanın pazar listesi)."""
    gunler = {t for t in df["_tarih"] if t is not None and t <= gun and t.weekday() >= 5} | set(hafta_sonu)
    sonuc = {}
    for t in sorted(gunler):
        try:
            yol = ok.haftanin_plani(ana, ay, t)  # tam o haftanın planı (geçen yılın aynı numaralısı değil)
            if yol is None:
                continue
            liste = ok.vardiya_plani_hafta_sonu(yol).get(t.weekday())
        except ok.EksikDosya:
            continue
        if not liste:
            continue
        gelen = {k.anahtar: k for k in hafta_sonu.get(t, [])}
        gelen_bosluksuz = {a.replace(" ", ""): a for a in gelen}
        planli, eslesen = [], set()
        for a, p in liste.items():
            esi = a if a in gelen else gelen_bosluksuz.get(a.replace(" ", ""))
            if esi:
                eslesen.add(esi)
            planli.append({"ad": baslik_harf(p["ad"]), "departman": _grupla(ayarlar, p["departman"]),
                           "vardiya": vardiya_etiketi(vardiya_ayristir(p["vardiya_metni"])) if p["vardiya_metni"] else "-",
                           "geldi": bool(esi), "giris": dk_metin(gelen[esi].giris) if esi else ""})
        planli.sort(key=lambda x: (x["geldi"], norm(x["departman"]), norm(x["ad"])))
        sonuc[t] = {"plan_dosyasi": yol.name, "planli": planli,
                    "plansiz": [k.ad for a, k in gelen.items() if a not in eslesen]}
    return sonuc


def hafta_sonu_sekme_adi(t: date) -> str:
    return f"{t:%d.%m} {GUN_ADLARI[t.weekday()]} Mesaisi"
