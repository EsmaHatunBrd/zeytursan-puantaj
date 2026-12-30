"""Sentetik veri üzerinde uçtan uca testler.  Çalıştırma: python -m unittest discover testler"""
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import openpyxl

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE))
sys.path.insert(0, str(PROJE / "araclar"))

import sentetik_veri_uret  # noqa: E402
from puantaj import ayarlar as ay  # noqa: E402
from puantaj import motor, rapor  # noqa: E402
from puantaj.metin import baslik_harf, norm, saat_dk, vardiya_ayristir  # noqa: E402
from puantaj.okuyucular import EksikDosya  # noqa: E402

AYARLAR = PROJE / "test_verisi" / "Puantaj_Ayarlar.xlsx"
T = date(2026, 10, 26)


class MetinTestleri(unittest.TestCase):
    def test_norm_turkce_karakter_toleransi(self):
        self.assertEqual(norm("DENIZ AYDIN"), norm("Deniz Aydın"))
        self.assertEqual(norm("  şule  YALÇIN "), "SULE YALCIN")

    def test_baslik_harf(self):
        self.assertEqual(baslik_harf("GİZEM ARSLAN"), "Gizem Arslan")
        self.assertEqual(baslik_harf("IŞIK"), "Işık")

    def test_vardiya_formatlari(self):
        self.assertEqual(vardiya_ayristir("08:00 16:00"), (480, 960))
        self.assertEqual(vardiya_ayristir("16.00 00.00"), (960, 0))
        self.assertEqual(vardiya_ayristir("08.00/18.00"), (480, 1080))
        self.assertEqual(vardiya_ayristir("16:00 / 24:00"), (960, 0))
        self.assertIsNone(vardiya_ayristir("RAPORLU"))

    def test_saat(self):
        self.assertEqual(saat_dk("08:16"), 496)
        self.assertEqual(saat_dk(0.5), 720)
        self.assertIsNone(saat_dk(""))


class RaporTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sentetik_veri_uret.main()
        cls.ayarlar = ay.yukle(AYARLAR)
        cls.sonuc = motor.hesapla(cls.ayarlar, T, datetime(2026, 10, 26, 10, 0))
        cls.k = {k.ad: k for k in cls.sonuc.kisiler}

    def durum(self, ad):
        return self.k[ad].durum

    def test_kpi(self):
        s = self.sonuc
        self.assertEqual((s.kadrolu, s.mevsimlik, s.toplam), (18, 17, 35))
        self.assertEqual(s.iceride, 16)
        self.assertEqual(len(s.devamsizlar), 6)  # vardiya listesi açıklaması olan 2 kişi Narsoft'a göre devamsız

    def test_ofis_personeli_rapora_girmez(self):
        self.assertNotIn("Feride Altun", self.k)
        self.assertEqual(len(self.sonuc.kisiler), 38)

    def test_dogru_dosyalar_secildi(self):
        self.assertEqual(self.sonuc.kaynaklar["Vardiya planı"].name, "43. hafta vardiya planı.xlsx")
        self.assertEqual(self.sonuc.kaynaklar["Narsoft puantaj"].name, "26102026081500Rapor.xlsx")

    def test_gec_giris(self):
        self.assertEqual([(k.ad, k.gecikme) for k in self.sonuc.gec_girenler],
                         [("Burak Öztürk", 40), ("Levent Güler", 20), ("Tuncay Ekinci", 16)])
        self.assertEqual(self.k["Ceren Yıldız"].gecikme, 5)  # 09:00 istisnası

    def test_vardiyasi_baslamayanlar(self):
        for ad in ("Nurcan Polat", "Kadriye Uçar", "Erkan Sarı"):
            self.assertEqual(self.durum(ad), motor.HENUZ, ad)

    def test_izin_kaynaklari(self):
        self.assertEqual(self.durum("Selma Koç"), "Doğum Sonrası Rapor")         # kalıcı kayıt
        self.assertEqual(self.durum("Songül Bozkurt"), "Raporlu (Sağlık Raporu)")  # süreli kayıt
        # vardiya listesindeki açıklamalar (RAPORLU, İZİNLİ) dikkate alınmaz: Narsoft puantajı esas alınır
        self.assertEqual(self.durum("Remziye Taş"), motor.DEVAMSIZ)                # plan RAPORLU, Narsoft DEVAMSIZ
        self.assertEqual(self.durum("Tülay Acar"), motor.DEVAMSIZ)                 # plan İZİNLİ, Narsoft kodu yok
        # ...ama "kontrol edin" uyarısı ve Günün Notları önerisi çıkar
        kontrol = {x["ad"]: x["oneri"] for x in self.sonuc.plan_notu_kontrol}
        self.assertEqual(kontrol, {"Remziye Taş": "Raporlu (Sağlık Raporu)", "Tülay Acar": "Yıllık İzin"})
        self.assertTrue(self.k["Remziye Taş"].aciklama.startswith("Vardiya listesinde: RAPORLU"))
        self.assertTrue(any("Vardiya listesinde izin/rapor yazan" in n for n in self.sonuc.notlar))
        self.assertEqual(self.durum("Oya Tekin"), "Yıllık İzin")                   # günlük düzeltme
        self.assertEqual(self.durum("Yusuf Eren"), "Evlilik İzni")                 # Narsoft kodu
        self.assertEqual(self.k["Songül Bozkurt"].aciklama, "30.10.2026 tarihine kadar raporludur.")

    def test_suresi_dolan_kurallar_uygulanmaz(self):
        self.assertEqual(self.durum("Necmi Kılıç"), motor.DEVAMSIZ)          # izin 23.10'da bitti
        self.assertEqual(self.k["Melike Karaca"].vardiya, (480, 960))        # istisna 25.10'da bitti
        self.assertEqual(self.durum("Onur Kaya"), motor.DEVAMSIZ)            # düzeltme başka güne ait

    def test_kart_okutmama_ve_gece_vardiyasi(self):
        self.assertEqual((self.durum("Şule Yalçın"), self.k["Şule Yalçın"].giris), (motor.MEVCUT, 480))
        self.assertEqual(self.durum("Gülten Yavuz"), motor.MEVCUT)
        self.assertFalse(self.k["Gülten Yavuz"].iceride)

    def test_stajyerler(self):
        self.assertEqual(self.durum("Kaan Demirtaş"), motor.STAJYER)
        self.assertEqual((self.durum("Efe Oral"), self.k["Efe Oral"].departman), (motor.STAJYER, "Üretim"))

    def test_departman_gruplama(self):
        self.assertEqual(self.k["Selma Koç"].departman, "Satış (Yurt İçi/Yurt Dışı/Bayiler)")
        self.assertEqual(self.k["Tuncay Ekinci"].departman, "İnsan Kaynakları")
        self.assertEqual(self.k["Onur Kaya"].departman, "Ar-Ge / Ür-Ge")
        self.assertEqual(self.k["Batuhan Ersoy"].departman, "Bakım")
        self.assertEqual(self.k["Ramazan Cengiz"].departman, "Lojistik")

    def test_tablolar(self):
        s = self.sonuc
        self.assertEqual(s.vardiya_bazinda_devamsizlik(), [("08:00-16:00", 3), ("08:00-18:00", 1), ("Vardiya Bilgisi Yok/Eşleşmedi", 2)])
        self.assertEqual(s.departman_devamsizlik()[0], ("Sebze Kabul Operasyon", 5, 2, 40.0))  # en çok devamsız önce
        self.assertEqual(dict(s.izin_ozeti())["Raporlu (Sağlık Raporu)"], 2)  # plan notu RAPORLU artık sayılmaz
        self.assertEqual(list(s.hafta_sonu), [date(2026, 10, 24)])

    def test_notlar(self):
        metin = " ".join(self.sonuc.notlar)
        self.assertIn("Ramazan Cengiz", metin)
        self.assertIn("Leyla Doğan", metin)
        self.assertIn("lütfen teyit ediniz: Gülten Yavuz", metin)
        self.assertNotIn("Batuhan Ersoy", metin)  # sabit departman, not düşülmez

    def test_pano_onceki_gun_verisi(self):
        import json
        from puantaj import sunucu
        eski = sunucu.Durum.ayarlar_yolu
        sunucu.Durum.ayarlar_yolu = str(AYARLAR)
        try:
            v = sunucu.get_pano({"gun": T.isoformat(), "saat": "10:00"})
        finally:
            sunucu.Durum.ayarlar_yolu = eski
        json.dumps(v)  # arayüze gidebilmeli
        self.assertTrue(v["kesin_gunler"])
        g = v["kesin_gunler"][0]
        self.assertEqual(set(g), {"iso", "gun", "gun_adi", "devamsiz_izinli", "eksik_kart", "tatil"})
        self.assertLess(g["iso"], T.isoformat())
        self.assertIn("bugun_tatil", v)

    def test_isten_cikis(self):
        import copy
        from datetime import timedelta
        kisi = next(k for k in self.sonuc.kisiler if k.durum == motor.DEVAMSIZ)
        # çıkış dün: kişi hiç görünmez, personel sayısı bir azalır
        a = copy.deepcopy(self.ayarlar)
        a.cikislar = {kisi.anahtar: {"ad": kisi.ad, "departman": "", "tarih": T - timedelta(days=1), "neden": "İstifa", "aciklama": ""}}
        s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
        self.assertNotIn(kisi.anahtar, {k.anahtar for k in s.kisiler})
        self.assertEqual(s.toplam, self.sonuc.toplam - 1)
        # çıkış bugün (son gün) ve gelmedi: devamsız sayılmaz
        a.cikislar[kisi.anahtar]["tarih"] = T
        s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
        self.assertEqual(next(k for k in s.kisiler if k.anahtar == kisi.anahtar).durum, motor.CIKIS_GUNU)
        self.assertEqual(len(s.devamsizlar), len(self.sonuc.devamsizlar) - 1)

    def test_excel_cikti(self):
        with tempfile.TemporaryDirectory() as d:
            yol = rapor.yaz(self.sonuc, d)
            wb = openpyxl.load_workbook(yol)
            onceki = [f"{g['gun']:%d.%m} Önceki Gün" for g in self.sonuc.kesin_gunler]
            self.assertTrue(onceki)  # sentetik Narsoft önceki günleri de içerir
            self.assertEqual(wb.sheetnames, ["Yönetici Özeti", "Departman Çalışan Sayıları", "Günlük Giriş Puantajı",
                                             "Raporlu-İzinli Personel", *onceki, "Kadro Dağılımı",
                                             "Yıllık İzin Bakiyeleri", "24.10 Cumartesi Mesaisi"])
            self.assertTrue(str(wb[onceki[0]]["A3"].value).startswith("Devamsız / İzinli"))
            self.assertEqual(len(wb["Kadro Dağılımı"]._charts), 2)  # çubuk + halka
            self.assertIn("bulunamadı", wb["Yıllık İzin Bakiyeleri"]["A4"].value)  # sentetik veride izin raporu yok
            ws = wb["Yönetici Özeti"]
            self.assertEqual([ws[c].value for c in ("A6", "D6", "H6", "K6")], [35, 17, 16, 6])
            self.assertEqual(ws["D6"].fill.fgColor.rgb[-6:], "4A8222")  # kurumsal zeytin yeşili
            self.assertEqual(len(ws._images), 1)  # logo
            self.assertEqual(wb["Günlük Giriş Puantajı"]["A3"].value, "Ad Soyad")
            self.assertTrue(all(not w.sheet_view.showGridLines for w in wb.worksheets))
            self.assertEqual(len(wb["Departman Çalışan Sayıları"]._charts), 1)
            with self.assertRaises(FileExistsError):
                rapor.yaz(self.sonuc, d)
            # üzerine yazınca eski rapor silinmez, 'eski' klasörüne taşınır; geçmiş hesabı onu okumaz
            yol.write_bytes(yol.read_bytes() + b"")
            ilk_boyut = yol.stat().st_size
            rapor.yaz(self.sonuc, d, uzerine_yaz=True)
            yedekler = list((Path(d) / "eski" / "yedek").glob(f"* {yol.name}"))
            self.assertEqual(len(yedekler), 1)
            self.assertEqual(yedekler[0].stat().st_size, ilk_boyut)
            self.assertTrue(yol.exists())
            self.assertEqual([p.name for p in Path(d).iterdir() if p.is_file()], [yol.name])  # geçici dosya kalmaz


    def test_kadro_ozeti(self):
        s = self.sonuc
        self.assertEqual(sum(k for _, k, _ in s.kadro_ozeti), s.kadrolu)
        self.assertEqual(sum(m for _, _, m in s.kadro_ozeti), s.mevsimlik)
        # Power BI ekranıyla aynı sıra: kadrolu sayısı çoktan aza
        self.assertEqual(s.kadro_ozeti, sorted(s.kadro_ozeti, key=lambda x: (-x[1], -x[2])))


