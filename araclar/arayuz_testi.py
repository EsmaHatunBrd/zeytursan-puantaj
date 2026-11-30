"""Arayüzü otomatik kullanarak uçtan uca dener ve ekran görüntüleri alır.

  python araclar/arayuz_testi.py <ekran görüntüsü klasörü>
"""
import shutil
import sys
import tempfile
import time
from pathlib import Path

from PIL import ImageGrab

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE))

from puantaj import arayuz, ayarlar as ay  # noqa: E402

cikti = Path(sys.argv[1] if len(sys.argv) > 1 else PROJE / "ekran_goruntuleri")
cikti.mkdir(parents=True, exist_ok=True)
mesajlar = []
arayuz.messagebox.askyesno = lambda *a, **k: (mesajlar.append(("soru", a[1] if len(a) > 1 else "")), True)[1]
for tur in ("showinfo", "showwarning", "showerror"):
    setattr(arayuz.messagebox, tur, lambda *a, t=tur, **k: mesajlar.append((t, a[1] if len(a) > 1 else "")))

gecici = Path(tempfile.mkdtemp()) / "Puantaj_Ayarlar.xlsx"
shutil.copy(PROJE / "test_verisi" / "Puantaj_Ayarlar.xlsx", gecici)

app = arayuz.Uygulama(gecici)
app.attributes("-topmost", True)
app.geometry("1180x760+40+40")


def bekle():
    for _ in range(20):  # sekme geçişi gecikmeli çizilir
        app.update()
        time.sleep(0.05)


def foto(ad):
    bekle()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height())).save(cikti / f"{ad}.png")


def kontrol(kosul, mesaj):
    print(("TAMAM  " if kosul else "HATA   ") + mesaj)
    if not kosul:
        global hata
        hata = True


hata = False
bekle()
app.tarih.delete(0, "end"); app.tarih.insert(0, "26.10.2026")
app.saat.delete(0, "end"); app.saat.insert(0, "10:00")
app.kontrol()
foto("1-rapor-oncesi")

app.rapor()
kontrol(app.son_rapor is not None and app.son_rapor.exists(), f"rapor üretildi: {app.son_rapor}")
kontrol("Devamsız: 4" in app.ozet.cget("text"), "ilk özet: " + app.ozet.cget("text"))
foto("2-rapor-sonrasi")

# Günlük düzeltme ekle: Hülya Erdem kart okutmadı, 08:30'da geldi
app.sekmeler.set("Günlük Düzeltmeler")
e = app.editorler["Günlük Düzeltmeler"]
e.temizle()
e.alanlar["Ad Soyad"].insert(0, "Hülya Erdem")
e.alanlar["İşlem"].set("MEVCUT")
e.alanlar["Değer"].insert(0, "08:30")
e.alanlar["Açıklama"].insert(0, "Kart okutmadı")
e.ekle_guncelle()
kontrol(app.kaydedilmedi, "kaydedilmemiş değişiklik işareti göründü")
foto("3-gunluk-duzeltme")

# Hatalı giriş uyarısı
e.temizle()
e.alanlar["Ad Soyad"].insert(0, "Deneme Kişi")
e.alanlar["İşlem"].set("VARDİYA")
e.alanlar["Değer"].insert(0, "sabah")
onceki = len(mesajlar)
e.ekle_guncelle()
kontrol(len(mesajlar) > onceki and mesajlar[-1][0] == "showwarning", "hatalı vardiya uyarısı: " + str(mesajlar[-1][1]))
e.temizle()

kontrol(app.kaydet(), "ayarlar kaydedildi")
kayitlar = ay.yukle(gecici).duzeltmeler
kontrol(any(d["ad"] == "Hülya Erdem" and d["islem"] == "MEVCUT" for d in kayitlar), "düzeltme dosyaya yazıldı")

app.sekmeler.set("Rapor Üret")
app.rapor()  # rapor zaten var -> üzerine yazma sorusu (otomatik Evet)
kontrol(any("zaten var" in str(m[1]) for m in mesajlar if m[0] == "soru"), "üzerine yazma onayı soruldu")
kontrol("Devamsız: 3" in app.ozet.cget("text"), "düzeltme sonrası özet: " + app.ozet.cget("text"))
foto("4-duzeltme-sonrasi-rapor")

app.sekmeler.set("İstisnalar")
foto("5-istisnalar")
app.sekmeler.set("Ayarlar")
foto("6-ayarlar")

# Bulunamayan tarih -> anlaşılır hata, rapor üretilmez
app.sekmeler.set("Rapor Üret")
app.tarih.delete(0, "end"); app.tarih.insert(0, "02.11.2026")
app.rapor()
kontrol(mesajlar[-1][0] == "showerror" and "KASIM PUANTAJ" in mesajlar[-1][1], "eksik ay klasörü hatası gösterildi")
foto("7-eksik-klasor")

app.destroy()
print("Ekran görüntüleri:", cikti)
sys.exit(1 if hata else 0)
