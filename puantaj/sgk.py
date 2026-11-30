"""SGK rapor listesi (sağlık raporları): okuma, kayıt ekleme / düzeltme / silme.

Liste, Dosyalar sayfasından yüklenen Excel'in ana klasördeki kopyasıdır (İK'nın kendi dosyası değişmez).
Her yazmadan önce aynı klasördeki 'eski' alt klasörüne tarih damgalı yedek alınır (1 yıl saklanır, en yeni 20 yedek her zaman kalır).
Sütunlar başlık adlarından bulunur; dosyanın biçimi (renk, genişlik) korunur.
"""
from datetime import date, datetime
from pathlib import Path

import openpyxl

from . import okuyucular as ok
from . import yedek
from .metin import baslik_harf, bos_mu, norm, tarih_oku, tr_buyuk

ANAHTARLAR = (["SGK", "RAPOR"],)
# alan -> başlıkta aranan (norm) ifade
ALANLAR = {"tc": "KIMLIK", "sicil": "SICIL", "ad": "AD SOYAD", "vaka": "VAKA", "bas": "POLIKLINIK",
           "bit": "ISBASI", "durum": "AKTIF", "bolum": "BOLUM", "kadro": "KADRO"}
ZORUNLU_BASLIKLAR = ("ad", "vaka", "bas")
VAKALAR = ["HASTALIK", "IS KAZASI", "ANALIK", "MESLEK HASTALIGI"]


class SgkHatasi(Exception):
    pass


def bul(ana: Path):
    return ok._ada_gore_bul(Path(ana), *ANAHTARLAR) if Path(ana).is_dir() else None


def _yapi(ws):
    """-> (başlık satırı no, {alan: sütun no}). Başlık ilk 15 satırda aranır."""
    for r in range(1, min(ws.max_row, 15) + 1):
        basliklar = {c: norm(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)}
        sutun = {}
        for alan, ifade in ALANLAR.items():
            c = next((c for c, b in basliklar.items() if ifade in b and c not in sutun.values()), None)
            if c:
                sutun[alan] = c
        if all(a in sutun for a in ZORUNLU_BASLIKLAR):
            return r, sutun
    raise SgkHatasi("SGK rapor listesinde 'Ad Soyad', 'Vaka', 'Poliklinik Tarihi' başlıkları bulunamadı.")


