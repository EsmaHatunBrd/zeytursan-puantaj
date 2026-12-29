"""Excel rapor çıktısı (ADIM 6). İçerik 02.09.2026 referans raporuyla aynıdır; görünüm Zeytursan kurumsal
renkleriyle (arayüzle aynı) düzenlenmiştir. Yönetici Özeti A4 yatay sayfaya iki sütunlu yerleşir."""
import os
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.data_source import AxDataSource, StrRef
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import yedek
from .metin import GUN_ADLARI, dk_metin, tarih_metin, vardiya_etiketi
from .motor import DEVAMSIZ, HENUZ, MEVCUT, NARSOFT_STAJYER, STAJYER, Sonuc, hafta_sonu_sekme_adi

LOGO = Path(__file__).resolve().parent / "arayuz_dosyalari" / "logo-koyu-zemin.png"
YAZI = "Arial"

# Zeytursan kurumsal renkleri
MUREKKEP, ZEYTIN, YAPRAK = "1A331C", "4A8222", "84BE40"
NANE, ZEBRA, CIZGI, SOLUK = "E8F0DE", "F5F8F1", "D3E3BF", "5B6B5B"
KIRMIZI, MOR, MAVI, GRI = "B9402B", "6B5BA8", "2C6A86", "7A857A"
# (etiket, zemin, yazı)
KPI = [("TOPLAM PERSONEL", MUREKKEP, "FFFFFF"), ("MEVSİMLİK PERSONEL", ZEYTIN, "FFFFFF"),
       ("BUGÜN İÇERİDE", YAPRAK, MUREKKEP), ("DEVAMSIZLIK", KIRMIZI, "FFFFFF")]

# Durum hücresi: (yazı rengi, zemin). MEVCUT zeminsiz kalır ki istisnalar göze çarpsın.
DURUM_RENK = {DEVAMSIZ: (KIRMIZI, "FBEAE6"), MEVCUT: ("3E6F1C", None), HENUZ: (MAVI, "E3F0F5"),
              STAJYER: (GRI, "F0F2EE"), NARSOFT_STAJYER: (GRI, "F0F2EE")}
IZIN_RENK = (MOR, "EEEBF7")

INCE = Side(style="thin", color=CIZGI)
SUTUN = 13                      # Yönetici Özeti ızgarası: A-F sol blok, G boşluk, H-M sağ blok
SOL, SAG_BLOK, BLOK = 1, 8, 6


def dosya_adi(sonuc: Sonuc) -> str:
    return f"{sonuc.gun:%Y-%m-%d}-gunluk-puantaj-raporu.xlsx"


def _dolgu(renk):
    return PatternFill("solid", fgColor=renk)


def _font(boyut=10, kalin=False, renk="1F2A1F", italik=False):
    return Font(name=YAZI, size=boyut, bold=kalin, color=renk, italic=italik)


def _alan(ws, r, c1, c2, deger=None, font=None, dolgu=None, hiza=None, kenar=None):
    """r satırında c1..c2 sütunlarını birleştirir, biçimi aralıktaki tüm hücrelere uygular."""
    if c2 > c1:
        ws.merge_cells(start_row=r, start_column=c1, end_row=r, end_column=c2)
    for c in range(c1, c2 + 1):
        h = ws.cell(r, c)
        if dolgu:
            h.fill = dolgu
        if kenar:
            h.border = kenar
    h = ws.cell(r, c1)
    if deger is not None:
        h.value = deger
    if font:
        h.font = font
    if hiza:
        h.alignment = hiza
    return h


def _durum_bicimi(h, durum, izinli=False):
    renk, zemin = IZIN_RENK if izinli else DURUM_RENK.get(durum, (SOLUK, None))
    h.font = _font(kalin=True, renk=renk)
    if zemin:
        h.fill = _dolgu(zemin)


# ----------------------------------------------------------------- Yönetici Özeti
def _blok_tablo(ws, r, c0, baslik, sutunlar, veriler, toplam=None, bos=None, bicim=None):
    """Birleştirilmiş hücrelerle blok tablo. sutunlar: [(ad, genişlik, hiza)]. Sonraki boş satırı döner."""
    genislik = sum(g for _, g, _ in sutunlar)
    _alan(ws, r, c0, c0 + genislik - 1, baslik, _font(11, True, MUREKKEP),
          hiza=Alignment(vertical="bottom"), kenar=Border(bottom=Side(style="medium", color=ZEYTIN)))
    ws.row_dimensions[r].height = 22
    r += 1
    c = c0
    for ad, g, hiza in sutunlar:
        _alan(ws, r, c, c + g - 1, ad, _font(9.5, True, "FFFFFF"), _dolgu(MUREKKEP),
              Alignment(horizontal=hiza, vertical="center", wrap_text=True))
        c += g
    ws.row_dimensions[r].height = 28 if any(len(ad) > 8 * g for ad, g, _ in sutunlar) else 20
    r += 1
    if not veriler and bos:
        _alan(ws, r, c0, c0 + genislik - 1, bos, _font(10, renk=SOLUK, italik=True), _dolgu(ZEBRA),
              Alignment(horizontal="left", vertical="center", indent=1), Border(bottom=INCE))
        ws.row_dimensions[r].height = 20
        return r + 1
    for i, kayit in enumerate(veriler):
        c = c0
        for j, ((_, g, hiza), v) in enumerate(zip(sutunlar, kayit)):
            h = _alan(ws, r, c, c + g - 1, v, _font(), _dolgu(ZEBRA) if i % 2 else None,
                      Alignment(horizontal=hiza, vertical="center", shrink_to_fit=True, indent=1 if hiza == "left" else 0),
                      Border(bottom=INCE))
            if bicim:
                bicim(h, j, kayit)
            c += g
        ws.row_dimensions[r].height = 18
        r += 1
    if toplam is not None:
        c = c0
        for (_, g, hiza), v in zip(sutunlar, toplam):
            _alan(ws, r, c, c + g - 1, v, _font(10, True, MUREKKEP), _dolgu(NANE),
                  Alignment(horizontal=hiza, vertical="center", indent=1 if hiza == "left" else 0),
                  Border(top=Side(style="thin", color=ZEYTIN)))
            c += g
        ws.row_dimensions[r].height = 19
        r += 1
    return r


