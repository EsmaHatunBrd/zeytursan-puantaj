"""Mavi yaka yıllık izin bakiyesi: Excel'deki bakiye + uygulamadan girilen hareketler + yıl dönümü hakedişleri.

Excel dosyası olduğu gibi kalır. Bakiye, Excel'in tarihindeki (dosya adındaki tarih, yoksa dosyanın kaydedildiği gün)
"Kalan Gün" kabul edilir; o tarih ve sonrasına girilen KULLANIM/DÜZELTME hareketleri ile o tarihten sonra gelen
yıl dönümü hakedişleri üstüne eklenir. Yeni Excel yüklenince eski tarihli hareketler kendiliğinden düşer.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from .metin import baslik_harf, norm


def hakedis_gunu(yil: int) -> int:
    """4857 sayılı İş Kanunu md. 53: 1-5 yıl (5 dahil) 14, 5-15 yıl 20, 15 yıl ve üzeri 26 gün.
    (18 yaş altı / 50 yaş üstü için en az 20 gün kuralı, yaş bilgisi olmadığından uygulanmaz.)"""
    return 14 if yil <= 5 else 20 if yil < 15 else 26


def izin_gunu(bas: date, bit: date, duzen: int = 6, tatiller: dict | None = None) -> float:
    """bas..bit (ikisi dahil) arasındaki yıllık izin kesintisi (İK, 19.11.2026):
    haftada 5 gün çalışan (beyaz yaka, 08:00-18:00 mavi yaka) için cumartesi + pazar, diğer mavi yaka için yalnızca
    pazar sayılmaz. Resmi tatiller düşülmez (arife 0,5: o gün yarım sayılır)."""
    if not bas or not bit or bit < bas:
        return 0.0
    tatiller = tatiller or {}
    toplam, g = 0.0, bas
    while g <= bit:
        if g.weekday() == 6 or (duzen == 5 and g.weekday() == 5):
            pass
        else:
            t = tatiller.get(g)
            toplam += 1.0 - (t["gun"] if t else 0.0)
        g += timedelta(days=1)
    return toplam


def bakiye_tarihi(yol) -> date:
    """Excel bakiyesinin geçerli olduğu gün: adındaki GG.AA.YYYY, yoksa baştaki AA-GG-YYYY, yoksa kaydedildiği gün."""
    ad = Path(yol).name
    m = re.search(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{4})(?!\d)", ad)
    try:
        if m:
            return date(int(m[3]), int(m[2]), int(m[1]))
        m = re.match(r"(\d{2})-(\d{2})-(\d{4})", ad)
        if m:
            return date(int(m[3]), int(m[1]), int(m[2]))
    except ValueError:
        pass
    return datetime.fromtimestamp(Path(yol).stat().st_mtime).date()


def _yil_donumu(kidem: date, yil: int) -> date:
    try:
        return kidem.replace(year=yil)
    except ValueError:  # 29 Şubat
        return date(yil, 2, 28)


def yil_donumleri(kidem: date | None, bas: date, bit: date):
    """(bas, bit] aralığında gelen yıl dönümleri -> [(tarih, tamamlanan yıl)]."""
    if not kidem:
        return []
    sonuc = []
    for yil in range(bas.year, bit.year + 1):
        t = _yil_donumu(kidem, yil)
        if bas < t <= bit and yil - kidem.year >= 1:
            sonuc.append((t, yil - kidem.year))
    return sonuc


def _hareket(tarih, islem, gun, aciklama, otomatik=False):
    return {"tarih": tarih, "islem": islem, "gun": gun, "aciklama": aciklama or "", "otomatik": otomatik}


BENZERLIK_ESIGI = 0.85


def ayni_kisi_olabilir(a: str, b: str) -> bool:
    """İki adın aynı kişinin farklı yazımı olabilmesi için: soyadı (son kelime) birebir aynı ve ad benzerliği >= 0,85.
    'Mustafa Arslan' / 'Mustafa Aslan' ya da 'Mehmet Yılmaz' / 'Mehmet Yıldız' gibi farklı soyadlar asla eşleşmez."""
    from difflib import SequenceMatcher
    a, b = norm(a), norm(b)
    if not a or not b or a.split()[-1] != b.split()[-1]:
        return False
    return SequenceMatcher(None, a, b).ratio() >= BENZERLIK_ESIGI


def _benzer(kayit, adaylar: dict, haric: set):
    """İzin kaydına farklı yazımla karşılık gelen personel (norm ad) ya da None.
    Üç koşul birden gerekir: giriş tarihi = kıdem tarihi, soyadı aynı, ad benzerliği >= 0,85. Birden çok aday
    uyuyorsa hiçbiri seçilmez (yanlış kişiyle birleştirmektense kontrol listesine düşmesi tercih edilir)."""
    if not kayit.get("kidem"):
        return None
    uyan = [a for a, p in adaylar.items()
            if a not in haric and p.get("giris") == kayit["kidem"] and ayni_kisi_olabilir(kayit["anahtar"], a)]
    return uyan[0] if len(uyan) == 1 else None


def cikarma_sebebi(a: str, baslangic: date | None, perlist: dict, perlist_tarihi: date | None, mevsim: dict):
    """Kişinin izin listesinden otomatik düşme sebebi ya da None.
    baslangic: kıdem tarihi (Excel kaydı) ya da uygulamada eklendiği tarih (elle eklenen)."""
    m = mevsim.get(a)
    if a in perlist or (m and m["aktif"]):
        return None
    if m and not m["aktif"]:
        return "Mevsimlik listesinde pasif" + (f" (çıkış {m['cikis']:%d.%m.%Y})" if m.get("cikis") else "")
    if perlist and perlist_tarihi and (baslangic is None or baslangic <= perlist_tarihi):
        return f"Personel listesinde yok ({perlist_tarihi:%d.%m.%Y} tarihli liste)"
    return None


def elle_eklenenleri_denetle(kayitlar: list, perlist, perlist_tarihi, mevsim, hareketler: list):
    """Uygulamadan elle EKLE ile eklenmiş kişilere de aynı otomatik düşme kuralı (TUT bunu ezer)
    -> (kalanlar, düşenler [kayıt + sebep])."""
    if perlist is None and mevsim is None:
        return kayitlar, []
    tut = {norm(h["ad"]) for h in hareketler if h["islem"] == "TUT"}
    kalan, dusen = [], []
    for k in kayitlar:
        sebep = None
        if k.get("eklenen") and not k.get("oto") and k["anahtar"] not in tut:
            sebep = cikarma_sebebi(k["anahtar"], k.get("taban"), perlist or {}, perlist_tarihi, mevsim or {})
        (dusen if sebep else kalan).append({**k, "sebep": sebep} if sebep else k)
    return kalan, dusen


def senkronize(kayitlar: list, perlist: dict | None, perlist_tarihi: date | None, mevsim: dict | None,
               mavi_mi, hareketler: list):
    """İzin listesini güncel personel listelerine göre kendiliğinden günceller -> (kayıtlar, eklenenler, çıkanlar).

    Çıkar: mevsimlik listesinde pasif olan (ve PERLİST'te olmayan) ya da PERLİST alındığında işe girmiş olduğu
    halde PERLİST'te ve aktif mevsimlikte bulunmayan kişi.
    Ekle: PERLİST'te ya da aktif mevsimlikte olup Narsoft'ta mavi yaka görünen (mavi_mi(norm ad)) ve izin listesinde
    olmayan kişi; bakiye 0, kıdem = giriş tarihi.
    Elle girilen TUT (otomatik çıkarma) ve HARİÇ (otomatik ekleme) hareketleri bu kararları ezer."""
    if perlist is None and mevsim is None:
        return kayitlar, [], []
    tut = {norm(h["ad"]) for h in hareketler if h["islem"] == "TUT"}
    haric = {norm(h["ad"]) for h in hareketler if h["islem"] == "HARIC"}
    perlist, mevsim = perlist or {}, mevsim or {}
    izindekiler = {k["anahtar"] for k in kayitlar}
    # Ad iki listede farklı yazılmış olabilir: giriş tarihi aynı ve ad çok benzerse aynı kişidir
    esler = {}
    for k in kayitlar:
        if k["anahtar"] in perlist or k["anahtar"] in mevsim:
            continue
        aday = _benzer(k, {**{a: m for a, m in mevsim.items() if m["aktif"]}, **perlist}, izindekiler)
        if aday:
            esler[k["anahtar"]] = aday
    kalan, cikanlar = [], []
    for k in kayitlar:
        a = k["anahtar"]
        sebep = None if (a in tut or a in esler) else cikarma_sebebi(a, k.get("kidem"), perlist, perlist_tarihi, mevsim)
        if sebep:
            cikanlar.append({**k, "sebep": sebep})
        else:
            kalan.append(k)
    mevcut = izindekiler | set(esler.values())
    eklenenler = []
    adaylar = {**{a: {**m, "gorev": ""} for a, m in mevsim.items() if m["aktif"]}, **perlist}
    for a, p in adaylar.items():
        if a in mevcut or a in haric or not mavi_mi(a):
            continue
        kayit = {"ad": p["ad"], "anahtar": a, "departman": p.get("departman") or "Belirsiz", "gorev": p.get("gorev", ""),
                 "kidem": p.get("giris"), "devreden": 0.0, "hakedilen": 0.0, "toplam": 0.0, "kullanilan": 0.0,
                 "kalan": 0.0, "sicil": "", "oto": True,
                 "kaynak": "Personel listesi" if a in perlist else "Mevsimlik listesi"}
        eklenenler.append(kayit)
        kalan.append(kayit)
    return kalan, eklenenler, cikanlar


def uygula(kayitlar: list, hareketler: list, bakiye_t: date, gun: date) -> list:
    """Excel kayıtlarına (okuyucular.izin_bakiyesi_oku) hareketleri ve hakedişleri uygular.

    Her kayda eklenir: excel_kalan, hareketler [{tarih, islem, gun, aciklama, otomatik}], eklenen (uygulamadan eklendi).
    'kalan' güncellenir. ÇIKAR edilenler listeden çıkar."""
    kisiler = {}
    for k in kayitlar:
        kisiler[k["anahtar"]] = {**k, "excel_kalan": None if k.get("oto") else k["kalan"], "hareketler": [],
                                 "eklenen": bool(k.get("oto")), "taban": bakiye_t}
    sirali = sorted(hareketler, key=lambda h: h["tarih"])
    for h in sirali:
        if h["islem"] != "EKLE" or h["tarih"] > gun:
            continue  # ileri tarihli ekleme henüz işlemez
        a = norm(h["ad"])
        if a in kisiler and kisiler[a].get("oto"):
            # Otomatik eklenmiş kişiye elle bakiye/departman girildi: elle girilen geçerli
            k = kisiler[a]
            k.update({"kalan": h.get("gun") or 0.0, "taban": h["tarih"], "oto": False,
                      "departman": h.get("departman") or k["departman"], "kidem": h.get("kidem") or k.get("kidem")})
            k["hareketler"].append(_hareket(h["tarih"], "EKLE", h.get("gun") or 0.0, h.get("aciklama")))
            continue
        if a in kisiler:
            continue  # Excel'de zaten var
        kisiler[a] = {"ad": baslik_harf(h["ad"]), "anahtar": a, "departman": h.get("departman") or "Belirsiz",
                      "gorev": "", "kidem": h.get("kidem"), "devreden": 0.0, "hakedilen": 0.0, "toplam": 0.0,
                      "kullanilan": 0.0, "kalan": h.get("gun") or 0.0, "excel_kalan": None, "eklenen": True,
                      "taban": h["tarih"], "sicil": "",
                      "hareketler": [_hareket(h["tarih"], "EKLE", h.get("gun") or 0.0, h.get("aciklama"))]}
    for h in sirali:
        k = kisiler.get(norm(h["ad"]))
        if k is None or h["islem"] not in ("KULLANIM", "DUZELTME"):
            continue
        if not (k["taban"] <= h["tarih"] <= gun):
            continue  # Excel tarihinden önceki hareket Excel'e zaten yansımıştır; ileri tarihli olan henüz işlemez
        if h.get("dahil") == "EVET":
            continue  # Excel'le aynı gün girilmiş ve Excel'de zaten var olduğu onaylanmış: çift düşülmez
        degisim = -abs(h["gun"] or 0) if h["islem"] == "KULLANIM" else (h["gun"] or 0)
        k["kalan"] += degisim
        if h["islem"] == "KULLANIM":
            k["kullanilan"] = (k.get("kullanilan") or 0) + abs(degisim)
        k["hareketler"].append(_hareket(h["tarih"], h["islem"], degisim, h.get("aciklama")))
    for k in kisiler.values():
        for t, yil in yil_donumleri(k.get("kidem"), k["taban"], gun):
            g = hakedis_gunu(yil)
            k["kalan"] += g
            k["hakedilen"] = (k.get("hakedilen") or 0) + g
            k["hareketler"].append(_hareket(t, "HAKEDİŞ", g, f"{yil}. yıl hakedişi", otomatik=True))
        k["hareketler"].sort(key=lambda h: h["tarih"])
    # ÇIKAR / EKLE: kişinin rapor gününe kadarki SON kaydı geçerlidir (ileri tarihli çıkarma geçmiş raporları
    # etkilemez; çıkarıldıktan sonra yeniden eklenen kişi listeye döner)
    son_kayit = {}
    for h in sirali:
        if h["islem"] in ("EKLE", "CIKAR") and h["tarih"] <= gun:
            son_kayit[norm(h["ad"])] = h["islem"]
    return [k for a, k in kisiler.items() if son_kayit.get(a) != "CIKAR"]