class IzinBakiyesiTestleri(unittest.TestCase):
    """İK'nın 05.11.2026 isteği: mavi yaka yıllık izin bakiyeleri ve Power BI departman grubu ekranı."""

    def test_ozet_grubu(self):
        a = ay.Ayarlar()
        self.assertEqual(a.ozet_grubu("Etiket"), "Etiket")      # Üretim ve Etiket ayrı (10.12.2026)
        self.assertEqual(a.ozet_grubu("Üretim"), "Üretim")
        self.assertEqual(a.ozet_grubu("Üretim Mekanik"), "Bakım & Teknik")
        self.assertEqual(a.ozet_grubu("ÜR-GE"), "Ar-Ge & Ür-Ge")
        self.assertEqual(a.ozet_grubu("Muhasebe"), "Genel Yönetim")
        self.assertEqual(a.ozet_grubu(None), "Genel Yönetim")
        a.ozet_gruplama[norm("Muhasebe")] = "Finans"
        self.assertEqual(a.ozet_grubu("Muhasebe"), "Finans")

    def test_ozet_grubu_ayarlardan(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol, {"Departman Gruplama": [("Kazan", "Bakım", "Enerji"), ("Depo", "Lojistik", None)]})
            a = ay.yukle(yol)
            self.assertEqual(a.gruplama[norm("Kazan")], "Bakım")
            self.assertEqual(a.ozet_grubu("Kazan"), "Enerji")
            self.assertEqual(a.ozet_grubu("Depo"), "Depo & Sevkiyat")  # boş özet grubu -> varsayılan

    def test_izin_raporu_okunur(self):
        import pandas as pd
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(okuyucular.izin_bakiyesi_oku(Path(d)), (None, None))
            pd.DataFrame([
                [3, "HASENA GÜR", "Üretim", "Ekip Lideri", 36708, 30, 0, 30, 0, 30],
                [25, "METİN KOLOMOÇ", "Sevkiyat", "Forklift Operatörü", 41549, 36.5, 0, 36.5, 21, 15.5],
                [57, "MUSTAFA CAN", "Üretim", "Ekip Lideri", 45002, -2, 0, -2, 0, -2],
                [1006, "EGE EFE KARAKAŞ", "Bakım", "Stajyer", 46246, 0, 0, 0, 0, 0],
            ], columns=["Sicil No", "Adı Soyadı", "Departman", "Görev", "İzin Kıdem Tarihi", "Devreden Gün",
                        "Hakedilen Gün", "Toplam Hakedilen Gün", "Top. İzin Günü", "Kalan Gün"]
                         ).to_excel(Path(d) / "5.11 tarihle yıllık izin raporu.xlsx", index=False)
            yol, kayitlar = okuyucular.izin_bakiyesi_oku(Path(d))
        self.assertEqual(yol.name, "5.11 tarihle yıllık izin raporu.xlsx")
        self.assertEqual([k["ad"] for k in kayitlar], ["Hasena Gür", "Metin Kolomoç", "Mustafa Can"])  # stajyer yok
        self.assertEqual(kayitlar[1]["kullanilan"], 21)
        self.assertEqual(kayitlar[0]["kidem"], date(2000, 7, 1))
        s = motor.Sonuc(gun=T, rapor_ani=datetime(2026, 11, 5, 10), kisiler=[], kadrolu=0, mevsimlik=0, gec_esik=15,
                        izin_bakiyeleri=kayitlar)
        self.assertEqual(s.izin_departman_ozeti(), [("Üretim", 2, 28.0, 0.0, 28.0, 1), ("Sevkiyat", 1, 36.5, 21.0, 15.5, 0)])
        with tempfile.TemporaryDirectory() as d:
            wb = openpyxl.load_workbook(rapor.yaz(s, d))
            ws = wb["Yıllık İzin Bakiyeleri"]
            self.assertEqual([ws.cell(5, c).value for c in (1, 2, 5, 6)], ["Üretim", 2, 28, 1])
            gizli = [r for r in range(1, ws.max_row + 1) if ws.row_dimensions[r].hidden]
            self.assertEqual(len(gizli), 3)  # kişi satırları kapalı gelir, departman satırından açılır


    def test_ik_personel_okunur(self):
        import pandas as pd
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            pd.DataFrame([["HESENA GÜR", "Üretim", "Kadrolu", 36708, None],
                          ["ADEM SARICA", "Üretim", "Sezonluk", 45411, 45411]],
                         columns=["Adı Soyadı", "Departman", "Kadro Durumu", "Giriş Tarihi", "Çıkış Tarihi"]
                         ).to_excel(Path(d) / "IK Personel Bilgileri.xlsx", index=False)
            _, kisiler = okuyucular.ik_personel_oku(Path(d))
        self.assertEqual(list(kisiler), [norm("Hesena Gür")])  # çıkış tarihi olan alınmaz
        self.assertEqual(kisiler[norm("Hesena Gür")]["departman"], "Üretim")

    def test_dosya_yukleme(self):
        import io
        import pandas as pd
        from puantaj import dosyalar

        def excel(df):
            tampon = io.BytesIO()
            df.to_excel(tampon, index=False)
            return tampon.getvalue()
        izin = excel(pd.DataFrame([["HASENA GÜR", "Üretim", "Ekip Lideri", 30]],
                                  columns=["Adı Soyadı", "Departman", "Görev", "Kalan Gün"]))
        narsoft = excel(pd.DataFrame([["1", "Üretim", "HASENA", "Mavi Yaka", "05.11.2026", "GÜR", "07:50", "", "", "18"]],
                                     columns=["Sicil No", "Departman Adı", "Adı", "Kadro Adı", "Tarih", "Soyadı",
                                              "Giriş Saat1", "Çıkış Saat1", "Durum", "Kart No"]))
        with tempfile.TemporaryDirectory() as d:
            a = ay.Ayarlar(genel={"Ana Klasör": d})
            self.assertEqual(dosyalar.yukle(a, "izin", "rapor.xlsx", izin)["ad"], "Yıllık İzin Raporu - rapor.xlsx")
            self.assertEqual(dosyalar.yukle(a, "izin", "yeni.xlsx", izin)["tasinan"], ["Yıllık İzin Raporu - rapor.xlsx"])
            klasor = Path(d) / "İK PANO DOSYALARI"
            self.assertEqual([p.name for p in klasor.glob("*.xlsx")], ["Yıllık İzin Raporu - yeni.xlsx"])
            self.assertEqual(len(list((klasor / "eski").glob("*.xlsx"))), 1)
            # Narsoft dosyası içindeki tarihe göre ay klasörüne gider (klasör yoksa oluşturulur)
            y = dosyalar.yukle(a, "narsoft", "05.11.2026 Puantaj Raporu.xlsx", narsoft)
            self.assertEqual(y["klasor"], "KASIM PUANTAJ")
            self.assertTrue((Path(d) / "KASIM PUANTAJ" / "05.11.2026 Puantaj Raporu.xlsx").exists())
            with self.assertRaises(dosyalar.DosyaHatasi):
                dosyalar.yukle(a, "ik", "x.xlsx", izin)  # yanlış türde dosya reddedilir
            with self.assertRaises(dosyalar.DosyaHatasi):
                dosyalar.yukle(a, "izin", "virus.exe", izin)
            durum = {x["tur"]: x for x in dosyalar.durum(a, date(2026, 11, 5))}
            self.assertEqual(durum["narsoft"]["ad"], "05.11.2026 Puantaj Raporu.xlsx")
            self.assertIsNone(durum["perlist"]["ad"])


class GecmisTestleri(unittest.TestCase):
    """Üretilmiş raporlardan aylık görünüm ve İK takip listesi."""

    @staticmethod
    def kisi(ad, durum, dep="Üretim"):
        return {norm(ad): {"ad": ad, "departman": dep, "durum": durum}}

    def gecmis(self):
        g = {}
        for gun, durumlar in ((3, ("DEVAMSIZ", "MEVCUT", "Raporlu (Sağlık Raporu)")),
                              (4, ("MEVCUT", "DEVAMSIZ", "Raporlu (Sağlık Raporu)")),
                              (5, ("DEVAMSIZ", "DEVAMSIZ", "Raporlu (Sağlık Raporu)")),
                              (6, ("DEVAMSIZ", "DEVAMSIZ", "Raporlu (Sağlık Raporu)")),
                              (9, ("Vardiyası Henüz Başlamadı", "DEVAMSIZ", "Raporlu (Sağlık Raporu)"))):
            g[date(2026, 11, gun)] = {**self.kisi("Ali Kaya", durumlar[0]), **self.kisi("Ayşe Can", durumlar[1]),
                                      **self.kisi("Veli Er", durumlar[2], "Depo")}
        return g

    def test_dosya_tarihi(self):
        from puantaj import gecmis
        self.assertEqual(gecmis._dosya_tarihi("2026-11-05-gunluk-puantaj-raporu.xlsx"), date(2026, 11, 5))
        self.assertEqual(gecmis._dosya_tarihi("04.11.2026 Puantaj_Raporu.xlsx"), date(2026, 11, 4))

    def test_takip_listesi(self):
        from puantaj import gecmis
        takip = {(x["ad"], x["tur"]): x for x in gecmis.takip_listesi(self.gecmis(), date(2026, 11, 9))}
        self.assertEqual(takip[("Ayşe Can", "ardisik")]["baslik"], "Üst üste 4 iş günü devamsız")  # 04, 05, 06, 09.11 (arada hafta sonu)
        self.assertEqual(takip[("Ali Kaya", "aylik")]["baslik"], "Bu ay 3 gün devamsız")  # 09.11 henüz başlamadı: seri bozulur
        self.assertIn(("Veli Er", "rapor"), takip)
        self.assertEqual(gecmis.takip_listesi({}, date(2026, 11, 9)), [])
        # Aralarında raporu olmayan iş günleri olan iki rapor günü (05.11 ve 18.11) "üst üste" sayılmaz
        kisi = {"ad": "Aralikli Kisi", "departman": "Bakım", "durum": "DEVAMSIZ"}
        aralikli = {date(2026, 11, 5): {"X": kisi}, date(2026, 11, 18): {"X": kisi}}
        self.assertNotIn("ardisik", {x["tur"] for x in gecmis.takip_listesi(aralikli, date(2026, 11, 18))})

    def test_aylik_ozet(self):
        from puantaj import gecmis
        a = gecmis.aylik_ozet(self.gecmis(), date(2026, 11, 9))
        self.assertEqual(a["rapor_gunu"], 5)
        self.assertEqual(a["gunluk"][0]["devamsiz"], 1)
        self.assertEqual(a["en_cok_devamsiz"][0]["ad"], "Ayşe Can")
        self.assertEqual(a["departmanlar"][0]["departman"], "Üretim")

    def test_rapordan_gecmis_okunur(self):
        from puantaj import gecmis
        with tempfile.TemporaryDirectory() as d:
            sentetik_veri_uret.main()
            rapor.yaz(motor.hesapla(ay.yukle(AYARLAR), T, datetime(2026, 10, 26, 10, 0)), d)
            g = gecmis.rapor_gecmisi(d)
        self.assertEqual(list(g), [T])
        self.assertEqual(sum(gecmis.tur(k["durum"]) == "devamsiz" for k in g[T].values()), 6)