def _yonetici_ozeti(ws, s: Sonuc):
    for c in range(1, SUTUN + 1):
        ws.column_dimensions[get_column_letter(c)].width = 2.5 if c == 7 else 11.5

    # Üst bant: logo + başlık
    bant = _dolgu(MUREKKEP)
    for r in (1, 2, 3):
        for c in range(1, SUTUN + 1):
            ws.cell(r, c).fill = bant
        ws.row_dimensions[r].height = 19
    ws.merge_cells(start_row=1, start_column=7, end_row=2, end_column=SUTUN)
    ws.cell(1, 7, "GÜNLÜK PUANTAJ RAPORU").font = _font(16, True, "FFFFFF")
    ws.cell(1, 7).alignment = Alignment(horizontal="right", vertical="bottom", indent=1)
    ws.merge_cells(start_row=3, start_column=7, end_row=3, end_column=SUTUN)
    ws.cell(3, 7, f"{tarih_metin(s.gun)} {GUN_ADLARI[s.gun.weekday()]} · Saat {s.rapor_ani:%H:%M} itibarıyla"
            ).font = _font(10, renk="B9CDA8")
    ws.cell(3, 7).alignment = Alignment(horizontal="right", vertical="top", indent=1)
    if LOGO.exists():
        from openpyxl.drawing.image import Image
        from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
        from openpyxl.drawing.xdr import XDRPositiveSize2D
        from openpyxl.utils.units import pixels_to_EMU

        logo = Image(str(LOGO))
        en, boy = round(42 * 500 / 104), 42
        logo.anchor = OneCellAnchor(_from=AnchorMarker(col=0, colOff=pixels_to_EMU(14), row=0, rowOff=pixels_to_EMU(17)),
                                    ext=XDRPositiveSize2D(pixels_to_EMU(en), pixels_to_EMU(boy)))
        ws.add_image(logo)
    ws.row_dimensions[4].height = 10

    # KPI kutuları (5: etiket, 6: değer, 7: alt bilgi)
    henuz = sum(k.durum == HENUZ for k in s.kisiler)
    oran = (lambda n: f"Toplamın %{round(100 * n / s.toplam)}'i") if s.toplam else (lambda n: "")
    kutular = [(s.toplam, f"Kadrolu {s.kadrolu} · Mevsimlik {s.mevsimlik}"), (s.mevsimlik, oran(s.mevsimlik)),
               (s.iceride, oran(s.iceride)),
               (len(s.devamsizlar), f"{henuz} kişinin vardiyası henüz başlamadı" if henuz else "")]
    beyaz = Side(style="thick", color="FFFFFF")
    for (etiket, renk, yazi), (deger, alt), c1 in zip(KPI, kutular, (1, 4, 8, 11)):
        c2 = c1 + 2
        d = _dolgu(renk)
        kenar = Border(right=beyaz) if c1 in (1, 8) else None
        _alan(ws, 5, c1, c2, etiket, _font(9, True, yazi), d, Alignment(horizontal="left", vertical="bottom", indent=1), kenar)
        _alan(ws, 6, c1, c2, deger, _font(26, True, yazi), d, Alignment(horizontal="left", vertical="center", indent=1), kenar)
        _alan(ws, 7, c1, c2, alt, _font(9, renk=yazi), d, Alignment(horizontal="left", vertical="top", indent=1), kenar)
    for r, y in ((5, 22), (6, 40), (7, 22)):
        ws.row_dimensions[r].height = y

    # 1. sıra: vardiya bazında devamsızlık | izinli/raporlu özeti
    vardiya = s.vardiya_bazinda_devamsizlik()
    izin = s.izin_ozeti()
    r1 = _blok_tablo(ws, 9, SOL, "VARDİYA BAZINDA DEVAMSIZLIK",
                     [("Vardiya", 4, "left"), ("Devamsız Kişi Sayısı", 2, "center")], vardiya,
                     toplam=("TOPLAM", sum(n for _, n in vardiya)), bos="Devamsız personel bulunmuyor.")
    r2 = _blok_tablo(ws, 9, SAG_BLOK, "İZİNLİ / RAPORLU PERSONEL ÖZETİ",
                     [("Durum", 4, "left"), ("Kişi Sayısı", 2, "center")], izin,
                     toplam=("TOPLAM", sum(n for _, n in izin)), bos="İzinli/raporlu personel bulunmuyor.")

    # 2. sıra: devamsız personel listesi | departman bazında devamsızlık oranı
    devamsiz = [(k.ad, k.departman, k.vardiya_etiketi) for k in s.devamsizlar]
    r = max(r1, r2) + 1
    r1 = _blok_tablo(ws, r, SOL, "DEVAMSIZ PERSONEL",
                     [("Ad Soyad", 2, "left"), ("Departman", 3, "left"), ("Vardiya", 1, "center")], devamsiz,
                     bos="Devamsız personel bulunmuyor.")
    r2 = _blok_tablo(ws, r, SAG_BLOK, "DEPARTMAN BAZINDA DEVAMSIZLIK ORANI",
                     [("Departman", 3, "left"), ("Toplam Personel", 1, "center"), ("Devamsız", 1, "center"),
                      ("Oran (%)", 1, "center")], s.departman_devamsizlik(), bos="Devamsız personel bulunmuyor.",
                     bicim=lambda h, j, _: setattr(h, "number_format", "0.0") if j == 3 else None)

    # 3. sıra (tam genişlik): geç giriş
    gec = [(k.ad, k.departman, dk_metin(k.giris), k.vardiya_etiketi, k.gecikme) for k in s.gec_girenler]

    def gec_bicim(h, j, kayit):
        if j == 4 and kayit[4] >= 30:
            h.font = _font(10, True, KIRMIZI)

    r = _blok_tablo(ws, max(r1, r2) + 1, SOL, f"GEÇ GİRİŞ (VARDİYAYA GÖRE, {s.gec_esik} DK VE ÜZERİ)",
                    [("Ad Soyad", 3, "left"), ("Departman", 4, "left"), ("Giriş Saati", 2, "center"),
                     ("Vardiya", 2, "center"), ("Gecikme (dk)", 2, "center")], gec,
                    toplam=("TOPLAM", "", "", "", len(gec)) if gec else None,
                    bos="Geç giriş yapan kişi bulunmuyor.", bicim=gec_bicim)

    if s.notlar:
        r += 1
        _alan(ws, r, 1, SUTUN, "NOTLAR", _font(11, True, MUREKKEP), hiza=Alignment(vertical="bottom"),
              kenar=Border(bottom=Side(style="medium", color=ZEYTIN)))
        ws.row_dimensions[r].height = 22
        for not_metni in s.notlar:
            r += 1
            _alan(ws, r, 1, SUTUN, f"•  {not_metni}", _font(9.5, renk="3A473A"),
                  hiza=Alignment(wrap_text=True, vertical="top", indent=1))
            ws.row_dimensions[r].height = 14 * max(1, -(-len(not_metni) // 150)) + 3
    _yazdirma(ws, s, yatay=True)


# ----------------------------------------------------------------- liste sekmeleri
def _baslik_satiri(ws, metin, s: Sonuc, son_sutun):
    _alan(ws, 1, 1, son_sutun, f"{metin}  ·  {tarih_metin(s.gun)} {GUN_ADLARI[s.gun.weekday()]}",
          _font(13, True, "FFFFFF"), _dolgu(MUREKKEP), Alignment(vertical="center", indent=1))
    ws.row_dimensions[1].height = 30
    ws.row_dimensions[2].height = 8


def _liste(ws, satir, sutunlar, veriler, genislikler, durum_sutunu=None, izin_satiri=None, toplam=None, bos=None):
    """Düz tablo (birleştirme yok): koyu başlık, zebra satır, renkli durum, filtre. Sonraki boş satırı döner."""
    for j, ad in enumerate(sutunlar, 1):
        h = ws.cell(satir, j, ad)
        h.font, h.fill = _font(10, True, "FFFFFF"), _dolgu(MUREKKEP)
        h.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[satir].height = 24
    bas = satir
    satir += 1
    if not veriler and bos:
        _alan(ws, satir, 1, len(sutunlar), bos, _font(10, renk=SOLUK, italik=True), _dolgu(ZEBRA),
              Alignment(indent=1, vertical="center"))
        return satir + 1
    for i, kayit in enumerate(veriler):
        for j, v in enumerate(kayit, 1):
            h = ws.cell(satir, j, v)
            h.font = _font()
            h.border = Border(bottom=INCE)
            h.alignment = Alignment(horizontal="right" if isinstance(v, (int, float)) else "left",
                                    vertical="center", indent=1)
            if i % 2:
                h.fill = _dolgu(ZEBRA)
            if durum_sutunu == j:
                _durum_bicimi(h, v, izinli=izin_satiri(i) if izin_satiri else False)
        ws.row_dimensions[satir].height = 18
        satir += 1
    if toplam is not None:
        for j, v in enumerate(toplam, 1):
            h = ws.cell(satir, j, v)
            h.font, h.fill = _font(10, True, MUREKKEP), _dolgu(NANE)
            h.border = Border(top=Side(style="thin", color=ZEYTIN))
            h.alignment = Alignment(horizontal="right" if isinstance(v, (int, float)) else "left", indent=1)
        satir += 1
    if veriler:
        ws.auto_filter.ref = f"A{bas}:{get_column_letter(len(sutunlar))}{bas + len(veriler)}"
    for j, g in enumerate(genislikler, 1):
        ws.column_dimensions[get_column_letter(j)].width = g
    return satir


def _genislikler(sutunlar, veriler, en_az=10, en_cok=60):
    # başlıkta +7: filtre oku yazının üstüne binmesin
    return [min(en_cok, max(en_az, len(str(ad)) + 7, *(len(str(k[j])) + 4 for k in veriler)))
            for j, ad in enumerate(sutunlar)]


def _departman_sayilari(ws, s: Sonuc):
    veriler = s.departman_iceride()
    _baslik_satiri(ws, "Departmanlara Göre Bugün İçeride Olan Personel", s, 12)  # grafiğin üstünü de kaplar
    _liste(ws, 3, ["Departman", "Kişi Sayısı"], veriler, [36, 14],
           toplam=("TOPLAM", sum(n for _, n in veriler)), bos="Bugün içeride personel yok.")
    ws.freeze_panes = "A4"
    _yazdirma(ws, s, yatay=True)
    if not veriler:
        return
    n = len(veriler)
    grafik = BarChart()
    grafik.type = "bar"
    grafik.style = 2
    grafik.varyColors = False
    grafik.legend = None
    grafik.gapWidth = 45
    grafik.add_data(Reference(ws, min_col=2, min_row=3, max_row=n + 3), titles_from_data=True)
    grafik.series[0].cat = AxDataSource(strRef=StrRef(f=f"'{ws.title}'!$A$4:$A${n + 3}"))
    grafik.series[0].graphicalProperties = GraphicalProperties(solidFill=ZEYTIN, ln=LineProperties(noFill=True))
    grafik.x_axis.scaling.orientation = "maxMin"
    grafik.x_axis.delete = False
    grafik.x_axis.majorTickMark = "none"
    grafik.x_axis.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=CIZGI))
    grafik.x_axis.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties(sz=1000, solidFill=MUREKKEP)),
                                               endParaRPr=CharacterProperties(sz=1000))], bodyPr=None)
    grafik.y_axis.delete = True
    grafik.y_axis.majorGridlines = None
    grafik.dataLabels = DataLabelList()
    grafik.dataLabels.showVal = True
    for alan in ("showCatName", "showSerName", "showLegendKey", "showPercent", "showLeaderLines"):
        setattr(grafik.dataLabels, alan, False)
    grafik.dataLabels.position = "outEnd"
    grafik.dataLabels.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties(sz=1000, b=True, solidFill=MUREKKEP)),
                                                   endParaRPr=CharacterProperties(sz=1000))], bodyPr=None)
    grafik.graphical_properties = GraphicalProperties(ln=LineProperties(noFill=True))
    grafik.height = max(6.0, 0.8 * n + 1.5)
    grafik.width = 17
    ws.add_chart(grafik, "D3")


