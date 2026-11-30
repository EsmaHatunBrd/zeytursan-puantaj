"""Gerçek klasör yapısını taklit eden sahte (sentetik) test verisi üretir.

Tüm isimler uydurmadır. Üretilen yapı:
  test_verisi/Puantaj_Ayarlar.xlsx       (sentetik isimlerle doldurulmuş istisnalar)
  test_verisi/NARSOFT- PUANTAJ/
    Zeytursan Personel Liste (PERLİST).xlsx
    MEVSİMLİK ÇALIŞMA LİSTESİ 2026..xlsx
    42. hafta vardiya planı.xlsx      (eski hafta, seçilmemeli)
    43. hafta vardiya planı.xlsx      (güncel hafta)
    EKİM PUANTAJ/
      26102026081500Rapor.xlsx        (tam puantaj, 24-26.10 penceresi)
      26.10.2026 İzin Kodları.xlsx    (tuzak: farklı sütun yapısı)
    GÜNLÜK PUANTAJ RAPORU/

Rapor tarihi T = 26.10.2026 (Pazartesi), rapor saati varsayımı 10:00.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

PROJE = Path(__file__).resolve().parent.parent
KOK = PROJE / "test_verisi" / "NARSOFT- PUANTAJ"
T = date(2026, 10, 26)


def B(s):
    """Türkçe büyük harf (Python'un upper()'ı i -> I yapar)."""
    return s.replace("i", "İ").replace("ı", "I").upper()


# (ad, soyad, plan sekmesi, plan departmanı, plan vardiya, statü, senaryo)
# statü: K=Kadrolu (PERLİST), M=Mevsimlik Aktif, MP=Mevsimlik Pasif, S=Lise stajyeri, -=hiçbiri
# senaryo -> T günü Narsoft kaydı: (giriş, çıkış, durum)
KISILER = [
    # Beyaz Yaka
    ("Deniz", "Aydın", "Beyaz Yaka", "Muhasebe", "08:00 18:00", "K", ("07:55", "", "")),
    ("Ceren", "Yıldız", "Beyaz Yaka", "Yurt Dışı Satış", "08:00 18:00", "K", ("09:05", "", "")),   # vardiya istisnası 09:00 -> geç değil
    ("Burak", "Öztürk", "Beyaz Yaka", "Yurt İçi Satış", "08:00 18:00", "K", ("08:40", "", "")),     # geç 40 dk
    ("Selma", "Koç", "Beyaz Yaka", "Bayiler Satış ve Operasyon", "08:00 18:00", "K", ("", "", "DEVAMSIZ")),  # doğum sonrası istisnası
    ("Mert", "Şahin", "Beyaz Yaka", "Satın Alma", "08:00 18:00", "K", ("", "", "YILLIK")),
    ("Gizem", "Arslan", "Beyaz Yaka", "Ar-Ge", "08:00 18:00", "K", ("08:01", "", "")),
    ("Onur", "Kaya", "Beyaz Yaka", "ÜR-GE", "08.00/18.00", "K", ("", "", "")),                       # devamsız (kodsuz)
    # İnsan Kaynakları
    ("Elçin", "Bulut", "İnsan Kaynakları", "İnsan Kaynakları", "08:00-16:00", "K", ("07:50", "", "")),
    ("Tuncay", "Ekinci", "İnsan Kaynakları", "Obasan - Yemekhane", "08:00 16:00", "K", ("08:16", "", "")),  # geç 16 dk
    ("Kaan", "Demirtaş", "İnsan Kaynakları", "İnsan Kaynakları", "08:00 16:00", "S", ("", "", "DEVAMSIZ")),  # lise stajyeri
    # Üretim
    ("Ayten", "Çelik", "Üretim", "Üretim", "08:00 16:00", "M", ("07:58", "", "")),
    ("Fadime", "Kurt", "Üretim", "Üretim", "08:00 16:00", "M", ("08:03", "", "")),
    ("Hülya", "Erdem", "Üretim", "Üretim", "08:00 16:00", "M", ("", "", "DEVAMSIZ")),
    ("Sevgi", "Aksoy", "Üretim", "Üretim", "08:00 16:00", "M", ("", "", "ISTIRAHAT")),
    ("Nurcan", "Polat", "Üretim", "Üretim", "16.00 00.00", "M", ("", "", "")),                   # vardiyası henüz başlamadı
    ("Gülten", "Yavuz", "Üretim", "Üretim", "00:00 08:00", "M", ("", "07:58", "")),              # gece vardiyası: çıkış var giriş yok
    ("Remziye", "Taş", "Üretim", "Üretim", "RAPORLU", "M", ("", "", "DEVAMSIZ")),                # plan notu RAPORLU
    ("Zehra", "Güneş", "Üretim", "Üretim", "08:00 16:00", "M", ("", "", "UCRSIZ")),
    ("Leyla", "Doğan", "Üretim", "Üretim", "08:00 16:00", "MP", ("07:59", "", "")),              # mevsimlik pasif ama Narsoft'ta var -> not
    ("Saniye", "Özkan", "Üretim", "Proses-Üretim", "08:00 16:00", "M", ("", "", "ANALIK")),
    ("Kadriye", "Uçar", "Üretim", "Üretim", "16:00 24:00", "M", ("", "", "DEVAMSIZ")),          # 24:00, vardiya başlamadı
    # Lojistik
    ("Hakan", "Turan", "Depo", "Depo ve Sevkiyat", "08:00 16:00", "K", ("07:45", "", "")),
    ("Volkan", "Işık", "Depo", "Depo - Forklift", "08:00 16:00", "K", ("", "", "DEVAMSIZ")),
    ("Erkan", "Sarı", "Depo", "Sevkiyat", "08:00 16:00", "K", ("", "", "DEVAMSIZ")),            # kalıcı istisna 16:00-00:00
    ("Cemal", "Ateş", "Depo", "Depo", "08:00 16:00", "K", ("", "", "IS KAZASI")),
    # Sebze Kabul
    ("Melike", "Karaca", "Sebze Kabul Operasyon", "Sebze Kabul Operasyon", "08:00 16:00", "M", ("08:00", "", "")),
    ("Songül", "Bozkurt", "Sebze Kabul Operasyon", "Sebze Kabul Operasyon", "08:00 16:00", "M", ("", "", "DEVAMSIZ")),  # süreli izin kaydı
    ("Necmi", "Kılıç", "Sebze Kabul Operasyon", "Sebze Kabul Operasyon", "08:00 16:00", "M", ("", "", "DEVAMSIZ")),   # süresi dolmuş izin kaydı -> devamsız
    ("Tülay", "Acar", "Sebze Kabul Operasyon", "Sebze Kabul Operasyon", "İzinli-{t+4} tarihinde iş başı yapacaktır.", "M", ("", "", "")),
    ("Yusuf", "Eren", "Sebze Kabul Operasyon", "Sebze Kabul Operasyon", "08:00 16:00", "M", ("", "", "EVLENME")),
    # Kalite / Bakım / Etiket
    ("Pınar", "Çakır", "Kalite", "Kalite", "08:00 16:00", "K", ("07:57", "16:05", "")),          # giriş+çıkış -> içeride değil
    ("Levent", "Güler", "Bakım", "Bakım", "08:00 18:00", "K", ("08:20", "", "")),               # geç 20 dk
    ("İlker", "Ünal", "Bakım", "Bakım", "İŞTEN AYRILACAK", "K", ("07:59", "", "")),
    ("Şule", "Yalçın", "Etiket", "Etiket", "08:00 16:00", "M", ("", "", "DEVAMSIZ")),          # günlük düzeltme: kart okutmadı
    ("Oya", "Tekin", "Etiket", "Etiket", "08:00 16:00", "M", ("", "", "")),                     # günlük düzeltme: izinli
]

# Vardiya planında yok, Narsoft'ta var
NARSOFT_EK = [
    ("Batuhan", "Ersoy", "BAKIM", "K", ("07:52", "", "")),            # sabit departman istisnası -> not düşülmez
    ("Efe", "Oral", "URETIM", "S", ("", "", "DEVAMSIZ")),             # lise stajyeri, planda yok
    ("Ramazan", "Cengiz", "DEPO", "-", ("08:10", "", "")),            # eşleşmeyen -> not
]

# Narsoft'ta hiç yok (ofis/yönetim) -> rapora girmez
SADECE_PLAN = [("Feride", "Altun", "Beyaz Yaka", "Genel Müdürlük", "08:00 18:00", "K")]

# Hafta sonu mesaisi (24.10 Cumartesi)
HAFTASONU = {("Hakan", "Turan"): ("08:00", "14:00"), ("Ayten", "Çelik"): ("08:05", "13:30")}


def tam_ad(a, s):
    return f"{a} {s}"


def gt(t: date) -> str:
    return f"{t:%d.%m.%Y}"


def plan_notu(vardiya, t):
    return vardiya.replace("{t+4}", gt(t + timedelta(days=4)))


def narsoft_satirlari(t=T):
    """T ve önceki iki günün satırları (Narsoft'un 3 günlük penceresi)."""
    satirlar = []
    sicil = 1000
    hepsi = [(a, s, B(dep), st, sen) for a, s, _, dep, _, st, sen in KISILER] + NARSOFT_EK
    for a, s, dep, st, sen in hepsi:
        sicil += 1
        kadro = "Mavi Yaka (Mevsimlik)" if st in ("M", "MP") else "Beyaz Yaka"
        for fark in (2, 1, 0):
            g = t - timedelta(days=fark)
            if fark == 0:
                giris, cikis, durum = sen
            elif g.weekday() == 5:
                giris, cikis = HAFTASONU.get((a, s), ("", ""))
                durum = "CUMARTESİ"
            elif g.weekday() == 6:
                giris, cikis, durum = "", "", "HAFTA TATİLİ"
            else:
                giris, cikis, durum = "07:55", "16:02", ""
            satirlar.append({
                "Sicil No": sicil, "Departman Adı": dep, "Adı": B(a), "Kadro Adı": kadro,
                "Tarih": g, "Soyadı": B(s), "Giriş Saat1": giris, "Çıkış Saat1": cikis,
                "Durum": durum, "Kart No": 50000 + sicil,
            })
    return pd.DataFrame(satirlar)


def plan_yaz(yol, hafta_notu="", t=T):
    sekmeler = {}
    for a, s, sekme, dep, vardiya, _, _ in KISILER:
        sekmeler.setdefault(sekme, []).append((B(tam_ad(a, s)), dep, "Aktif", plan_notu(vardiya, t)))
    for a, s, sekme, dep, vardiya, _ in SADECE_PLAN:
        sekmeler.setdefault(sekme, []).append((B(tam_ad(a, s)), dep, "Aktif", vardiya))
    with pd.ExcelWriter(yol, engine="openpyxl") as w:
        for sekme, rows in sekmeler.items():
            df = pd.DataFrame(rows, columns=["Adı Soyadı", "Departman/Bölüm Kodu", "Personel Durumu", "VARDİYA BİLGİSİ"])
            # Gerçek dosyalardaki gibi üstte bir başlık satırı bırak
            df.to_excel(w, sheet_name=sekme, index=False, startrow=1)
            w.sheets[sekme].cell(row=1, column=1, value=f"{B(sekme)} VARDİYA LİSTESİ {hafta_notu}")
        pd.DataFrame([("AYTEN ÇELİK", "Üretim", "Aktif", "08:00 13:00")],
                     columns=["Adı Soyadı", "Departman/Bölüm Kodu", "Personel Durumu", "VARDİYA BİLGİSİ"]
                     ).to_excel(w, sheet_name="CUMARTESİ EKLENENLER", index=False)


def ayarlar_yaz(kok=KOK, t=T, yol=None):
    sys.path.insert(0, str(PROJE))
    from puantaj.ayarlar import GENEL_VARSAYILAN, sablon_olustur

    def g(n):  # T'ye göreli tarih
        return t + timedelta(days=n)

    genel = [(k, str(kok) if k == "Ana Klasör" else v, a) for k, v, a in GENEL_VARSAYILAN]
    sablon_olustur(yol or PROJE / "test_verisi" / "Puantaj_Ayarlar.xlsx", {
        "Genel": genel,
        "Vardiya İstisnaları": [
            ("Ceren Yıldız", "09:00-17:00", None, None, "Kalıcı (Selin Dönmez tipi)"),
            ("Erkan Sarı", "16:00-00:00", None, None, "Kalıcı (Sermin Akyol tipi)"),
            ("Melike Karaca", "16:00-00:00", g(-7), g(-1), "Süresi dolmuş haftalık istisna"),
        ],
        "İzin-Rapor Kayıtları": [
            ("Selma Koç", "Satış", "Doğum Sonrası Rapor", "Doğum sonrası raporludur.", None, None),
            ("Songül Bozkurt", "Sebze Kabul Operasyon", "Raporlu (Sağlık Raporu)",
             f"{gt(g(4))} tarihine kadar raporludur.", g(-6), g(4)),
            ("Sevgi Aksoy", "Üretim", "Raporlu (Sağlık Raporu)", f"{gt(g(10))} tarihine kadar raporludur.",
             None, g(10)),
            ("Necmi Kılıç", "Sebze Kabul Operasyon", "Yıllık İzin", f"{gt(g(-6))}-{gt(g(-3))} tarihlerinde yıllık izinlidir.",
             g(-6), g(-3)),
        ],
        "Lise Stajyerleri": [("Kaan Demirtaş", "İnsan Kaynakları", "08:00-16:00"), ("Efe Oral", "Üretim", None)],
        "Sabit Departman": [("Batuhan Ersoy", "Bakım", "08:00-18:00", "Vardiya planında yok")],
        "Ek Mevsimlik": [("Ayten Çelik", "Listede zaten Aktif; çift sayılmamalı")],
        "Günlük Düzeltmeler": [
            (t, "Şule Yalçın", "MEVCUT", "08:00", "Kart okutmadı"),
            (t, "Oya Tekin", "İZİN", "Yıllık İzin", f"{gt(t)} tarihinde yıllık izinlidir."),
            (g(-1), "Onur Kaya", "MEVCUT", "08:00", "Başka güne ait, uygulanmamalı"),
        ],
    })


def main(kok=KOK, t=T, ayarlar_yolu=None):
    """kok: NARSOFT- PUANTAJ klasörü, t: rapor tarihi. Varsayılanlar otomatik testlerin beklediği veridir."""
    sys.path.insert(0, str(PROJE))
    from puantaj.metin import AY_ADLARI

    ay_klasor = kok / f"{AY_ADLARI[t.month]} PUANTAJ"
    hafta = 43 if t == T else t.isocalendar().week
    ay_klasor.mkdir(parents=True, exist_ok=True)
    (kok / "GÜNLÜK PUANTAJ RAPORU").mkdir(parents=True, exist_ok=True)

    # PERLİST
    perlist = []
    for i, (a, s, _, dep, _, st, _) in enumerate(KISILER + [(*x, None) for x in SADECE_PLAN], 1):
        if st in ("K", "S"):
            perlist.append((i, B(tam_ad(a, s)), dep, "Uzman", "01.01.2020", "Kadrolu", "-"))
    perlist.append((900, "BATUHAN ERSOY", "Bakım", "Teknisyen", "01.03.2024", "Kadrolu", "E"))
    perlist.append((901, "EFE ORAL", "Üretim", "Stajyer", "01.09.2026", "Kadrolu", "E"))
    pd.DataFrame(perlist, columns=["No", "Adı Soyadı", "Departman", "Görev", "Giriş Tarihi", "Statü", "Cinsiyet"]
                 ).to_excel(kok / "Zeytursan Personel Liste (PERLİST).xlsx", index=False)

    # Mevsimlik listesi
    mev = []
    for i, (a, s, _, dep, vardiya, st, _) in enumerate(KISILER, 1):
        if st in ("M", "MP"):
            mev.append((i, tam_ad(a, s), "K", "01.04.2026", "Merkez", dep, plan_notu(vardiya, t), "", "",
                        gt(t - timedelta(days=11)) if st == "MP" else "", "Pasif" if st == "MP" else "Aktif"))
    pd.DataFrame(mev, columns=["No", "Ad-Soyad", "Cinsiyet", "Giriş Tarihi", "Lokasyon", "Bölüm", "Vardiya",
                               "Açıklama", "Cep Telefonu", "Çıkış Tarihi", "Durumu"]
                 ).to_excel(kok / f"MEVSİMLİK ÇALIŞMA LİSTESİ {t.year}..xlsx", sheet_name=f"{t.year}_Mevsimlik_Liste",
                             index=False)

    plan_yaz(kok / f"{hafta - 1}. hafta vardiya planı.xlsx", "(ESKİ)", t)
    plan_yaz(kok / f"{hafta}. hafta vardiya planı.xlsx", "", t)

    narsoft_satirlari(t).to_excel(ay_klasor / f"{t:%d%m%Y}081500Rapor.xlsx", index=False)
    pd.DataFrame([("1001", "DENİZ AYDIN", "YILLIK", gt(t))],
                 columns=["Sicil", "Ad Soyad", "Kod", "Tarih"]
                 ).to_excel(ay_klasor / f"{gt(t)} İzin Kodları.xlsx", index=False)
    ayarlar_yaz(kok, t, ayarlar_yolu)
    print(f"Sentetik veri üretildi: {kok}")


if __name__ == "__main__":
    # Deneme klasörü için: python araclar/sentetik_veri_uret.py --klasor "<yol>\NARSOFT- PUANTAJ" --tarih 27.10.2026
    import argparse
    from datetime import datetime

    ap = argparse.ArgumentParser()
    ap.add_argument("--klasor", help="NARSOFT- PUANTAJ klasörü (verilmezse test_verisi)")
    ap.add_argument("--tarih", help="Rapor tarihi GG.AA.YYYY (varsayılan 26.10.2026)")
    a = ap.parse_args()
    if a.klasor:
        kok = Path(a.klasor).resolve()
        main(kok, datetime.strptime(a.tarih, "%d.%m.%Y").date() if a.tarih else date.today(),
             kok / "Puantaj_Ayarlar.xlsx")
    else:
        main()