class GercekVeriKurallari(unittest.TestCase):
    """04.11.2026 gerçek verisiyle karşılaştırmada ortaya çıkan kurallar."""

    def test_vardiya_tahmini_onceki_gunden(self):
        import pandas as pd
        df = pd.DataFrame([
            {"Adı": "HASENA", "Soyadı": "GÜR", "_tarih": date(2026, 11, 3), "Giriş Saat1": "07:46", "Çıkış Saat1": "18:03"},
            {"Adı": "BARIŞ", "Soyadı": "PİYADE", "_tarih": date(2026, 11, 3), "Giriş Saat1": "07:54", "Çıkış Saat1": "16:06"},
            {"Adı": "AHMET", "Soyadı": "ŞENTÜRK", "_tarih": date(2026, 11, 3), "Giriş Saat1": "08:00", "Çıkış Saat1": "09:04"},
        ])
        gun = date(2026, 11, 4)
        self.assertEqual(motor._vardiya_tahmin(df, gun, norm("Hasena Gür"), "Mavi Yaka"), (480, 1080))
        self.assertEqual(motor._vardiya_tahmin(df, gun, norm("Barış Piyade"), "Mavi Yaka"), (480, 960))
        self.assertEqual(motor._vardiya_tahmin(df, gun, norm("Ahmet Şentürk"), "Beyaz Yaka"), (480, 1080))
        self.assertIsNone(motor._vardiya_tahmin(df, gun, norm("Ahmet Şentürk"), "Mavi Yaka"))

    def test_dunku_fiili_vardiya(self):
        import pandas as pd
        df = pd.DataFrame([
            {"Adı": "EMİNE", "Soyadı": "YILMAZ", "_tarih": date(2026, 11, 4), "Giriş Saat1": "15:38", "Çıkış Saat1": "00:01"},
            {"Adı": "EMİNE", "Soyadı": "YILMAZ", "_tarih": date(2026, 11, 8), "Giriş Saat1": "15:38", "Çıkış Saat1": "00:01"},
        ])
        self.assertEqual(motor._dunku_vardiya(df, date(2026, 11, 5), norm("Emine Yılmaz")), (960, 0))
        self.assertIsNone(motor._dunku_vardiya(df, date(2026, 11, 6), norm("Emine Yılmaz")))  # dün kaydı yok
        self.assertIsNone(motor._dunku_vardiya(df, date(2026, 11, 9), norm("Emine Yılmaz")))  # pazartesi: yeni hafta

    def test_haric_kadrolar_ayardan(self):
        self.assertEqual(ay.Ayarlar().haric_kadrolar(), {"STAJYER"})  # ayar yoksa varsayılan
        self.assertEqual(ay.Ayarlar(genel={"Devamsızlığa Dahil Olmayan Kadrolar": "Stajyer, Çırak"}).haric_kadrolar(),
                         {"STAJYER", "CIRAK"})
        self.assertEqual(ay.Ayarlar(genel={"Devamsızlığa Dahil Olmayan Kadrolar": "Yok"}).haric_kadrolar(), set())

    def test_narsoft_stajyeri_devamsiz_sayilmaz(self):
        from puantaj import gecmis
        self.assertEqual(motor.NARSOFT_STAJYER, "Stajyer (Devamsızlığa Dahil Değil)")
        self.assertIsNone(gecmis.tur(motor.NARSOFT_STAJYER))  # aylık görünüm ve takip listesinde de sayılmaz

    def test_saatlik_izin(self):
        self.assertEqual(motor.saatlik_izin("SAATLİK İZİN (UCRTLI - 08:00:00 - 09:05:00) (UCRTLI - 16:59:00 - 18:00:00)"),
                         ((480, 545), (1019, 1080)))
        self.assertEqual(motor.saatlik_izin("UCRTLI"), ())
        # Vardiya başını kapsayan saatlik izin geç giriş sayılmaz; kapsamayan sayılır
        k = motor.Kisi(ad="A", anahtar="A", departman="D", vardiya=(480, 1080), giris=550, cikis=None,
                       durum=motor.MEVCUT, saatlik_izin=((480, 545),))
        self.assertIsNone(k.gecikme)
        k.saatlik_izin = ((780, 840),)
        self.assertEqual(k.gecikme, 70)

    def test_kesin_gunler(self):
        import pandas as pd
        dun, bugun = date(2026, 1, 6), date(2026, 1, 7)
        satir = lambda ad, t, g=None, c=None, d=None, dep="Üretim": {
            "Adı": ad, "Soyadı": "Deneme", "_tarih": t, "Giriş Saat1": g, "Çıkış Saat1": c, "Durum": d,
            "Kadro Adı": "Mavi Yaka", "Departman Adı": dep}
        df = pd.DataFrame([
            satir("Gelen", dun, "07:30", "16:00"),
            satir("Devamsiz", dun, d="DEVAMSIZ"),
            satir("Yillik", dun, d="YILLIK"),
            satir("Saatlik", dun, "07:30", "16:00", "SAATLİK İZİN (UCRTLI - 12:00:00 - 16:00:00)"),
            satir("Cikissiz", dun, "07:31"),
            satir("Gececi", dun, "23:35"),
            satir("Tatilci", dun, d="HAFTA TATILI", dep="Lojistik"),
            satir("Tatilci2", dun, d="CUMARTESI", dep="Lojistik"),
            satir("Duzeltilen", dun, d="DEVAMSIZ"),
            satir("Gelen", bugun, "07:30"),  # rapor günü kesin günlere girmez
        ])
        ayar = ay.Ayarlar(genel={})
        ayar.duzeltmeler = [{"tarih": dun, "ad": "Duzeltilen Deneme", "islem": "MEVCUT", "deger": "", "aciklama": ""}]
        gunler = motor._kesin_gunler(df, bugun, {}, ayar, set())
        self.assertEqual([g["gun"] for g in gunler], [dun])
        g = gunler[0]
        durumlar = {k.anahtar: k.durum for k in g["devamsiz_izinli"]}
        self.assertEqual(durumlar, {norm("Devamsiz Deneme"): motor.DEVAMSIZ, norm("Yillik Deneme"): "Yıllık İzin",
                                    norm("Saatlik Deneme"): "Saatlik İzin"})
        eksik = {k.anahtar: k.aciklama for k in g["eksik_kart"]}
        self.assertEqual(set(eksik), {norm("Cikissiz Deneme"), norm("Gececi Deneme")})
        self.assertIn("Gece", eksik[norm("Gececi Deneme")])
        self.assertEqual(sum(g["tatil"].values()), 2)

    def test_bakim_alt_birimleri(self):
        a = ay.Ayarlar()
        for ham, grup, ozet in ay.VARSAYILAN_GRUPLAMA:
            a.gruplama[norm(ham)] = grup
        for d in ("Kazan", "ELEKTRİK", "Teknik", "Mekanik", "Üretim Mekanik"):
            self.assertEqual(motor._grupla(a, d), "Bakım")

    def test_ayarlardaki_gruplama_varsayilani_ezer(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol, {"Departman Gruplama": [("Kalite", "Kalite", "Ar-Ge & Kalite"),
                                                          ("Kazan", "Kazan Dairesi", "Bakım & Teknik")]})
            a = ay.yukle(yol)
            self.assertEqual(a.gruplama[norm("Kazan")], "Kazan Dairesi")   # dosyadaki satır kazanır
            self.assertEqual(a.gruplama[norm("Mekanik")], "Bakım")          # dosyada yok: varsayılan

    def test_izin_gunu_calisma_duzenine_gore(self):
        from puantaj import izin
        pzt, pzr = date(2026, 11, 23), date(2026, 11, 29)          # 1 hafta (pazartesi-pazar)
        self.assertEqual(izin.izin_gunu(pzt, pzr, 5), 5)            # beyaz yaka / 08-18 mavi yaka
        self.assertEqual(izin.izin_gunu(pzt, pzr, 6), 6)            # diğer mavi yaka
        tatil = ay.Ayarlar()
        for t, ad, g in ay.VARSAYILAN_TATILLER:
            tatil.tatiller[ay.tarih_oku(t)] = {"ad": ad, "gun": float(g)}
        # 26.10-01.11.2026: 28 Ekim arife (0,5) ve 29 Ekim tatil düşülmez
        self.assertEqual(izin.izin_gunu(date(2026, 10, 26), date(2026, 11, 1), 6, tatil.tatiller), 4.5)
        self.assertEqual(izin.izin_gunu(date(2026, 11, 25), date(2026, 11, 24), 6), 0)

    def test_calisma_duzeni_dosyasi(self):
        import pandas as pd
        from puantaj import dosyalar, okuyucular
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "Yıllık izin istisna.xlsx"
            with pd.ExcelWriter(yol) as w:
                pd.DataFrame([["ALİ VELİ", "08.00-18.00"]], columns=["AD SOYAD", "VARDİYA DÜZENİ"]).to_excel(w, "Beyaz Yaka", index=False)
                pd.DataFrame([["AYŞE KARA", "08.00-18.00"]], columns=["AD SOYAD", "VARDİYA DÜZENİ"]).to_excel(w, "Mavi Yaka 08.00-18.00", index=False)
            (Path(d) / "19.11.2026 Mavi Yaka Yıllık İzin.xlsx").touch()
            self.assertEqual(dosyalar.tur_tani(yol), "duzen")
            self.assertEqual(set(okuyucular.calisma_duzeni_oku(Path(d))[1]), {norm("ALİ VELİ"), norm("AYŞE KARA")})
            # 'Yıllık izin istisna' adı yıllık izin bakiyesi dosyası sanılmaz
            self.assertFalse(okuyucular.ad_uyar(yol.name, okuyucular.PANO_DOSYALARI["izin"][2]))
            self.assertTrue(okuyucular.ad_uyar("19.11.2026 Mavi Yaka Yıllık İzin.xlsx", okuyucular.PANO_DOSYALARI["izin"][2]))

    def test_resmi_tatiller_varsayilan(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol)
            a = ay.yukle(yol)
            self.assertEqual(a.tatiller[date(2026, 10, 28)]["gun"], 0.5)
            self.assertIn(date(2026, 5, 27), a.tatiller)
            self.assertTrue(ay.dogrula("Resmi Tatiller", [["01.01.2027", "Yılbaşı", "2"]]))

    def test_izin_hakedis_gunu(self):
        from puantaj import izin
        self.assertEqual([izin.hakedis_gunu(y) for y in (1, 5, 6, 14, 15, 30)], [14, 14, 20, 20, 26, 26])

    def test_izin_bakiye_tarihi(self):
        from puantaj import izin
        with tempfile.TemporaryDirectory() as d:
            for ad, beklenen in (("19.11.2026 Mavi Yaka Yıllık İzin.xlsx", date(2026, 11, 19)),
                                 ("11-05-2026-yillik-izin-raporu.xlsx", date(2026, 11, 5))):
                (Path(d) / ad).touch()
                self.assertEqual(izin.bakiye_tarihi(Path(d) / ad), beklenen)

    def test_izin_hareketleri(self):
        from puantaj import izin
        bt, gun = date(2026, 11, 19), date(2027, 1, 10)
        kayit = lambda ad, kalan, kidem: {"ad": ad, "anahtar": norm(ad), "departman": "Üretim", "gorev": "",
                                          "kidem": kidem, "devreden": 0.0, "hakedilen": 0.0, "toplam": 0.0,
                                          "kullanilan": 0.0, "kalan": kalan}
        h = lambda t, ad, islem, g=None, **ek: {"tarih": t, "ad": ad, "islem": islem, "gun": g, **ek}
        sonuc = izin.uygula(
            [kayit("Bir Kisi", 10, date(2020, 12, 1)), kayit("Iki Kisi", 5, date(2010, 3, 1)),
             kayit("Cikan Kisi", 3, None)],
            [h(date(2026, 11, 20), "Bir Kisi", "KULLANIM", 2),
             h(date(2026, 11, 1), "Bir Kisi", "KULLANIM", 4),        # Excel tarihinden önce: Excel'e yansımış
             h(date(2027, 2, 1), "Bir Kisi", "KULLANIM", 1),         # ileri tarih: henüz işlemez
             h(date(2026, 12, 1), "Iki Kisi", "DUZELTME", -0.5),
             h(date(2026, 11, 25), "Yeni Kisi", "EKLE", 3, departman="Etiket", kidem=date(2025, 12, 20)),
             h(date(2026, 11, 25), "Cikan Kisi", "CIKAR")], bt, gun)
        k = {x["anahtar"]: x for x in sonuc}
        self.assertNotIn(norm("Cikan Kisi"), k)
        # 10 - 2 + 6. yıl hakedişi (01.12.2026) 20 gün
        self.assertEqual(k[norm("Bir Kisi")]["kalan"], 28)
        self.assertEqual(k[norm("Bir Kisi")]["excel_kalan"], 10)
        self.assertEqual(k[norm("Iki Kisi")]["kalan"], 4.5)   # yıl dönümü 01.03: henüz gelmedi
        yeni = k[norm("Yeni Kisi")]
        self.assertTrue(yeni["eklenen"])
        self.assertEqual((yeni["departman"], yeni["kalan"]), ("Etiket", 3 + 14))  # 20.12.2026: 1. yıl, 14 gün
        self.assertEqual([x["islem"] for x in k[norm("Bir Kisi")]["hareketler"]], ["KULLANIM", "HAKEDİŞ"])

    def test_izin_listesi_personel_listesinden_guncellenir(self):
        from puantaj import izin
        kayit = lambda ad, kidem: {"ad": ad, "anahtar": norm(ad), "departman": "Üretim", "gorev": "", "kidem": kidem,
                                   "devreden": 0.0, "hakedilen": 0.0, "toplam": 0.0, "kullanilan": 0.0, "kalan": 5.0}
        p = lambda ad, giris, dep="Üretim": (norm(ad), {"ad": ad, "departman": dep, "gorev": "Eleman", "giris": giris})
        perlist = dict([p("Kalan Kisi", date(2020, 1, 1)), p("Mehmet Yilmaz", date(2015, 3, 3)),
                        p("Yeni Mavi", date(2026, 11, 2), "Etiket"), p("Yeni Beyaz", date(2026, 11, 2)),
                        p("Haric Kisi", date(2026, 11, 2))])
        mevsim = {norm("Pasif Kisi"): {"ad": "Pasif Kisi", "departman": "Üretim", "giris": date(2026, 4, 1),
                                       "cikis": date(2026, 10, 30), "aktif": False}}
        kayitlar = [kayit("Kalan Kisi", date(2020, 1, 1)), kayit("Mehmed Yilmaz", date(2015, 3, 3)),  # farklı yazım
                    kayit("Ayrilan Kisi", date(2019, 1, 1)), kayit("Pasif Kisi", date(2026, 4, 1)),
                    kayit("Listeden Sonra Gelen", date(2026, 11, 15)), kayit("Tutulan Kisi", date(2018, 1, 1))]
        hareket = [{"tarih": date(2026, 11, 19), "ad": "Tutulan Kisi", "islem": "TUT", "gun": None},
                   {"tarih": date(2026, 11, 19), "ad": "Haric Kisi", "islem": "HARIC", "gun": None}]
        mavi = lambda a: a != norm("Yeni Beyaz")
        sonuc, eklenen, cikan = izin.senkronize(kayitlar, perlist, date(2026, 11, 5), mevsim, mavi, hareket)
        adlar = {k["anahtar"] for k in sonuc}
        self.assertEqual({k["anahtar"] for k in cikan}, {norm("Ayrilan Kisi"), norm("Pasif Kisi")})
        self.assertIn("pasif", next(k for k in cikan if k["ad"] == "Pasif Kisi")["sebep"])
        self.assertEqual([k["anahtar"] for k in eklenen], [norm("Yeni Mavi")])  # beyaz yaka ve HARİÇ eklenmez
        self.assertEqual((eklenen[0]["kalan"], eklenen[0]["kidem"], eklenen[0]["departman"]), (0.0, date(2026, 11, 2), "Etiket"))
        for a in ("Kalan Kisi", "Mehmed Yilmaz", "Listeden Sonra Gelen", "Tutulan Kisi"):
            self.assertIn(norm(a), adlar)
        self.assertNotIn(norm("Mehmet Yilmaz"), adlar)  # farklı yazımı izin listesinde var, tekrar eklenmez
        # Otomatik eklenene elle bakiye girilince o geçerli olur
        son = izin.uygula(sonuc, [{"tarih": date(2026, 11, 20), "ad": "Yeni Mavi", "islem": "EKLE", "gun": 3.0,
                                   "departman": "Etiket", "kidem": None, "aciklama": ""}],
                          date(2026, 11, 19), date(2026, 11, 25))
        yeni = next(k for k in son if k["anahtar"] == norm("Yeni Mavi"))
        self.assertEqual((yeni["kalan"], yeni["kidem"], yeni["excel_kalan"]), (3.0, date(2026, 11, 2), None))

    # --- Bağımsız denetimin bulduğu hatalar (her biri önce hatayı gösterecek şekilde yazıldı) ---------------------
    def _izin_kaydi(self, ad, kalan=5.0, kidem=None):
        return {"ad": ad, "anahtar": norm(ad), "departman": "Üretim", "gorev": "", "kidem": kidem, "devreden": 0.0,
                "hakedilen": 0.0, "toplam": 0.0, "kullanilan": 0.0, "kalan": kalan}

    def test_benzer_ama_farkli_kisiler_birlesmez(self):
        from puantaj import izin
        p = lambda ad, giris: (norm(ad), {"ad": ad, "departman": "Üretim", "gorev": "", "giris": giris})
        # farklı soyad (Arslan / Aslan): ayrılan kalmaz, yeni gelen eklenir
        perlist = dict([p("Mustafa Aslan", date(2026, 3, 1))])
        sonuc, eklenen, cikan = izin.senkronize([self._izin_kaydi("Mustafa Arslan", kidem=date(2020, 1, 1))], perlist,
                                                date(2026, 11, 5), {}, lambda a: True, [])
        self.assertEqual(([k["anahtar"] for k in eklenen], [k["anahtar"] for k in cikan]),
                         ([norm("Mustafa Aslan")], [norm("Mustafa Arslan")]))
        # aynı işe giriş tarihi ama farklı soyad (Yılmaz / Yıldız)
        mevsim = {norm("Mehmet Yıldız"): {"ad": "Mehmet Yıldız", "departman": "Üretim", "giris": date(2026, 6, 1),
                                          "cikis": None, "aktif": True}}
        sonuc, eklenen, cikan = izin.senkronize([self._izin_kaydi("Mehmet Yılmaz", kidem=date(2026, 6, 1))], {},
                                                date(2026, 11, 5), mevsim, lambda a: True, [])
        self.assertEqual([k["anahtar"] for k in eklenen], [norm("Mehmet Yıldız")])
        self.assertTrue(izin.ayni_kisi_olabilir("Mehmed Yılmaz", "Mehmet Yılmaz"))
        self.assertFalse(izin.ayni_kisi_olabilir("Mustafa Arslan", "Mustafa Aslan"))

    def test_elle_eklenen_pasife_cekilince_duser(self):
        from puantaj import izin
        h = [{"tarih": date(2026, 11, 20), "ad": "Elle Eklenen", "islem": "EKLE", "gun": 8.0, "departman": "Etiket",
              "kidem": None, "aciklama": ""}]
        liste = izin.uygula([], h, date(2026, 11, 19), date(2026, 11, 25))
        mevsim = {norm("Elle Eklenen"): {"ad": "Elle Eklenen", "departman": "Etiket", "giris": date(2026, 6, 1),
                                         "cikis": date(2026, 11, 22), "aktif": False}}
        kalan, dusen = izin.elle_eklenenleri_denetle(liste, {}, date(2026, 11, 24), mevsim, h)
        self.assertEqual((kalan, [k["anahtar"] for k in dusen]), ([], [norm("Elle Eklenen")]))
        kalan, dusen = izin.elle_eklenenleri_denetle(liste, {}, date(2026, 11, 24), mevsim,
                                                     h + [{"tarih": date(2026, 11, 25), "ad": "Elle Eklenen", "islem": "TUT"}])
        self.assertEqual((len(kalan), dusen), (1, []))  # "Listede tut" bunu ezer

    def test_cikar_tarihine_bakar_ve_yeniden_eklenebilir(self):
        from puantaj import izin
        bt = date(2026, 11, 19)
        cikar = {"tarih": date(2026, 11, 25), "ad": "A B", "islem": "CIKAR", "gun": None}
        self.assertEqual(len(izin.uygula([self._izin_kaydi("A B")], [cikar], bt, date(2026, 11, 20))), 1)  # henüz değil
        self.assertEqual(izin.uygula([self._izin_kaydi("A B")], [cikar], bt, date(2026, 11, 26)), [])
        ekle = {"tarih": date(2026, 12, 1), "ad": "A B", "islem": "EKLE", "gun": 0.0, "departman": "Üretim", "kidem": None}
        self.assertEqual(len(izin.uygula([self._izin_kaydi("A B")], [cikar, ekle], bt, date(2026, 12, 2))), 1)  # geri döndü

    def test_cikis_gecmis_gunleri_degistirmez(self):
        import pandas as pd
        dun, bugun = date(2026, 11, 17), date(2026, 11, 19)
        df = pd.DataFrame([{"Adı": "Cikan", "Soyadı": "Kisi", "_tarih": dun, "Giriş Saat1": None, "Çıkış Saat1": None,
                            "Durum": "DEVAMSIZ", "Kadro Adı": "Mavi Yaka", "Departman Adı": "Üretim"}])
        gun_disi = lambda a, t: a == norm("Cikan Kisi") and t > date(2026, 11, 18)  # çıkış 18.11
        g = motor._kesin_gunler(df, bugun, {}, ay.Ayarlar(), set(), frozenset(), gun_disi)
        self.assertEqual([k.anahtar for k in g[0]["devamsiz_izinli"]], [norm("Cikan Kisi")])  # 17.11 kaydı kalır
        self.assertEqual(motor._gunluk_trend(df, bugun, set(), frozenset(), gun_disi)[0]["devamsiz"], 1)

    def test_gecen_yilin_ayni_numarali_plani_secilmez(self):
        import os
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            eski, yeni = Path(d) / "47. hafta vardiya planı.xlsx", Path(d) / "46. hafta vardiya planı.xlsx"
            for yol, t in ((eski, datetime(2026, 11, 17)), (yeni, datetime(2027, 11, 15))):
                yol.touch()
                os.utime(yol, (t.timestamp(), t.timestamp()))
            self.assertEqual(okuyucular.gunun_plani(Path(d), Path(d), date(2027, 11, 22)).name, yeni.name)
            self.assertIsNone(okuyucular.haftanin_plani(Path(d), Path(d), date(2027, 11, 27)))  # 47 geçen yılın

    def test_olmayan_tarih_hata_vermez(self):
        self.assertIsNone(ay.tarih_oku("31.11.2026"))
        self.assertTrue(ay.dogrula("İşten Çıkışlar", [["A B", "", "31.11.2026", "", ""]]))  # 500 değil, anlaşılır hata

    def test_baska_sekmedeki_bozuk_satir_kaydi_engellemez(self):
        from puantaj import sunucu
        eski = sunucu.Durum.ayarlar_yolu
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol, {"Vardiya İstisnaları": [("Bozuk Satir", "yanlis-vardiya", None, None, None)]})
            sunucu.Durum.ayarlar_yolu = str(yol)
            try:
                sunucu.post_cikis({"ad": "A B", "tarih": "2026-11-20", "neden": "İstifa"})
                self.assertIn(norm("A B"), ay.yukle(yol).cikislar)
            finally:
                sunucu.Durum.ayarlar_yolu = eski

    def test_sgk_sicil_bastaki_sifir_korunur(self):
        import pandas as pd
        from puantaj import sgk
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "SGK Rapor.xlsx"
            pd.DataFrame(columns=["Tc Kimlik No", "Canias Sicil", "Ad Soyad", "Vaka", "Poliklinik Tarihi",
                                  "Isbasi/Kontrol Tarihi", "Aktif/Pasif", "Bölüm", "Kadro"]).to_excel(yol, index=False)
            sgk.toplu_ekle(yol, [{"ad": "A B", "sicil": "00890", "vaka": "HASTALIK", "bas": "2026-01-01"}])
            self.assertEqual(sgk.oku(yol)[0]["sicil"], "00890")

    def test_izin_hareketi_dogrulama(self):
        s = ay.SEKMELER["İzin Hareketleri"]
        satir = lambda **d: [d.get(c, "") for c in s]
        self.assertEqual(ay.dogrula("İzin Hareketleri", [satir(**{"Tarih": "19.11.2026", "Ad Soyad": "A B",
                                                                  "İşlem": "KULLANIM", "Gün": "1,5"})]), [])
        self.assertTrue(ay.dogrula("İzin Hareketleri", [satir(**{"Tarih": "19.11.2026", "Ad Soyad": "A B",
                                                                 "İşlem": "KULLANIM"})]))
        self.assertTrue(ay.dogrula("İzin Hareketleri", [satir(**{"Tarih": "19.11.2026", "Ad Soyad": "A B",
                                                                 "İşlem": "EKLE", "Gün": "3"})]))  # departman yok

    def test_izin_hareketi_kaydet_geri_al(self):
        from puantaj import sunucu
        eski = sunucu.Durum.ayarlar_yolu
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol)
            sunucu.Durum.ayarlar_yolu = str(yol)
            try:
                r = sunucu.post_izin_hareket({"islem": "KULLANIM", "ad": "Deneme Kisi", "tarih": "2026-11-19", "gun": "1.5"})
                self.assertEqual(len(r["kayitlar"]), 1)
                self.assertEqual((r["kayitlar"][0]["İşlem"], r["kayitlar"][0]["Gün"]), ("KULLANIM", "1,5"))
                h = ay.yukle(yol).izin_hareketleri[0]
                self.assertEqual((h["islem"], h["gun"], h["tarih"]), ("KULLANIM", 1.5, date(2026, 11, 19)))
                with self.assertRaises(sunucu.Hata):
                    sunucu.post_izin_hareket({"islem": "KULLANIM", "ad": "Deneme Kisi", "gun": ""})
                k = r["kayitlar"][0]
                self.assertEqual(sunucu.post_izin_hareket_sil({"no": k["no"], "satir": k["satir"]})["kayitlar"], [])
            finally:
                sunucu.Durum.ayarlar_yolu = eski

    def test_ucretli_izin_kodu(self):
        self.assertEqual(motor.IZIN_KODLARI[norm("UCRTLI")], "Ücretli İzin")
        self.assertIn("Ücretli İzin", ay.IZIN_KATEGORILERI)

    def test_cekim_saati_tahmini(self):
        import pandas as pd
        g = date(2026, 11, 18)
        satirlar = [("23:40", None)] * 5 + [("07:3%d" % i, None) for i in range(8)] + [("08:5%d" % i, None) for i in range(3)] \
            + [(None, "08:04"), ("18:07", None)]  # gece vardiyası (önceki akşam) ve tek bir sıra dışı okutma yanıltmaz
        df = pd.DataFrame({"_tarih": [g] * len(satirlar), "Giriş Saat1": [a for a, _ in satirlar],
                           "Çıkış Saat1": [b for _, b in satirlar]})
        self.assertEqual(motor._cekim_saati(df, g), 8 * 60 + 52)

    def test_sgk_listesi(self):
        import pandas as pd
        from puantaj import dosyalar, sgk
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "2025-2026 SGK Rapor.xlsx"
            pd.DataFrame([["11111111111", 5, "DENEME KİŞİ", "HASTALIK", datetime(2026, 3, 2), datetime(2026, 3, 5), "AKTİF", "Üretim", "03-Mavi Yaka"]],
                         columns=["Tc Kimlik No", "Canias Sicil", "Ad Soyad", "Vaka", "Poliklinik Tarihi",
                                  "Isbasi/Kontrol Tarihi", "Aktif/Pasif", "Bölüm", "Kadro"]).to_excel(yol, index=False)
            self.assertEqual(dosyalar.tur_tani(yol), "sgk")
            k = sgk.oku(yol)
            self.assertEqual((len(k), k[0]["gun"], k[0]["ad"], k[0]["satir"]), (1, 3, "Deneme Kişi", 2))
            # yeni kayıt (Türkçe büyük harf), düzeltme (TC boş -> korunur), yanlış imzayla silme reddedilir
            sgk.kaydet(yol, {"ad": "yeni işçi", "vaka": "IS KAZASI", "bas": "2025-07-01", "bit": "2025-07-11", "bolum": "Bakım"})
            k = sgk.oku(yol)
            self.assertEqual((len(k), k[1]["ad"], k[1]["gun"]), (2, "Yeni İşçi", 10))
            sgk.kaydet(yol, {**k[0], "bas": "2026-03-02", "bit": "2026-03-09", "tc": ""}, k[0]["satir"], sgk.imza(k[0]))
            k = sgk.oku(yol)
            self.assertEqual((k[0]["gun"], k[0]["tc"]), (7, "11111111111"))
            with self.assertRaises(sgk.SgkHatasi):
                sgk.sil(yol, k[1]["satir"], "yanlis-imza")
            with self.assertRaises(sgk.SgkHatasi):
                sgk.kaydet(yol, {"ad": "X", "vaka": "HASTALIK", "bas": "2026-01-05", "bit": "2026-01-01"})
            sgk.sil(yol, k[1]["satir"], sgk.imza(k[1]))
            self.assertEqual(len(sgk.oku(yol)), 1)
            # toplu ekleme: tek yazmada; biri bile hatalıysa hiçbiri yazılmaz
            with self.assertRaises(sgk.SgkHatasi):
                sgk.toplu_ekle(yol, [{"ad": "A", "vaka": "HASTALIK", "bas": "2026-01-01"}, {"ad": "", "vaka": "HASTALIK", "bas": "2026-01-02"}])
            self.assertEqual(len(sgk.oku(yol)), 1)
            self.assertEqual(sgk.toplu_ekle(yol, [{"ad": "A B", "vaka": "HASTALIK", "bas": "2026-01-01", "bit": "2026-01-03"},
                                                  {"ad": "C D", "vaka": "ANALIK", "bas": "2026-02-01"}]), 2)
            self.assertEqual([x["ad"] for x in sgk.oku(yol)], ["Deneme Kişi", "A B", "C D"])
            self.assertTrue(list((Path(d) / "eski" / "yedek").glob("*SGK Rapor.xlsx")))  # her yazmada yedek alınır
            self.assertEqual(sgk.maskele_tc("11111111111"), "•••••••1111")

    def test_yanlis_karta_birakilan_dosya_taninir(self):
        import pandas as pd
        from puantaj import dosyalar
        with tempfile.TemporaryDirectory() as d:
            perlist = Path(d) / "liste.xlsx"
            pd.DataFrame([["A B", "Üretim", "Eleman", "Kadrolu"]],
                         columns=["Adı Soyadı", "Departman", "Görev", "Statü"]).to_excel(perlist, index=False)
            self.assertEqual(dosyalar.tur_tani(perlist), "perlist")
            ana = Path(d) / "ana"
            ana.mkdir()
            with self.assertRaises(dosyalar.DosyaHatasi) as h:
                dosyalar.yukle(ay.Ayarlar(genel={"Ana Klasör": str(ana)}), "ik", "liste.xlsx", perlist.read_bytes())
            self.assertEqual(h.exception.oneri_tur, "perlist")
            self.assertEqual(list(ana.rglob("*.xls*")), [])  # yanlış yüklemede hiçbir şey yazılmaz

    def test_gunun_plani(self):
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            for ad in ("45. Hafta..xlsx", "47. hafta vardiya listesi.xlsx"):
                (Path(d) / ad).touch()
            sec = lambda g: okuyucular.gunun_plani(Path(d), Path(d), g).name
            self.assertEqual(sec(date(2026, 11, 5)), "45. Hafta..xlsx")                 # kendi haftası
            self.assertEqual(sec(date(2026, 11, 11)), "45. Hafta..xlsx")                # 46 yok: önceki en yakın
            self.assertEqual(sec(date(2026, 11, 18)), "47. hafta vardiya listesi.xlsx")
            self.assertEqual(sec(date(2026, 11, 24)), "47. hafta vardiya listesi.xlsx")  # 48 henüz gelmedi
            self.assertEqual(sec(date(2026, 10, 27)), "47. hafta vardiya listesi.xlsx")  # daha eskisi yok: en yeni

    def test_toplu_kayit_hepsi_ya_da_hicbiri(self):
        from puantaj import sunucu
        eski = sunucu.Durum.ayarlar_yolu
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "ayar.xlsx"
            ay.sablon_olustur(yol)
            sunucu.Durum.ayarlar_yolu = str(yol)
            try:
                with self.assertRaises(sunucu.Hata) as h:
                    sunucu.post_izin_hareket_toplu({"kayitlar": [
                        {"islem": "KULLANIM", "ad": "A B", "tarih": "2026-11-24", "gun": "2"},
                        {"islem": "KULLANIM", "ad": "C D", "tarih": "2026-11-24", "gun": ""}]})   # gün yok
                self.assertEqual([x["sira"] for x in h.exception.govde["hatalar"]], [1])
                self.assertEqual(ay.yukle(yol).izin_hareketleri, [])                            # hiçbiri yazılmadı
                r = sunucu.post_izin_hareket_toplu({"kayitlar": [
                    {"islem": "KULLANIM", "ad": "A B", "tarih": "2026-11-24", "gun": "2"},
                    {"islem": "KULLANIM", "ad": "C D", "tarih": "24.11.2026", "gun": "1,5"}]})
                self.assertEqual(r["eklenen"], 2)
                # çift düşme kararı
                k = next(x for x in r["kayitlar"] if x["Ad Soyad"] == "A B")
                sunucu.post_izin_hareket_dahil({"no": k["no"], "satir": k["satir"], "deger": "EVET"})
                h_ = {x["ad"]: x for x in ay.yukle(yol).izin_hareketleri}
                self.assertEqual((h_["A B"]["dahil"], h_["C D"]["dahil"]), ("EVET", ""))
                # toplu çıkış: aynı kişinin eski kaydı güncellenir
                sunucu.post_cikis_toplu({"kayitlar": [{"ad": "E F", "tarih": "2026-11-20", "neden": "İstifa"},
                                                      {"ad": "G H", "tarih": "21.11.2026", "neden": "Sezon Sonu"}]})
                sunucu.post_cikis_toplu({"kayitlar": [{"ad": "E F", "tarih": "2026-11-22", "neden": "İstifa"}]})
                c = ay.yukle(yol).cikislar
                self.assertEqual((len(c), c[norm("E F")]["tarih"]), (2, date(2026, 11, 22)))
            finally:
                sunucu.Durum.ayarlar_yolu = eski

    def test_excelde_var_denen_hareket_dusulmez(self):
        from puantaj import izin
        bt = date(2026, 11, 19)
        k = [{"ad": "A", "anahtar": "A", "departman": "D", "gorev": "", "kidem": None, "devreden": 0.0, "hakedilen": 0.0,
              "toplam": 0.0, "kullanilan": 0.0, "kalan": 10.0}]
        h = lambda dahil: [{"tarih": bt, "ad": "A", "islem": "KULLANIM", "gun": 2.0, "dahil": dahil}]
        self.assertEqual(izin.uygula(k, h(""), bt, bt)[0]["kalan"], 8)      # karar yok: düşülür
        self.assertEqual(izin.uygula(k, h("EVET"), bt, bt)[0]["kalan"], 10)  # Excel'de var: düşülmez
        self.assertEqual(izin.uygula(k, h("HAYIR"), bt, bt)[0]["kalan"], 8)

    def test_plan_dosya_adlari(self):
        from puantaj import okuyucular
        for ad in ("47. hafta vardiya listesi.xlsx", "43. hafta vardiya planı.xlsx", "45. Hafta..xlsx",
                   "43. hafta servis vardiya listesi.xls"):
            self.assertTrue(okuyucular.plan_adi_mi(ad), ad)
        self.assertFalse(okuyucular.plan_adi_mi("Hafta sonu mesaisi.xlsx"))

    def test_hafta_sonu_plani(self):
        import pandas as pd
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "47. hafta vardiya listesi.xlsx"
            basliklar = ["Adı Soyadı", "Departman", "Personel Durumu", "Vardiya Bilgisi"]
            with pd.ExcelWriter(yol) as w:
                pd.DataFrame([["ALİ VELİ", "Üretim", "Mavi Yaka", "08:00-16:00"]], columns=basliklar).to_excel(w, "Üretim", index=False)
                pd.DataFrame([["ALİ VELİ", "Üretim", "Mavi Yaka", "08:00-16:00"], ["AYŞE KARA", "Etiket", "Mavi Yaka", "08:00/16:00"]],
                             columns=basliklar).to_excel(w, "PAZAR ÇALIŞMASI", index=False)
            self.assertEqual(okuyucular.vardiya_plani_bul(Path(d), Path(d), 47), yol)
            self.assertNotIn(norm("AYŞE KARA"), okuyucular.vardiya_plani_oku(yol))  # pazar sekmesi hafta içine karışmaz
            pazar = date(2026, 11, 22)
            df = pd.DataFrame({"_tarih": [pazar]})
            gelen = {pazar: [motor.Kisi(ad="Ali Veli", anahtar=norm("ALİ VELİ"), departman="Üretim", vardiya=None,
                                        giris=480, cikis=None, durum=motor.MEVCUT),
                             motor.Kisi(ad="Plansiz Gelen", anahtar=norm("Plansiz Gelen"), departman="Üretim",
                                        vardiya=None, giris=480, cikis=None, durum=motor.MEVCUT)]}
            p = motor._hafta_sonu_plani(Path(d), Path(d), date(2026, 11, 23), df, gelen, ay.Ayarlar())[pazar]
            self.assertEqual({x["ad"]: x["geldi"] for x in p["planli"]}, {"Ali Veli": True, "Ayşe Kara": False})
            self.assertEqual(p["plansiz"], ["Plansiz Gelen"])
            self.assertEqual(p["planli"][0]["vardiya"], "08:00-16:00")

    def test_yeni_departman_adlari(self):
        a = ay.Ayarlar()
        for ham, grup, _ in ay.VARSAYILAN_GRUPLAMA:
            a.gruplama[norm(ham)] = grup
        self.assertEqual(motor._grupla(a, "İnsan Kaynakları ve İdari İşler"), "İnsan Kaynakları")
        self.assertEqual(motor._grupla(a, "Mali İşler- İdari İşler"), "Mali İşler")

    def test_yalnizca_hafta_adli_plan_bulunur(self):
        from puantaj import okuyucular
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "45. Hafta..xlsx").touch()
            (Path(d) / "Hafta sonu mesaisi.xlsx").touch()
            self.assertEqual(okuyucular.vardiya_plani_bul(Path(d), Path(d)).name, "45. Hafta..xlsx")