def _kisi_listesi(kisiler, vardiya_sutunu=True):
    sutunlar = ["Ad Soyad", "Departman", "Giriş Saati", "Çıkış Saati", "Durum"]
    if vardiya_sutunu:
        sutunlar.append("Vardiyası (Devamsız İçin)")
    veriler = []
    for k in kisiler:
        satir = [k.ad, k.departman, dk_metin(k.giris), dk_metin(k.cikis), k.durum]
        if vardiya_sutunu:
            satir.append(k.vardiya_etiketi if k.vardiya else "-")
        veriler.append(satir)
    return sutunlar, veriler


def _gunluk_puantaj(ws, s: Sonuc):
    sutunlar, veriler = _kisi_listesi(s.kisiler)
    _baslik_satiri(ws, "Günlük Giriş Puantajı", s, len(sutunlar))
    _liste(ws, 3, sutunlar, veriler, _genislikler(sutunlar, veriler), durum_sutunu=5,
           izin_satiri=lambda i: bool(s.kisiler[i].izin))
    ws.freeze_panes = "B4"
    _yazdirma(ws, s, yatay=False, tekrar="3:3")


def _raporlu_izinli(ws, s: Sonuc):
    veriler = [(k.ad, k.departman, k.izin, k.aciklama or "-") for k in s.izinliler]
    sutunlar = ["Ad Soyad", "Departman", "Durum", "Açıklama"]
    _baslik_satiri(ws, "Raporlu / İzinli Personel", s, len(sutunlar))
    _liste(ws, 3, sutunlar, veriler, _genislikler(sutunlar, veriler), durum_sutunu=3,
           izin_satiri=lambda i: True, bos="Raporlu/izinli personel bulunmuyor.")
    ws.freeze_panes = "B4"
    _yazdirma(ws, s, yatay=True, tekrar="3:3")