def _deger(v):
    if bos_mu(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def oku(yol: Path) -> list:
    """-> [{satir, tc, sicil, ad, vaka, bas, bit, durum, bolum, kadro, gun}] (tarihler date, gun = işbaşı - başlangıç)."""
    wb = openpyxl.load_workbook(yol, data_only=True)
    ws = wb.worksheets[0]
    bas_satir, sutun = _yapi(ws)
    kayitlar = []
    for r in range(bas_satir + 1, ws.max_row + 1):
        ham = {a: ws.cell(r, c).value for a, c in sutun.items()}
        if bos_mu(ham.get("ad")):
            continue
        b, s = tarih_oku(ham.get("bas")), tarih_oku(ham.get("bit"))
        kayitlar.append({
            "satir": r, "tc": _deger(ham.get("tc")), "sicil": _deger(ham.get("sicil")),
            "ad": baslik_harf(_deger(ham.get("ad"))), "vaka": _deger(ham.get("vaka")).upper(),
            "bas": b, "bit": s, "durum": _deger(ham.get("durum")).upper(), "bolum": _deger(ham.get("bolum")),
            "kadro": _deger(ham.get("kadro")), "gun": (s - b).days if b and s else None})
    return kayitlar


def imza(k) -> str:
    """Satırın değişmediğini doğrulamak için (başka yerde düzenlenmişse yanlış satıra yazılmasın)."""
    return f"{norm(k['ad'])}|{k['bas'] or ''}|{k['bit'] or ''}|{norm(k['vaka'])}"


def _yedekle(yol: Path):
    yedek.yedekle(yol)


def dogrula(kayit: dict) -> dict:
    """Formdan gelen kaydı denetler ve yazılacak değerlere çevirir."""
    ad = (kayit.get("ad") or "").strip()
    vaka = (kayit.get("vaka") or "").strip().upper()
    b, s = tarih_oku(kayit.get("bas")), tarih_oku(kayit.get("bit"))
    hatalar = []
    if not ad:
        hatalar.append("Ad Soyad boş olamaz.")
    if not vaka:
        hatalar.append("Vaka seçilmedi.")
    if not b:
        hatalar.append("Poliklinik (başlangıç) tarihi girilmedi.")
    if b and s and s < b:
        hatalar.append("İşbaşı/kontrol tarihi başlangıçtan önce olamaz.")
    tc = (kayit.get("tc") or "").strip()
    if tc and (not tc.isdigit() or len(tc) != 11):
        hatalar.append("TC kimlik no 11 haneli sayı olmalı.")
    if hatalar:
        raise SgkHatasi(" ".join(hatalar))
    durum = (kayit.get("durum") or "AKTİF").strip().upper().replace("AKTIF", "AKTİF").replace("PASIF", "PASİF")
    return {"tc": tc, "sicil": (kayit.get("sicil") or "").strip(), "ad": tr_buyuk(ad),
            "vaka": vaka, "bas": b, "bit": s, "durum": durum, "bolum": (kayit.get("bolum") or "").strip(),
            "kadro": (kayit.get("kadro") or "").strip()}


def _yaz(ws, r, sutun, k, tc_koru=False):
    for alan, c in sutun.items():
        if alan == "tc" and tc_koru and not k.get("tc"):
            continue  # TC formda gizli gelir; boş bırakılırsa mevcut değer korunur
        v = k.get(alan, "")
        if alan in ("bas", "bit"):
            v = datetime.combine(v, datetime.min.time()) if v else None
            ws.cell(r, c).value = v
            if v:
                ws.cell(r, c).number_format = "dd.mm.yyyy"
        elif alan in ("tc", "sicil") and str(v).isdigit():
            ws.cell(r, c).value = str(v)  # metin: sicildeki baştaki sıfırlar kaybolmasın
        else:
            ws.cell(r, c).value = v or None


def kaydet(yol: Path, kayit: dict, satir: int | None = None, eski_imza: str | None = None) -> int:
    """Yeni kayıt ekler (satir None) ya da satırı günceller -> satır no."""
    k = dogrula(kayit)
    wb = openpyxl.load_workbook(yol)
    ws = wb.worksheets[0]
    bas_satir, sutun = _yapi(ws)
    if satir:
        mevcut = next((x for x in oku(yol) if x["satir"] == satir), None)
        if mevcut is None or imza(mevcut) != eski_imza:
            raise SgkHatasi("Kayıt bulunamadı ya da dosya başka yerde değişmiş. Sayfayı yenileyin.")
        hedef = satir
    else:
        hedef = ws.max_row + 1
        while hedef > bas_satir + 1 and bos_mu(ws.cell(hedef - 1, sutun["ad"]).value):
            hedef -= 1  # sondaki boş satırları atla
        for c in range(1, ws.max_column + 1):  # üst satırın biçimini kopyala
            onceki = ws.cell(hedef - 1, c)
            if onceki.has_style:
                ws.cell(hedef, c)._style = onceki._style
    _yaz(ws, hedef, sutun, k, tc_koru=bool(satir))
    _kaydet(wb, yol)
    return hedef


def toplu_ekle(yol: Path, kayitlar: list) -> int:
    """Birden çok kaydı listenin sonuna ekler (tek kayıt, tek yedek) -> eklenen sayısı."""
    hazir = [dogrula(k) for k in kayitlar]
    if not hazir:
        return 0
    wb = openpyxl.load_workbook(yol)
    ws = wb.worksheets[0]
    bas_satir, sutun = _yapi(ws)
    hedef = ws.max_row + 1
    while hedef > bas_satir + 1 and bos_mu(ws.cell(hedef - 1, sutun["ad"]).value):
        hedef -= 1
    stiller = [ws.cell(hedef - 1, c)._style if ws.cell(hedef - 1, c).has_style else None for c in range(1, ws.max_column + 1)]
    for i, k in enumerate(hazir):
        for c, st in enumerate(stiller, 1):
            if st is not None:
                ws.cell(hedef + i, c)._style = st
        _yaz(ws, hedef + i, sutun, k)
    _kaydet(wb, yol)
    return len(hazir)


def sil(yol: Path, satir: int, eski_imza: str):
    wb = openpyxl.load_workbook(yol)
    ws = wb.worksheets[0]
    mevcut = next((x for x in oku(yol) if x["satir"] == satir), None)
    if mevcut is None or imza(mevcut) != eski_imza:
        raise SgkHatasi("Kayıt bulunamadı ya da dosya başka yerde değişmiş. Sayfayı yenileyin.")
    ws.delete_rows(satir)
    _kaydet(wb, yol)


def _kaydet(wb, yol: Path):
    _yedekle(yol)
    try:
        wb.save(yol)
    except PermissionError:
        raise SgkHatasi(f"{yol.name} Excel'de açık olduğu için kaydedilemedi; lütfen kapatıp tekrar deneyin.")


def maskele_tc(tc: str) -> str:
    return ("•" * 7 + tc[-4:]) if tc and len(tc) >= 4 else tc