class NotTestleri(unittest.TestCase):
    """Günün Notları ekranındaki notların doğru sekmeye yazılması (İK'nın 05.11.2026 notları)."""
    GUN = date(2026, 11, 5)

    def test_notlar_dogru_sekmeye(self):
        ekler, hatalar = ay.notlari_cevir(self.GUN, [
            {"ad": "Çiğdem Egel", "tur": "IZIN", "deger": "Ücretsiz İzin", "sure": "bugun"},
            {"ad": "Emine Yılmaz", "tur": "VARDIYA", "deger": "16:00-00:00", "sure": "hafta"},
            {"ad": "Nureddin Kazan", "tur": "VARDIYA", "deger": "16:00-00:00", "sure": "bugun"},
            {"ad": "Rabiye Kocaağa", "tur": "IZIN", "deger": "Raporlu (Sağlık Raporu)", "sure": "aralik",
             "bas": "05.11.2026", "bit": "07.11.2026"},
            {"ad": "Hasena Gür", "tur": "MEVCUT", "deger": "", "sure": "hafta"},
        ])
        self.assertEqual(hatalar, [])
        self.assertEqual(ekler["Günlük Düzeltmeler"], [
            ["05.11.2026", "Çiğdem Egel", "İZİN", "Ücretsiz İzin", "05.11.2026 tarihinde ücretsiz izinlidir."],
            ["05.11.2026", "Nureddin Kazan", "VARDİYA", "16:00-00:00", ""],
            ["05.11.2026", "Hasena Gür", "MEVCUT", "", ""]])  # MEVCUT her zaman yalnızca o gün
        self.assertEqual(ekler["Vardiya İstisnaları"], [["Emine Yılmaz", "16:00-00:00", "05.11.2026", "08.11.2026", ""]])
        self.assertEqual(ekler["İzin-Rapor Kayıtları"], [[
            "Rabiye Kocaağa", "", "Raporlu (Sağlık Raporu)", "05.11.2026-07.11.2026 tarihleri arasında raporludur.",
            "05.11.2026", "07.11.2026"]])
        for sekme, satirlar in ekler.items():
            self.assertEqual(ay.dogrula(sekme, satirlar), [], sekme)

    def test_hatali_notlar(self):
        _, hatalar = ay.notlari_cevir(self.GUN, [
            {"ad": "", "tur": "IZIN"}, {"ad": "A B", "tur": "VARDIYA", "deger": "akşam"},
            {"ad": "A B", "tur": "IZIN", "deger": "Yıllık İzin", "sure": "aralik", "bas": "07.11.2026", "bit": "05.11.2026"}])
        self.assertEqual([i for i, _ in hatalar], [0, 1, 2])

    def test_gunun_notlari_sureye_gore(self):
        ekler, _ = ay.notlari_cevir(self.GUN, [
            {"ad": "Emine Yılmaz", "tur": "VARDIYA", "deger": "16:00-00:00", "sure": "hafta"},
            {"ad": "Nureddin Kazan", "tur": "VARDIYA", "deger": "16:00-00:00", "sure": "bugun"}])
        veriler = {**ekler, "Vardiya İstisnaları": ekler["Vardiya İstisnaları"] + [["Kalıcı Kişi", "09:00-17:00", "", "", ""]]}
        self.assertEqual([n["ad"] for n in ay.gunun_notlari(veriler, self.GUN)], ["Emine Yılmaz", "Nureddin Kazan"])
        self.assertEqual([n["ad"] for n in ay.gunun_notlari(veriler, date(2026, 11, 7))], ["Emine Yılmaz"])
        self.assertEqual(ay.gunun_notlari(veriler, date(2026, 11, 9)), [])  # hafta bitti