def _hafta_sonu(ws, gun, kisiler, s: Sonuc):
    _alan(ws, 1, 1, 5, f"{tarih_metin(gun)} Hafta Sonu Mesaisi", _font(13, True, "FFFFFF"), _dolgu(MUREKKEP),
          Alignment(vertical="center", indent=1))
    ws.row_dimensions[1].height = 30
    sayac = {}
    for k in kisiler:
        sayac[k.departman] = sayac.get(k.departman, 0) + 1
    ozet = sorted(sayac.items(), key=lambda x: -x[1])
    r = _liste(ws, 3, ["Departman", "Kişi Sayısı"], ozet, [], toplam=("TOPLAM", len(kisiler)))
    ws.auto_filter.ref = None
    sutunlar, veriler = _kisi_listesi(kisiler, vardiya_sutunu=False)
    genislik = _genislikler(sutunlar, veriler)
    genislik[0] = max([genislik[0]] + [len(str(d)) + 4 for d, _ in ozet])
    r = _liste(ws, r + 2, sutunlar, veriler, genislik)
    plan = s.hafta_sonu_plan.get(gun)
    if plan:  # panodaki gibi: plandaki CUMARTESİ / PAZAR listesiyle karşılaştırma
        gelmeyen = [(x["ad"], x["departman"], x["vardiya"]) for x in plan["planli"] if not x["geldi"]]
        _alan(ws, r + 1, 1, 5, f"Planlı {len(plan['planli'])} · plandan gelen {len(plan['planli']) - len(gelmeyen)} · "
              f"planlı olup gelmeyen {len(gelmeyen)} · plan dışı gelen {len(plan['plansiz'])} (kaynak: {plan['plan_dosyasi']})",
              _font(10, True, MUREKKEP), None, Alignment(vertical="center"))
        r = _liste(ws, r + 2, ["Planlı Olup Gelmeyen", "Departman", "Planlanan Vardiya"], gelmeyen, genislik,
                   bos="Planlı olup gelmeyen yok.")
        if plan["plansiz"]:
            _liste(ws, r + 1, ["Plan Dışı Gelen"], [(a,) for a in plan["plansiz"]], genislik)
    ws.auto_filter.ref = None
    _yazdirma(ws, s, yatay=False)


def _vardiya_ozeti(s: Sonuc) -> list:
    """[(vardiya, planlı, gelen, vardiyası başlamadı, devamsız, izinli)] stajyerler hariç (panodaki Vardiya Özeti)."""
    sayac = {}
    for k in s.kisiler:
        if k.stajyer:
            continue
        d = sayac.setdefault(k.vardiya, [0, 0, 0, 0, 0])
        d[0] += 1
        d[1] += k.durum == MEVCUT
        d[2] += k.durum == HENUZ
        d[3] += k.durum == DEVAMSIZ
        d[4] += bool(k.izin)
    sira = sorted(sayac.items(), key=lambda x: (x[0] is None, x[0] or (0, 0)))
    return [(vardiya_etiketi(v_), *d) for v_, d in sira]  # panodakiyle aynı etiket (boşsa "Vardiya Bilgisi Yok/Eşleşmedi")


def _devamsiz_gec(ws, s: Sonuc):
    """Panodaki listelerin aynısı: devamsız personel, geç girenler ve vardiya özeti."""
    sutunlar = ["Ad Soyad", "Departman", "Vardiya", "Giriş Saati", "Gecikme (dk)", "Açıklama"]
    _baslik_satiri(ws, "Devamsız Personel, Geç Giriş ve Vardiya Özeti", s, len(sutunlar))
    alt = lambda r, metin: _alan(ws, r, 1, len(sutunlar), metin, _font(11, True, MUREKKEP), None, Alignment(vertical="center"))
    devamsiz = [(k.ad, k.departman, k.vardiya_etiketi if k.vardiya else "-", "-", "-", k.aciklama or "-") for k in s.devamsizlar]
    gec = [(k.ad, k.departman, k.vardiya_etiketi, dk_metin(k.giris), k.gecikme, k.aciklama or "-") for k in s.gec_girenler]
    genislik = _genislikler(sutunlar, devamsiz + gec)
    alt(3, f"Devamsız Personel ({len(devamsiz)} kişi)")
    r = _liste(ws, 4, sutunlar, devamsiz, genislik, bos="Devamsız personel yok.")
    alt(r + 1, f"Geç Giriş ({s.gec_esik} dk ve üzeri, {len(gec)} kişi)")
    r = _liste(ws, r + 2, sutunlar, gec, genislik, bos="Geç giriş yok.")
    vo = _vardiya_ozeti(s)
    alt(r + 1, "Vardiya Özeti (stajyerler hariç)")
    _liste(ws, r + 2, ["Vardiya", "Planlı", "Gelen", "Vardiyası Başlamadı", "Devamsız", "İzinli / Raporlu"], vo, genislik,
           toplam=("TOPLAM", *(sum(x[i] for x in vo) for i in range(1, 6))) if vo else None, bos="Vardiya bilgisi yok.")
    ws.auto_filter.ref = None
    ws.freeze_panes = "A3"
    _yazdirma(ws, s, yatay=True)