class YedekTestleri(unittest.TestCase):
    def _dosya(self, klasor, gun, ad="Puantaj_Ayarlar.xlsx", boyut=10):
        klasor.mkdir(parents=True, exist_ok=True)
        p = klasor / f"{gun:%Y-%m-%d}-1200 {ad}"
        p.write_bytes(b"x" * boyut)
        return p

    def test_bir_yildan_eskiler_temizlenir_en_yeni_20_kalir(self):
        from datetime import timedelta
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            yk = Path(d) / "eski" / "yedek"
            bugun = date(2027, 12, 1)
            yeni = [self._dosya(yk, bugun - timedelta(days=i)) for i in range(5)]
            yasli = [self._dosya(yk, bugun - timedelta(days=400 + i)) for i in range(30)]
            baska = self._dosya(yk, bugun - timedelta(days=900), ad="x Puantaj_Ayarlar.xlsx")  # başka dosyanın yedeği
            self.assertEqual(yedek.temizle(yk, "Puantaj_Ayarlar.xlsx", bugun), 15)  # 35 yedekten en yeni 20'si kalır
            self.assertTrue(all(p.exists() for p in yeni))
            self.assertEqual(sum(p.exists() for p in yasli), 15)
            self.assertTrue(baska.exists())
            for i in range(40):  # 1 yıl içindekiler sayı sınırı aşılsa da silinmez
                self._dosya(yk, bugun - timedelta(days=10 + i), ad="b.xlsx")
            self.assertEqual(yedek.temizle(yk, "b.xlsx", bugun), 0)

    def test_otomatik_temizlik_yuklenen_dosyalarin_eskilerine_dokunmaz(self):
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            ana = Path(d)
            sgk = ana / "2025-2026 SGK Rapor.xlsx"
            sgk.write_bytes(b"x")
            yuklenen = [self._dosya(ana / "eski", date(2020, 1, 1 + i), ad=sgk.name) for i in range(25)]
            for _ in range(3):
                yedek.yedekle(sgk)
            self.assertTrue(all(p.exists() for p in yuklenen))  # eski/ içindekiler kendiliğinden hiç silinmez
            self.assertEqual(len(list((ana / "eski" / "yedek").glob(f"* {sgk.name}"))), 3)
            self.assertEqual(yedek.temizle(ana / "eski", sgk.name, date(2027, 1, 1)), 0)  # eski/ temizlenmez

    def test_ozel_karakterli_ad_ve_ayni_saniye(self):
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "liste [2026].xlsx"
            yol.write_bytes(b"x")
            yollar = {yedek.yedekle(yol) for _ in range(3)}  # aynı saniyede üç yedek: hiçbiri ezilmez
            self.assertEqual(len(yollar), 3)
            onceki, yedek.EN_AZ = yedek.EN_AZ, 1
            try:
                self.assertEqual(yedek.temizle(yol.parent / "eski" / "yedek", yol.name, date(2030, 1, 1)), 2)
            finally:
                yedek.EN_AZ = onceki

    def test_boyut_siniri_en_eskileri_siler(self):
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            yk = Path(d) / "eski" / "yedek"
            eskisi = self._dosya(yk, date(2027, 1, 1), boyut=600)
            yenisi = self._dosya(yk, date(2027, 1, 2), boyut=600)
            onceki, yedek.BOYUT_SINIRI = yedek.BOYUT_SINIRI, 1000
            try:
                yedek.temizle(yk, "Puantaj_Ayarlar.xlsx", date(2027, 1, 3))
            finally:
                yedek.BOYUT_SINIRI = onceki
            self.assertFalse(eskisi.exists())
            self.assertTrue(yenisi.exists())

    def test_ayarlar_kaydedilince_yedek_alinir(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "Puantaj_Ayarlar.xlsx"
            shutil.copy2(AYARLAR, yol)
            veriler = ay.satirlari_oku(yol)
            ay.satirlari_kaydet(yol, veriler)
            ay.satirlari_kaydet(yol, veriler)
            self.assertEqual(len(list((Path(d) / "eski" / "yedek").glob("* Puantaj_Ayarlar.xlsx"))), 2)

    def test_elle_bosaltma_yalniz_uygulamanin_klasorlerine_bakar(self):
        from datetime import timedelta
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            masaustu = Path(d)
            ana = masaustu / "NARSOFT- PUANTAJ"
            ana.mkdir()
            guncel = ana / "PERLİST.xls"
            guncel.write_bytes(b"x")
            bugun = date(2027, 6, 1)
            yeni = self._dosya(ana / "eski", bugun - timedelta(days=5), ad="PERLİST.xls")
            yasli = self._dosya(ana / "KASIM PUANTAJ" / "eski", bugun - timedelta(days=100), ad="04.11.2026 Puantaj Raporu.xls")
            ayar_yedek = self._dosya(masaustu / "eski" / "yedek", bugun - timedelta(days=200))
            kullanici = [self._dosya(masaustu / "baska" / "eski", date(2020, 1, 1), ad="kisisel2.docx"),
                         self._dosya(ana / "KASIM PUANTAJ" / "alt" / "eski", date(2020, 1, 1), ad="derin.xlsx"),
                         self._dosya(masaustu / "eski", date(2020, 1, 1), ad="masaustu-eski.docx")]
            # ayarlar dosyası masaüstündeyse bile yalnızca onun eski/yedek klasörüne bakılır
            klasorler = yedek.eski_klasorleri(ana, ana / "GÜNLÜK PUANTAJ RAPORU", masaustu)
            self.assertEqual(yedek.ozet(klasorler, bugun=bugun)["adet"], 3)
            self.assertEqual(yedek.ozet(klasorler, 30, bugun)["adet"], 2)
            self.assertEqual(yedek.bosalt(klasorler, 30, bugun)["adet"], 2)
            self.assertFalse(yasli.exists())
            self.assertFalse(ayar_yedek.exists())
            self.assertTrue(yeni.exists())
            yedek.bosalt(klasorler, None, bugun)
            self.assertFalse(yeni.exists())
            self.assertTrue(guncel.exists())  # kullanılan dosyaya dokunulmaz
            self.assertTrue(all(p.exists() for p in kullanici))  # başka 'eski' klasörlerine dokunulmaz

    def test_buyuk_harfli_eski_klasoru_secilmez(self):
        from puantaj import yedek
        with tempfile.TemporaryDirectory() as d:
            ana = Path(d)
            p = self._dosya(ana / "arsiv" / "Eski", date(2020, 1, 1), ad="kisisel.docx")
            self.assertEqual(yedek.eski_klasorleri(ana), [])
            self.assertTrue(p.exists())

    def test_ayni_dakikada_iki_yukleme_eskiyi_ezmez(self):
        from puantaj import dosyalar
        a = ay.yukle(AYARLAR)
        with tempfile.TemporaryDirectory() as d:
            kopya = Path(d) / "NARSOFT- PUANTAJ"
            shutil.copytree(sentetik_veri_uret.KOK, kopya)
            a.genel["Ana Klasör"] = str(kopya)
            perlist = kopya / "Zeytursan Personel Liste (PERLİST).xlsx"
            icerik = perlist.read_bytes()
            dosyalar.yukle(a, "perlist", perlist.name, icerik)
            dosyalar.yukle(a, "perlist", perlist.name, icerik)
            self.assertEqual(len(list((kopya / "eski").glob(f"* {perlist.name}"))), 2)

    def test_gecici_rapor_dosyasi_gecmise_karismaz(self):
        from puantaj import gecmis
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "~$tmp123-2026-10-25-gunluk-puantaj-raporu.xlsx").write_bytes(b"bozuk")
            self.assertEqual(gecmis.rapor_gecmisi(d), {})