def _onceki_gun(ws, g, s: Sonuc):
    """Kesinleşmiş önceki gün: devamsız/izinli, olası eksik kart, departman bazında hafta tatili."""
    t = g["gun"]
    _alan(ws, 1, 1, 6, f"{tarih_metin(t)} {GUN_ADLARI[t.weekday()]} · Kesinleşmiş Devamsızlık, Eksik Kart, Hafta Tatili",
          _font(13, True, "FFFFFF"), _dolgu(MUREKKEP), Alignment(vertical="center", indent=1))
    ws.row_dimensions[1].height = 30
    alt = lambda r, metin: _alan(ws, r, 1, 6, metin, _font(11, True, MUREKKEP), None, Alignment(vertical="center"))
    sutunlar = ["Ad Soyad", "Departman", "Durum", "Giriş Saati", "Çıkış Saati", "Açıklama"]
    devamsiz = [(k.ad, k.departman, k.durum, dk_metin(k.giris), dk_metin(k.cikis), k.aciklama or "-")
                for k in g["devamsiz_izinli"]]
    eksik = [(k.ad, k.departman, k.durum, dk_metin(k.giris), dk_metin(k.cikis), k.aciklama or "-") for k in g["eksik_kart"]]
    genislik = _genislikler(sutunlar, devamsiz + eksik)
    alt(3, f"Devamsız / İzinli ({len(devamsiz)} kişi)")
    r = _liste(ws, 4, sutunlar, devamsiz, genislik, durum_sutunu=3,
               izin_satiri=lambda i: bool(g["devamsiz_izinli"][i].izin), bos="Devamsız ya da izinli personel yok.")
    alt(r + 1, f"Olası Eksik Kart ({len(eksik)} kişi) · gece vardiyası nedeniyle hatalı olabilir, kontrol ediniz")
    r = _liste(ws, r + 2, sutunlar, eksik, genislik, bos="Eksik kart okutan personel yok.")
    tatil = list(g["tatil"].items())
    alt(r + 1, f"Hafta Tatili ({sum(n for _, n in tatil)} kişi, devamsızlık sayılmaz)")
    _liste(ws, r + 2, ["Departman", "Kişi Sayısı"], tatil, genislik, toplam=("TOPLAM", sum(n for _, n in tatil)) if tatil else None,
           bos="Hafta tatilinde personel yok.")
    ws.auto_filter.ref = None
    _yazdirma(ws, s, yatay=True)


def _kadro_dagilimi(ws, s: Sonuc):
    """Power BI 'Departman (Grup) Aktif Çalışan Kişi Sayıları' ekranının karşılığı."""
    veriler = [(g, k, m, k + m) for g, k, m in s.kadro_ozeti]
    _baslik_satiri(ws, "Departman (Grup) Aktif Çalışan Kişi Sayıları", s, 14)
    _liste(ws, 3, ["Departman Grubu", "Kadrolu", "Mevsimlik", "Toplam"], veriler, [30, 12, 12, 12],
           toplam=("TOPLAM", sum(v[1] for v in veriler), sum(v[2] for v in veriler), sum(v[3] for v in veriler)),
           bos="PERLİST veya mevsimlik listesi bulunamadığı için hesaplanamadı.")
    ws.auto_filter.ref = None
    ws.freeze_panes = "A4"
    _yazdirma(ws, s, yatay=True)
    if not veriler:
        return
    n = len(veriler)
    grafik = BarChart()
    grafik.type, grafik.grouping, grafik.overlap = "bar", "stacked", 100
    grafik.style = 2
    grafik.gapWidth = 45
    grafik.add_data(Reference(ws, min_col=2, max_col=3, min_row=3, max_row=n + 3), titles_from_data=True)
    for seri, renk in zip(grafik.series, (ZEYTIN, YAPRAK)):
        seri.cat = AxDataSource(strRef=StrRef(f=f"'{ws.title}'!$A$4:$A${n + 3}"))
        seri.graphicalProperties = GraphicalProperties(solidFill=renk, ln=LineProperties(noFill=True))
    grafik.x_axis.scaling.orientation = "maxMin"
    grafik.x_axis.delete = False
    grafik.x_axis.majorTickMark = "none"
    grafik.x_axis.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties(sz=1000, solidFill=MUREKKEP)),
                                               endParaRPr=CharacterProperties(sz=1000))], bodyPr=None)
    grafik.y_axis.delete = True
    grafik.y_axis.majorGridlines = None
    grafik.legend.position = "b"
    grafik.dataLabels = DataLabelList()
    grafik.dataLabels.showVal = True
    for alan in ("showCatName", "showSerName", "showLegendKey", "showPercent", "showLeaderLines"):
        setattr(grafik.dataLabels, alan, False)
    grafik.dataLabels.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties(sz=1000, b=True, solidFill="FFFFFF")),
                                                   endParaRPr=CharacterProperties(sz=1000))], bodyPr=None)
    grafik.height = max(7.0, 1.0 * n + 2.5)
    grafik.width = 17
    ws.add_chart(grafik, "F3")

    # Power BI'daki gibi büyük toplam + kadrolu/mevsimlik halka grafiği
    t = n + 4  # TOPLAM satırı
    r = t + 2
    _alan(ws, r, 1, 4, "TOPLAM AKTİF ÇALIŞAN", _font(10, True, "FFFFFF"), _dolgu(MUREKKEP),
          Alignment(indent=1, vertical="bottom"))
    _alan(ws, r + 1, 1, 4, s.toplam, _font(36, True, "FFFFFF"), _dolgu(MUREKKEP), Alignment(indent=1, vertical="center"))
    _alan(ws, r + 2, 1, 4, f"Kadrolu {s.kadrolu}  ·  Mevsimlik {s.mevsimlik}", _font(10, renk="B9CDA8"),
          _dolgu(MUREKKEP), Alignment(indent=1, vertical="top"))
    for satir, y in ((r, 20), (r + 1, 48), (r + 2, 20)):
        ws.row_dimensions[satir].height = y
    from openpyxl.chart import DoughnutChart
    from openpyxl.chart.series import DataPoint
    halka = DoughnutChart(holeSize=58)
    halka.add_data(Reference(ws, min_col=2, max_col=3, min_row=t), from_rows=True, titles_from_data=False)
    halka.set_categories(Reference(ws, min_col=2, max_col=3, min_row=3))
    for i, renk in enumerate((ZEYTIN, YAPRAK)):
        halka.series[0].dPt.append(DataPoint(idx=i, spPr=GraphicalProperties(solidFill=renk)))
    halka.dataLabels = DataLabelList()
    halka.dataLabels.showVal = True
    for alan in ("showCatName", "showSerName", "showLegendKey", "showPercent", "showLeaderLines"):
        setattr(halka.dataLabels, alan, False)
    halka.legend.position = "b"
    halka.title = "Kadrolu / Mevsimlik"
    halka.height, halka.width = 7.5, 9
    ws.add_chart(halka, f"F{max(n + 10, 18)}")