class GecikmeTestleri(unittest.TestCase):
    def _k(self, vardiya, giris):
        return motor.Kisi(ad="X", anahtar="X", departman="Üretim", vardiya=vardiya, giris=giris, cikis=None,
                          durum=motor.MEVCUT)

    def test_gece_yarisi_onceki_aksam_girisi_erken_sayilir(self):
        self.assertEqual(self._k((0, 480), 23 * 60 + 33).gecikme, -27)        # 00:00 vardiyası, 23:33 giriş: 27 dk erken
        self.assertLess(self._k((480, 960), 23 * 60 + 34).gecikme, 0)          # 08:00 planlı, gece girmiş: geç değil
        self.assertEqual(self._k((0, 480), 20).gecikme, 20)                    # 00:20 giriş: 20 dk geç
        self.assertEqual(self._k((480, 960), 8 * 60 + 40).gecikme, 40)         # normal geç giriş
        self.assertEqual(self._k((960, 0), 15 * 60 + 50).gecikme, -10)         # 16:00 vardiyası, 15:50: erken


class GecGeldiNotuTestleri(unittest.TestCase):
    def test_gec_geldi_notu_listede_kalir_nedeni_yazar(self):
        a = ay.yukle(AYARLAR)
        ilk = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
        gec = ilk.gec_girenler[0]                                      # kart okutmuş, geç kalmış biri
        devamsiz = next(k for k in ilk.devamsizlar if k.vardiya == (480, 960))  # kart okutmamış biri
        a.duzeltmeler += [
            {"tarih": T, "ad": gec.ad, "islem": "GEC", "deger": "", "aciklama": "Doktor randevusu"},
            {"tarih": T, "ad": devamsiz.ad, "islem": "GEC", "deger": "09:40", "aciklama": "Trafik kazası"},
        ]
        s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
        k = {x.ad: x for x in s.kisiler}
        self.assertIn(gec.ad, [x.ad for x in s.gec_girenler])          # listede kalır, sayı değişmez
        self.assertEqual(k[gec.ad].aciklama, "Geç geldi: Doktor randevusu")
        self.assertEqual(k[gec.ad].giris, gec.giris)                   # Narsoft saati korunur
        self.assertEqual((k[devamsiz.ad].durum, k[devamsiz.ad].giris, k[devamsiz.ad].gecikme), (motor.MEVCUT, 580, 100))
        self.assertIn(devamsiz.ad, [x.ad for x in s.gec_girenler])
        self.assertEqual(len(s.gec_girenler), len(ilk.gec_girenler) + 1)
        self.assertEqual(len(s.devamsizlar), len(ilk.devamsizlar) - 1)

    def test_gec_geldi_notu_neden_ister(self):
        _, hatalar = ay.notlari_cevir(T, [{"ad": "Deniz Aydın", "tur": "GEC", "deger": "", "aciklama": ""}])
        self.assertTrue(hatalar and "nedenini" in hatalar[0][1])
        ekler, hatalar = ay.notlari_cevir(T, [{"ad": "Deniz Aydın", "tur": "GEC", "deger": "09:40", "aciklama": "Trafik"}])
        self.assertEqual((hatalar, ekler["Günlük Düzeltmeler"][0][2:]), ([], ["GEÇ", "09:40", "Trafik"]))
        self.assertEqual(ay.dogrula("Günlük Düzeltmeler", [["26.10.2026", "Deniz Aydın", "GEÇ", "9.40", "Trafik"]]), [])


class DepartmanBirlestirmeTestleri(unittest.TestCase):
    def test_proses_ve_kalite_birlesir(self):
        a = ay.yukle(AYARLAR)
        for ham in ("Kalite", "Proses-Üretim", "PROSES ÜRETİM"):
            self.assertEqual(motor._grupla(a, ham), "Proses & Kalite")
        ozet = {norm(h): o for h, _, o in ay.VARSAYILAN_GRUPLAMA}
        self.assertEqual((ozet[norm("Kalite")], ozet[norm("Proses-Üretim")]), ("Proses & Kalite", "Proses & Kalite"))
        self.assertEqual((ozet[norm("Ar-Ge")], ozet[norm("Ür-Ge")]), ("Ar-Ge & Ür-Ge", "Ar-Ge & Ür-Ge"))   # ayrı kalır


class YeniGirisTestleri(unittest.TestCase):
    """Günün Notları > Yeni işe giriş: listeye girene kadar giriş tarihinden itibaren personel sayısına eklenir."""

    def test_not_yeni_girisler_sekmesine_yazilir(self):
        ekler, hatalar = ay.notlari_cevir(T, [
            {"ad": "Yeni Deneme", "tur": "YENI", "deger": "Mevsimlik", "departman": "Üretim", "vardiya": "08:00-16:00"}])
        self.assertEqual(hatalar, [])
        self.assertEqual(ekler, {"Yeni Girişler": [["Yeni Deneme", "Mevsimlik", "Üretim", "08:00-16:00", "26.10.2026", ""]]})
        self.assertEqual(ay.dogrula("Yeni Girişler", ekler["Yeni Girişler"]), [])
        gunluk = ay.gunun_notlari(ekler, T)
        self.assertEqual([(n["ne"], n["deger"]) for n in gunluk], [("Yeni işe giriş", "Mevsimlik · Üretim · 08:00-16:00")])
        self.assertEqual(ay.gunun_notlari(ekler, date(2026, 10, 27)), [])   # yalnızca giriş günü listelenir

    def test_eksik_bilgi_hatasi(self):
        _, hatalar = ay.notlari_cevir(T, [
            {"ad": "A", "tur": "YENI", "deger": "", "departman": "Üretim"},
            {"ad": "B", "tur": "YENI", "deger": "Kadrolu", "departman": ""},
            {"ad": "C", "tur": "YENI", "deger": "Kadrolu", "departman": "Bakım", "vardiya": "sabah"}])
        self.assertEqual([i for i, _ in hatalar], [0, 1, 2])
        self.assertTrue(ay.dogrula("Yeni Girişler", [["X", "Stajyer", "Üretim", "", "26.10.2026", ""]]))

    def test_giris_tarihinden_itibaren_sayilir_cift_sayilmaz(self):
        an = datetime(2026, 10, 26, 10, 0)
        temel = motor.hesapla(ay.yukle(AYARLAR), T, an)
        listede = next(k["ad"] for k in temel.kadro_kisileri[next(iter(temel.kadro_kisileri))] if k["tur"] == "Kadrolu")
        a = ay.yukle(AYARLAR)
        a.yeni_girisler = {
            norm("Yeni Kadrolu Deneme"): {"ad": "Yeni Kadrolu Deneme", "tur": "KADROLU", "departman": "Muhasebe", "vardiya": None, "bas": T},
            norm("Gelecek Mevsimlik"): {"ad": "Gelecek Mevsimlik", "tur": "MEVSIMLIK", "departman": "Üretim", "vardiya": None,
                                        "bas": date(2026, 10, 27)},
            norm(listede): {"ad": listede, "tur": "MEVSIMLIK", "departman": "Üretim", "vardiya": None, "bas": T},
        }
        s = motor.hesapla(a, T, an)
        self.assertEqual((s.kadrolu, s.mevsimlik), (temel.kadrolu + 1, temel.mevsimlik))   # yalnızca yeni kadrolu
        self.assertEqual(sum(k for _, k, _ in s.kadro_ozeti), s.kadrolu)
        self.assertTrue(any("Bugün işe başlayanlar" in n and "Yeni Kadrolu Deneme" in n for n in s.notlar))
        self.assertFalse(any("Gelecek Mevsimlik" in n for n in s.notlar))
        # kaynak listeler (okuyucu önbelleği) değişmemeli: ayarsız hesap yine aynı sayıyı verir
        self.assertEqual(motor.hesapla(ay.yukle(AYARLAR), T, an).kadrolu, temel.kadrolu)


class AyriDevamsizSayfasiTestleri(unittest.TestCase):
    """İK isteği (10.12.2026): devamsız ve geç girenler Yönetici Özeti'nde; ayrı sayfa yalnızca ayarla açılır."""

    def test_ayar(self):
        self.assertFalse(ay.Ayarlar().ayri_devamsiz_sayfasi())
        self.assertFalse(ay.Ayarlar(genel={"Ayrı Devamsız ve Geç Giriş Sayfası": "Hayır"}).ayri_devamsiz_sayfasi())
        self.assertTrue(ay.Ayarlar(genel={"Ayrı Devamsız ve Geç Giriş Sayfası": "evet"}).ayri_devamsiz_sayfasi())

    def test_sayfa_yalnizca_istenirse_eklenir_ozet_listeleri_korunur(self):
        s = motor.hesapla(ay.yukle(AYARLAR), T, datetime(2026, 10, 26, 10, 0))
        self.assertTrue(s.devamsizlar and s.gec_girenler)
        with tempfile.TemporaryDirectory() as d:
            wb = openpyxl.load_workbook(rapor.yaz(s, d))
            self.assertNotIn("Devamsız ve Geç Giriş", wb.sheetnames)
            ozet = [str(h.value) for satir in wb["Yönetici Özeti"].iter_rows() for h in satir if h.value is not None]
            for k in s.devamsizlar:                        # devamsızlar özette ad ad
                self.assertIn(k.ad, ozet)
            # İK isteği (30.12.2026): departman oranı, geç giriş ve notlar özetten kaldırıldı
            self.assertFalse(any(m.startswith(("GEÇ GİRİŞ", "DEPARTMAN BAZINDA", "NOTLAR")) for m in ozet))
            wb = openpyxl.load_workbook(rapor.yaz(s, d, uzerine_yaz=True, ayri_devamsiz=True))
            self.assertIn("Devamsız ve Geç Giriş", wb.sheetnames)
            ayri = [str(h.value) for satir in wb["Devamsız ve Geç Giriş"].iter_rows() for h in satir if h.value is not None]
            for k in s.gec_girenler:                       # geç girenler ayrı sayfada
                self.assertIn(k.ad, ayri)


class SayfaSecimiTestleri(unittest.TestCase):
    """İK isteği (30.12.2026): Kadro Dağılımı ve Yıllık İzin Bakiyeleri sayfaları Evet/Hayır ile seçilir."""

    def test_varsayilan_evet_hayir_secilince_eklenmez(self):
        self.assertTrue(ay.Ayarlar().kadro_dagilimi_sayfasi())
        self.assertTrue(ay.Ayarlar().izin_bakiyeleri_sayfasi())
        self.assertFalse(ay.Ayarlar(genel={"Kadro Dağılımı Sayfası": "Hayır"}).kadro_dagilimi_sayfasi())
        s = motor.hesapla(ay.yukle(AYARLAR), T, datetime(2026, 10, 26, 10, 0))
        with tempfile.TemporaryDirectory() as d:
            ad = openpyxl.load_workbook(rapor.yaz(s, d, kadro_dagilimi=False, izin_bakiyeleri=False)).sheetnames
            self.assertNotIn("Kadro Dağılımı", ad)
            self.assertNotIn("Yıllık İzin Bakiyeleri", ad)
            self.assertIn("Yönetici Özeti", ad)

    def test_ekranda_secim_kutusu_olarak_isaretlenir(self):
        from puantaj import sunucu
        self.assertEqual(set(ay.EVET_HAYIR_AYARLARI), {k for k, *_ in ay.GENEL_VARSAYILAN if k.endswith("Sayfası")})
        self.assertIn('"evet_hayir": k in ay.EVET_HAYIR_AYARLARI', Path(sunucu.__file__).read_text(encoding="utf-8"))