IZIN_SUTUNLARI = ["Ad Soyad", "Sicil", "Görev", "Çalışma Düzeni", "İzin Kıdem Tarihi", "Excel Bakiyesi",
                  "Sonradan Değişim", "Kalan Gün"]


def _degisim(k) -> float:
    """Excel tarihinden sonra uygulamada işlenen kullanım / düzeltme / hakediş toplamı (EKLE hariç)."""
    return sum(h["gun"] for h in k.get("hareketler", []) if h["islem"] != "EKLE")


def _izin_bakiyeleri(ws, s: Sonuc):
    """Departman toplamları + altında departman başlığına bağlı, açılıp kapanan kişi listesi.
    Excel Bakiyesi: yüklenen izin dosyasındaki 'Kalan Gün'; Sonradan Değişim: o tarihten sonra uygulamada
    girilen kullanım (-), düzeltme (+/-) ve yıl dönümü hakedişleri (+); Kalan Gün = ikisinin toplamı."""
    son = len(IZIN_SUTUNLARI)
    _baslik_satiri(ws, "Mavi Yaka Yıllık İzin Bakiyeleri", s, son)
    kaynak = s.izin_kaynagi
    tarih = f"{s.izin_bakiye_tarihi:%d.%m.%Y}" if s.izin_bakiye_tarihi else _dosya_tarihi(kaynak) if kaynak else ""
    _alan(ws, 2, 1, son, f"Kaynak: {kaynak.name} ({tarih} itibarıyla; sonraki kullanım ve hakedişler işlenmiştir)"
          if kaynak else "", _font(9, renk=SOLUK, italik=True), hiza=Alignment(indent=1, vertical="center"))
    ws.row_dimensions[2].height = 16
    ozet = s.izin_departman_ozeti()
    if not s.izin_bakiyeleri:
        _alan(ws, 4, 1, son, "Yıllık izin raporu bulunamadı. Dosyalar sayfasından 'Yıllık İzin Raporu' kartına yükleyin.",
              _font(10, renk=SOLUK, italik=True), _dolgu(ZEBRA), Alignment(indent=1))
        _yazdirma(ws, s, yatay=True)
        return

    kisiler = {}
    for k in s.izin_bakiyeleri:
        kisiler.setdefault(k["departman"], []).append(k)
    tablo = []
    for d, n, _, _, kalan, eksi in ozet:
        degisim = sum(_degisim(k) for k in kisiler[d])
        tablo.append((d, n, round(kalan - degisim, 1), round(degisim, 1), kalan, eksi))
    r = _liste(ws, 4, ["Departman", "Kişi", "Excel Bakiyesi", "Sonradan Değişim", "Kalan Gün", "Eksi Bakiyeli Kişi"],
               tablo, [],
               toplam=("TOPLAM", sum(x[1] for x in tablo), round(sum(x[2] for x in tablo), 1),
                       round(sum(x[3] for x in tablo), 1), sum(x[4] for x in tablo), sum(x[5] for x in tablo)))
    ws.auto_filter.ref = None

    r += 1
    _alan(ws, r, 1, son, "KİŞİ BAZLI LİSTE  ·  departman satırının solundaki + işaretine tıklayarak açın",
          _font(11, True, MUREKKEP), hiza=Alignment(vertical="bottom"),
          kenar=Border(bottom=Side(style="medium", color=ZEYTIN)))
    ws.row_dimensions[r].height = 22
    r += 1
    for j, ad in enumerate(IZIN_SUTUNLARI, 1):
        h = ws.cell(r, j, ad)
        h.font, h.fill = _font(10, True, "FFFFFF"), _dolgu(MUREKKEP)
        h.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[r].height = 24
    r += 1
    ws.sheet_properties.outlinePr.summaryBelow = False
    for dep, n, _, _, kalan, eksi in ozet:
        ek = f" · {eksi} kişi eksi bakiyede" if eksi else ""
        _alan(ws, r, 1, son - 1, f"{dep}  ({n} kişi{ek})", _font(10, True, MUREKKEP), _dolgu(NANE),
              Alignment(indent=1, vertical="center"), Border(top=Side(style="thin", color=ZEYTIN)))
        h = ws.cell(r, son, kalan)
        h.font, h.fill, h.border = _font(10, True, MUREKKEP), _dolgu(NANE), Border(top=Side(style="thin", color=ZEYTIN))
        ws.row_dimensions[r].height = 20
        r += 1
        for i, k in enumerate(sorted(kisiler[dep], key=lambda x: (x["kalan"], x["ad"]))):
            degisim = _degisim(k)
            excel = k.get("excel_kalan")
            degerler = [k["ad"], k.get("sicil") or "-", k["gorev"] or "-", f"Haftada {k.get('duzen', 6)} gün",
                        k["kidem"], "Uygulamadan eklendi" if excel is None else excel, degisim or "-", k["kalan"]]
            for j, v in enumerate(degerler, 1):
                h = ws.cell(r, j, v)
                h.font = _font(kalin=j == son, renk=KIRMIZI if j == son and v < 0 else "1F2A1F")
                h.border = Border(bottom=INCE)
                h.alignment = Alignment(horizontal="right" if j > 4 else "left", indent=1)
                if j == 5:
                    h.number_format = "DD.MM.YYYY"
                if i % 2:
                    h.fill = _dolgu(ZEBRA)
            ws.row_dimensions[r].outlineLevel = 1
            ws.row_dimensions[r].hidden = True
            r += 1
    for j, g in enumerate([32, 10, 18, 17, 16, 18, 16, 12], 1):
        ws.column_dimensions[get_column_letter(j)].width = g
    ws.freeze_panes = "A4"
    _yazdirma(ws, s, yatay=True)


def _dosya_tarihi(yol):
    from datetime import datetime
    try:
        return f"{datetime.fromtimestamp(Path(yol).stat().st_mtime):%d.%m.%Y}"
    except OSError:
        return "-"


# ----------------------------------------------------------------- ortak
def _yazdirma(ws, s: Sonuc, yatay=True, tekrar=None):
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape" if yatay else "portrait"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.print_options.horizontalCentered = True
    ws.oddFooter.left.text = f"Zeytursan Günlük Puantaj Raporu · {tarih_metin(s.gun)}"
    ws.oddFooter.left.size = ws.oddFooter.right.size = 8
    ws.oddFooter.right.text = "Sayfa &P / &N"
    if tekrar:
        ws.print_title_rows = tekrar


def yaz(sonuc: Sonuc, klasor, uzerine_yaz=False, ayri_devamsiz=False) -> Path:
    """ayri_devamsiz: 'Devamsız ve Geç Giriş' sayfası da eklensin mi (aynı listeler Yönetici Özeti'nde zaten var)."""
    yol = Path(klasor) / dosya_adi(sonuc)
    if yol.exists() and not uzerine_yaz:
        raise FileExistsError(yol)
    wb = Workbook()
    _yonetici_ozeti(wb.active, sonuc)
    wb.active.title = "Yönetici Özeti"
    _departman_sayilari(wb.create_sheet("Departman Çalışan Sayıları"), sonuc)
    _gunluk_puantaj(wb.create_sheet("Günlük Giriş Puantajı"), sonuc)
    if ayri_devamsiz:
        _devamsiz_gec(wb.create_sheet("Devamsız ve Geç Giriş"), sonuc)
    _raporlu_izinli(wb.create_sheet("Raporlu-İzinli Personel"), sonuc)
    for g in sonuc.kesin_gunler:
        _onceki_gun(wb.create_sheet(f"{g['gun']:%d.%m} Önceki Gün"), g, sonuc)
    _kadro_dagilimi(wb.create_sheet("Kadro Dağılımı"), sonuc)
    _izin_bakiyeleri(wb.create_sheet("Yıllık İzin Bakiyeleri"), sonuc)
    for gun, kisiler in sonuc.hafta_sonu.items():
        _hafta_sonu(wb.create_sheet(hafta_sonu_sekme_adi(gun)), gun, kisiler, sonuc)
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.tabColor = MUREKKEP if ws.title == "Yönetici Özeti" else ZEYTIN
    Path(klasor).mkdir(parents=True, exist_ok=True)
    # Önce geçici dosyaya yazılır; eski rapor silinmez, 'eski' klasörüne taşınır, sonra yenisi yerine konur
    # '~$' ile başlayan geçici ad: geçmiş okuyucusu ve klasör taramaları bu dosyayı rapor sanmaz
    gecici = yol.with_name(f"~$tmp{os.getpid()}-{yol.name}")
    try:
        wb.save(gecici)
        tasinan = yedek.eskiye_tasi(yol)
        try:
            gecici.replace(yol)
        except OSError:
            if tasinan and not yol.exists():
                tasinan.replace(yol)  # yenisi konamadıysa eskisi yerine döner
            raise
    except PermissionError:
        raise PermissionError(f"Rapor dosyası açık olduğu için yazılamadı, lütfen kapatıp tekrar deneyin: {yol}")
    finally:
        gecici.unlink(missing_ok=True)
    return yol