class KadroGruplariTestleri(unittest.TestCase):
    """Kadro Grupları ekranı: kullanıcı departmanları istediği gibi birleştirir / ayırır."""
    RAPOR = staticmethod(lambda ham: f"R-{ham}")

    def test_birlestirme_satiri_ekler_ve_ayarlardan_okunur(self):
        satirlar = ay.ozet_atamalarini_uygula([], [("Etiket", "Üretim"), ("Muhasebe", "Finans")], self.RAPOR)
        self.assertEqual(satirlar, [["Etiket", "R-Etiket", "Üretim"], ["Muhasebe", "R-Muhasebe", "Finans"]])
        self.assertEqual(ay.ozet_secimleri(satirlar), {norm("Etiket"): "Üretim", norm("Muhasebe"): "Finans"})
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "a.xlsx"
            ay.sablon_olustur(yol)
            veriler = ay.satirlari_oku(yol)
            veriler["Departman Gruplama"] = ay.ozet_atamalarini_uygula(
                veriler["Departman Gruplama"], [("Etiket", "Üretim"), ("Kalite", "Kalite")], self.RAPOR)
            ay.satirlari_kaydet(yol, veriler)
            a = ay.yukle(yol)
            self.assertEqual(a.ozet_grubu("ETİKET"), "Üretim")
            self.assertEqual(a.ozet_grubu("Kalite"), "Kalite")              # Proses'ten ayrıldı
            self.assertEqual(a.ozet_grubu("Proses"), "Proses & Kalite")     # dokunulmayan aynı kalır
            self.assertEqual(motor._grupla(a, "Etiket"), "Etiket")          # günlük rapor grubu değişmez

    def test_varsayilana_donus_secimi_siler(self):
        satirlar = [["Etiket", "Etiket", "Üretim"], ["Kalite", "Proses & Kalite", "Kalite"]]
        sonuc = ay.ozet_atamalarini_uygula(satirlar, [("etiket", ""), ("Kalite", "Proses & Kalite")], self.RAPOR)
        self.assertEqual([s[2] for s in sonuc], ["", ""])
        self.assertEqual(ay.ozet_secimleri(sonuc), {})
        self.assertEqual(len(sonuc), 2)                                      # yeni satır eklenmez

    def test_yeni_sablonda_ozet_grubu_bos(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "a.xlsx"
            ay.sablon_olustur(yol)
            self.assertEqual(ay.ozet_secimleri(ay.satirlari_oku(yol)["Departman Gruplama"]), {})


class PuantajEsasTestleri(unittest.TestCase):
    def test_puantajdaki_rapor_kodu_vardiya_baslamamis_olsa_da_gecerli(self):
        import pandas as pd
        a = ay.yukle(AYARLAR)
        with tempfile.TemporaryDirectory() as d:
            kopya = Path(d) / "NARSOFT- PUANTAJ"
            shutil.copytree(sentetik_veri_uret.KOK, kopya)
            a.genel["Ana Klasör"] = str(kopya)
            ilk = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
            hedef = next(k for k in ilk.kisiler if k.durum == motor.HENUZ)  # vardiyası 10:00'da başlamamış biri
            dosya = next((kopya / "EKİM PUANTAJ").glob("*Rapor.xlsx"))
            df = pd.read_excel(dosya)
            ad, soyad = df["Adı"].astype(str), df["Soyadı"].astype(str)
            sec = ((ad + " " + soyad).map(norm) == hedef.anahtar) & (pd.to_datetime(df["Tarih"]).dt.date == T)
            self.assertEqual(sec.sum(), 1)
            df.loc[sec, ["Durum", "Giriş Saat1", "Çıkış Saat1"]] = ["İSTİRAHAT", "", ""]
            df.to_excel(dosya, index=False)
            s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
            self.assertEqual(next(k for k in s.kisiler if k.anahtar == hedef.anahtar).durum, "Raporlu (Sağlık Raporu)")


class PlanVardiyasiTestleri(unittest.TestCase):
    def test_bugun_girisi_yoksa_plan_vardiyasi_esas_dunku_farkli_vardiya_uyari(self):
        """İK kararı (01.12.2026): plan 08-16, kişi dün 16-00 çalışmış ve bugün girişi yok -> plandaki 08-16 esas."""
        import pandas as pd
        a = ay.yukle(AYARLAR)
        with tempfile.TemporaryDirectory() as d:
            kopya = Path(d) / "NARSOFT- PUANTAJ"
            shutil.copytree(sentetik_veri_uret.KOK, kopya)
            a.genel["Ana Klasör"] = str(kopya)
            t = date(2026, 10, 27)  # salı: dün (pazartesi) aynı plan haftası
            dosya = next((kopya / "EKİM PUANTAJ").glob("*Rapor.xlsx"))
            df = pd.read_excel(dosya)
            gun = pd.to_datetime(df["Tarih"]).dt.date
            ilk = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
            hedef = next(k for k in ilk.kisiler if k.vardiya == (480, 960) and k.durum == motor.MEVCUT)
            sec = (df["Adı"].astype(str) + " " + df["Soyadı"].astype(str)).map(norm) == hedef.anahtar
            dun = df[sec & (gun == T)].copy()
            dun[["Giriş Saat1", "Çıkış Saat1", "Durum"]] = ["15:55", "00:02", ""]   # pazartesi 16-00 çalıştı
            bugun = dun.copy()
            bugun["Tarih"] = pd.Timestamp(t)
            bugun[["Giriş Saat1", "Çıkış Saat1", "Durum"]] = ["", "", "DEVAMSIZ"]   # salı girişi yok
            diger = df[~sec].copy()
            diger_t = diger[gun[~sec] == T].copy()
            diger_t["Tarih"] = pd.Timestamp(t)
            pd.concat([diger, dun, diger_t, bugun]).to_excel(kopya / "EKİM PUANTAJ" / "27102026081500Rapor.xlsx", index=False)
            s = motor.hesapla(a, t, datetime(2026, 10, 27, 10, 0))
            k = next(x for x in s.kisiler if x.anahtar == hedef.anahtar)
            self.assertEqual((k.vardiya, k.durum), ((480, 960), motor.DEVAMSIZ))   # plan esas: 10:00'da devamsız
            self.assertTrue(any("Dün planındakinden farklı vardiyada" in n and hedef.ad in n for n in s.notlar))


class DosyaKaldirTestleri(unittest.TestCase):
    def test_bagli_dosya_kaldirilir_silinmez(self):
        from puantaj import dosyalar
        a = ay.yukle(AYARLAR)
        with tempfile.TemporaryDirectory() as d:
            kopya = Path(d) / "NARSOFT- PUANTAJ"
            shutil.copytree(sentetik_veri_uret.KOK, kopya)
            a.genel["Ana Klasör"] = str(kopya)
            kart = next(x for x in dosyalar.durum(a, T) if x["tur"] == "mevsimlik")
            self.assertTrue(kart["ad"])
            ad = dosyalar.kaldir(a, "mevsimlik", T)
            self.assertFalse((kopya / ad).exists())
            self.assertEqual(len(list((kopya / "eski").glob(f"* {ad}"))), 1)        # silinmedi, eski/'ye taşındı
            self.assertIsNone(next(x for x in dosyalar.durum(a, T) if x["tur"] == "mevsimlik")["ad"])
            with self.assertRaises(dosyalar.DosyaHatasi):                           # artık bağlı dosya yok
                dosyalar.kaldir(a, "mevsimlik", T)
            s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))                   # rapor yine üretilir
            self.assertTrue(any("MEVSİMLİK" in n for n in s.notlar))


class TasinabilirTestleri(unittest.TestCase):
    def test_flashta_her_bilgisayar_kendi_ayarini_hatirlar(self):
        from puantaj import uygulama
        eski = (uygulama.TASINABILIR, uygulama.KLASOR, uygulama.AYAR_DOSYASI, uygulama.BILGISAYAR)
        with tempfile.TemporaryDirectory() as d:
            try:
                uygulama.TASINABILIR, uygulama.KLASOR = True, Path(d) / "veri"
                uygulama.AYAR_DOSYASI = uygulama.KLASOR / "uygulama.json"
                uygulama.BILGISAYAR = "PC-A"
                uygulama.ayar_yaz(ayarlar_yolu=r"C:\A\Puantaj_Ayarlar.xlsx")
                uygulama.BILGISAYAR = "PC-B"
                self.assertEqual(uygulama.ayar_oku(), {})  # yeni bilgisayar: kurulum ekranı açılır
                uygulama.ayar_yaz(ayarlar_yolu=r"D:\B\Puantaj_Ayarlar.xlsx")
                uygulama.BILGISAYAR = "PC-A"
                self.assertEqual(uygulama.ayar_oku()["ayarlar_yolu"], r"C:\A\Puantaj_Ayarlar.xlsx")
                self.assertFalse(uygulama.gorev_kur("09:30", "x")[0])  # flash'ta otomatik görev kurulmaz
                self.assertFalse(uygulama.gorev_var_mi())
                self.assertEqual([x.name for x in uygulama.KLASOR.iterdir()], ["uygulama.json"])  # geçici dosya kalmaz
            finally:
                uygulama.TASINABILIR, uygulama.KLASOR, uygulama.AYAR_DOSYASI, uygulama.BILGISAYAR = eski


class HataTestleri(unittest.TestCase):
    def test_ay_klasoru_yoksa_eski_aya_dusmez(self):
        a = ay.yukle(AYARLAR)
        with self.assertRaises(EksikDosya) as e:
            motor.hesapla(a, date(2026, 11, 2), datetime(2026, 11, 2, 10, 0))
        self.assertIn("KASIM PUANTAJ", str(e.exception))

    def test_narsoft_dosyasi_yoksa_durur(self):
        a = ay.yukle(AYARLAR)
        with self.assertRaises(EksikDosya):
            motor.hesapla(a, date(2026, 10, 27), datetime(2026, 10, 27, 10, 0))

    def test_perlist_yoksa_varsayilan_kullanilir(self):
        with tempfile.TemporaryDirectory() as d:
            kopya = Path(d) / "NARSOFT- PUANTAJ"
            shutil.copytree(sentetik_veri_uret.KOK, kopya)
            (kopya / "Zeytursan Personel Liste (PERLİST).xlsx").unlink()
            a = ay.yukle(AYARLAR)
            a.genel["Ana Klasör"] = str(kopya)
            s = motor.hesapla(a, T, datetime(2026, 10, 26, 10, 0))
            self.assertEqual(s.kadrolu, 137)
            self.assertTrue(any("PERLİST dosyası bulunamadı" in n for n in s.notlar))


class GuncellemeTestleri(unittest.TestCase):
    """Ayarlar > Güncelleme: ağa çıkmadan, GitHub yanıtı taklit edilerek."""

    def setUp(self):
        from puantaj import guncelleme
        self.g = guncelleme
        self.tmp = Path(tempfile.mkdtemp())
        self.kurulu = self.tmp / "paket"  # Elif Hanım'daki gibi kurulu paket (git deposu değil)
        shutil.copytree(PROJE / "puantaj", self.kurulu / "puantaj", ignore=shutil.ignore_patterns("__pycache__"))
        self.yeni_kod = self.tmp / "yeni" / "puantaj"
        shutil.copytree(PROJE / "puantaj", self.yeni_kod, ignore=shutil.ignore_patterns("__pycache__"))
        (self.yeni_kod / "__init__.py").write_text('SURUM = "2099.01.01"\n', encoding="utf-8")
        self.zip = guncelleme.paket_olustur(self.yeni_kod)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _sahte(self, surum="2099.01.01", zip_veri=None, sha=None):
        import json
        zip_veri = self.zip if zip_veri is None else zip_veri
        yanitlar = {
            self.g.SON_SURUM_URL: json.dumps({"tag_name": "v" + surum, "body": "deneme", "published_at": "2099-01-01T00:00:00Z",
                                            "assets": [{"name": "puantaj-kod.zip", "browser_download_url": "Z"},
                                                       {"name": "puantaj-kod.zip.sha256", "browser_download_url": "S"}]}).encode(),
            "Z": zip_veri, "S": (sha or self.g.sha256(zip_veri)).encode()}
        return lambda url, *a: yanitlar[url]

    def test_surum_karsilastirma_ve_denetle(self):
        self.assertLess(self.g.surum_demeti("2026.12.30"), self.g.surum_demeti("v2026.12.30.2"))
        self.assertFalse(self.g.denetle(self._sahte())["guncel"])
        self.assertTrue(self.g.denetle(self._sahte(surum="2000.01.01"))["guncel"])

    def test_kur_yedekler_ve_geri_alir(self):
        surum = self.g.indir_ve_kur(self._sahte(), proje=self.kurulu)
        self.assertEqual(surum, "2099.01.01")
        self.assertIn("2099.01.01", (self.kurulu / "puantaj" / "__init__.py").read_text(encoding="utf-8"))
        self.assertTrue((self.kurulu / "puantaj" / "sunucu.py").is_file())
        y = self.g.yedekler(self.kurulu)
        self.assertEqual(len(y), 1)
        self.assertNotIn("2099", y[0]["surum"])
        self.g.geri_al(self.kurulu)
        self.assertNotIn("2099.01.01", (self.kurulu / "puantaj" / "__init__.py").read_text(encoding="utf-8"))
        self.assertEqual([x["surum"] for x in self.g.yedekler(self.kurulu)], ["2099.01.01"])  # geri alınan da yedekte

    def test_bozuk_ya_da_degistirilmis_dosya_kurulmaz(self):
        eski = (self.kurulu / "puantaj" / "__init__.py").read_text(encoding="utf-8")
        with self.assertRaises(self.g.GuncellemeHatasi):
            self.g.indir_ve_kur(self._sahte(sha="0" * 64), proje=self.kurulu)
        import io, zipfile
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("../kotu.py", "x")
        with self.assertRaises(self.g.GuncellemeHatasi):
            self.g.indir_ve_kur(self._sahte(zip_veri=b.getvalue()), proje=self.kurulu)
        self.assertEqual((self.kurulu / "puantaj" / "__init__.py").read_text(encoding="utf-8"), eski)
        self.assertFalse((self.tmp / "kotu.py").exists())
        self.assertEqual(self.g.yedekler(self.kurulu), [])

    def test_gelistirme_klasorunde_kurulmaz(self):
        (self.kurulu / ".git").mkdir()
        with self.assertRaises(self.g.GuncellemeHatasi):
            self.g.indir_ve_kur(self._sahte(), proje=self.kurulu)

    def test_paket_gereksizleri_icermez(self):
        import io, zipfile
        adlar = zipfile.ZipFile(io.BytesIO(self.zip)).namelist()
        self.assertTrue(all(a.startswith("puantaj/") for a in adlar))
        self.assertFalse(any("__pycache__" in a or a.endswith(("web.py", "arayuz.py")) for a in adlar))


if __name__ == "__main__":
    unittest.main()
