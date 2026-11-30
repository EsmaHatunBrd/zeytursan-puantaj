"""Masaüstü arayüzü: rapor üretme, günlük düzeltmeler, istisnalar ve ayarlar."""
import json
import os
import subprocess
import sys
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from . import ayarlar as ay
from .calistir import bilinen_adlar, cikti_klasoru, kaynak_durumu, ozet_metni, rapor_uret
from .metin import norm, tarih_oku, vardiya_ayristir
from .okuyucular import EksikDosya

UYGULAMA_KLASORU = Path(os.environ.get("APPDATA", Path.home())) / "ZeytursanPuantaj"
UYGULAMA_AYARI = UYGULAMA_KLASORU / "uygulama.json"
GOREV_ADI = "Zeytursan Puantaj Raporu"
VARDIYA_ONERILERI = ["08:00-16:00", "16:00-00:00", "00:00-08:00", "08:00-18:00", "09:00-17:00"]
GRI, YESIL, KIRMIZI = "#8a8a8a", "#2e7d32", "#c62828"

ISTISNA_SEKMELERI = ["Vardiya İstisnaları", "İzin-Rapor Kayıtları", "Lise Stajyerleri",
                     "Sabit Departman", "Ek Mevsimlik", "Departman Gruplama"]


def uygulama_ayari_oku() -> dict:
    try:
        return json.loads(UYGULAMA_AYARI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def uygulama_ayari_yaz(veri: dict):
    UYGULAMA_KLASORU.mkdir(parents=True, exist_ok=True)
    UYGULAMA_AYARI.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")


def dosya_ac(yol):
    os.startfile(str(yol))  # Windows


class AdKutusu(ttk.Combobox):
    """Yazdıkça listeyi süzen isim kutusu (Türkçe karakter toleranslı)."""

    def __init__(self, master, adlar_fn, **kw):
        super().__init__(master, **kw)
        self._adlar_fn = adlar_fn
        self.bind("<KeyRelease>", self._suz)
        self.configure(postcommand=lambda: self._suz(None))

    def _suz(self, olay):
        if olay is not None and olay.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
            return
        aranan = norm(self.get())
        self["values"] = [a for a in self._adlar_fn() if aranan in norm(a)][:200]


class TabloEditoru(ctk.CTkFrame):
    """Bir ayarlar sekmesini liste + form olarak düzenler."""

    def __init__(self, master, sekme, satirlar, degisti, adlar_fn, secenekler=None, oneriler=None, bagimli=None,
                 varsayilanlar=None, zorunlu=("Ad Soyad",)):
        """secenekler: listeden seçilen sütunlar; oneriler: önerili ama serbest yazılabilen sütunlar;
        bagimli: {hedef: (kaynak, {kaynak değeri: öneriler})} kaynak seçildikçe hedefin önerileri değişir."""
        super().__init__(master, fg_color="transparent")
        self.sekme, self.sutunlar = sekme, ay.SEKMELER[sekme]
        self.degisti, self.secenekler, self.oneriler = degisti, secenekler or {}, oneriler or {}
        self.bagimli, self.varsayilanlar, self.zorunlu = bagimli or {}, varsayilanlar or {}, zorunlu
        self.satirlar = [list(s) for s in satirlar]

        ctk.CTkLabel(self, text=ay.ACIKLAMA_SATIRLARI.get(sekme, ""), text_color=GRI, anchor="w",
                     wraplength=900, justify="left").pack(fill="x", pady=(0, 6))

        liste = ctk.CTkFrame(self, fg_color="transparent")
        liste.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(liste, columns=self.sutunlar, show="headings", height=12, selectmode="browse")
        for s in self.sutunlar:
            self.tree.heading(s, text=s)
            self.tree.column(s, width=260 if s in ("Açıklama", "Değer", "Not") else 150, anchor="w")
        self.tree.tag_configure("gecmis", foreground=GRI)
        kaydirma = ttk.Scrollbar(liste, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=kaydirma.set)
        self.tree.pack(side="left", fill="both", expand=True)
        kaydirma.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._secildi)

        form = ctk.CTkFrame(self)
        form.pack(fill="x", pady=8)
        self.alanlar = {}
        for i, s in enumerate(self.sutunlar):
            ctk.CTkLabel(form, text=s).grid(row=0, column=i, padx=4, pady=(6, 0), sticky="w")
            if s == "Ad Soyad":
                w = AdKutusu(form, adlar_fn, width=24)
            elif s in self.secenekler:
                w = ttk.Combobox(form, values=self.secenekler[s], width=22, state="readonly")
            elif s in self.oneriler or s in self.bagimli:
                w = ttk.Combobox(form, values=self.oneriler.get(s, []), width=22)
            else:
                w = ttk.Entry(form, width=36 if s in ("Açıklama", "Değer", "Not") else 16)
            w.grid(row=1, column=i, padx=4, pady=(0, 8), sticky="we")
            self.alanlar[s] = w
        for hedef, (kaynak, harita) in self.bagimli.items():
            self.alanlar[kaynak].bind("<<ComboboxSelected>>",
                                      lambda _e, h=hedef, k=kaynak, m=harita: self.alanlar[h].configure(
                                          values=m.get(self.alanlar[k].get(), [])))

        butonlar = ctk.CTkFrame(self, fg_color="transparent")
        butonlar.pack(fill="x")
        ctk.CTkButton(butonlar, text="Yeni", width=90, command=self.temizle).pack(side="left", padx=(0, 6))
        ctk.CTkButton(butonlar, text="Ekle / Güncelle", width=130, command=self.ekle_guncelle).pack(side="left", padx=6)
        ctk.CTkButton(butonlar, text="Sil", width=90, fg_color=KIRMIZI, hover_color="#8e1c1c",
                      command=self.sil).pack(side="left", padx=6)
        self.yenile()
        self.temizle()

    # --- liste ---
    def _gecmis_mi(self, satir):
        bugun = date.today()
        for sut in ("Bitiş", "Tarih"):
            if sut in self.sutunlar:
                t = tarih_oku(satir[self.sutunlar.index(sut)])
                if t and t < bugun:
                    return True
        return False

    def yenile(self):
        self.tree.delete(*self.tree.get_children())
        for i, satir in enumerate(self.satirlar):
            self.tree.insert("", "end", iid=str(i), values=satir, tags=("gecmis",) if self._gecmis_mi(satir) else ())

    def _secildi(self, _olay):
        sec = self.tree.selection()
        if not sec:
            return
        for s, v in zip(self.sutunlar, self.satirlar[int(sec[0])]):
            self._yaz(s, v)

    # --- form ---
    def _yaz(self, sutun, deger):
        w = self.alanlar[sutun]
        if isinstance(w, ttk.Combobox) and str(w.cget("state")) == "readonly":
            w.set(deger)
        else:
            w.delete(0, "end")
            w.insert(0, deger)

    def temizle(self):
        self.tree.selection_remove(*self.tree.selection())
        for s in self.sutunlar:
            self._yaz(s, self.varsayilanlar.get(s, lambda: "")())

    def _formu_oku(self):
        satir = [self.alanlar[s].get().strip() for s in self.sutunlar]
        d = dict(zip(self.sutunlar, satir))
        for s in self.zorunlu:
            if s in d and not d[s]:
                raise ValueError(f"'{s}' boş bırakılamaz.")
        for s in ay.TARIH_SUTUNLARI & set(self.sutunlar):
            if d[s] and not tarih_oku(d[s]):
                raise ValueError(f"'{s}' GG.AA.YYYY biçiminde olmalı (örn. 26.10.2026).")
        if d.get("Başlangıç") and d.get("Bitiş") and tarih_oku(d["Başlangıç"]) > tarih_oku(d["Bitiş"]):
            raise ValueError("Başlangıç tarihi Bitiş tarihinden sonra olamaz.")
        if "Vardiya" in d and d["Vardiya"] and not vardiya_ayristir(d["Vardiya"]):
            raise ValueError("Vardiya örn. 16:00-00:00 biçiminde olmalı.")
        if self.sekme == "Günlük Düzeltmeler":
            islem = norm(d["İşlem"])
            if islem == "VARDIYA" and not vardiya_ayristir(d["Değer"]):
                raise ValueError("VARDİYA işleminde Değer örn. 16:00-00:00 olmalı.")
            if islem == "IZIN" and d["Değer"] not in ay.IZIN_KATEGORILERI:
                raise ValueError("İZİN işleminde Değer bir izin kategorisi olmalı.")
        # tarihleri tek biçime getir
        for s in ay.TARIH_SUTUNLARI & set(self.sutunlar):
            if d[s]:
                satir[self.sutunlar.index(s)] = tarih_oku(d[s]).strftime("%d.%m.%Y")
        return satir

    def ekle_guncelle(self):
        try:
            satir = self._formu_oku()
        except ValueError as e:
            messagebox.showwarning("Eksik / hatalı bilgi", str(e), parent=self)
            return
        sec = self.tree.selection()
        if sec:
            self.satirlar[int(sec[0])] = satir
        else:
            self.satirlar.append(satir)
        self.yenile()
        self.temizle()
        self.degisti()

    def sil(self):
        sec = self.tree.selection()
        if not sec:
            return
        satir = self.satirlar[int(sec[0])]
        if messagebox.askyesno("Sil", f"Bu satır silinsin mi?\n\n{' | '.join(v for v in satir if v)}", parent=self):
            del self.satirlar[int(sec[0])]
            self.yenile()
            self.temizle()
            self.degisti()


class Uygulama(ctk.CTk):
    def __init__(self, ayarlar_yolu=None):
        super().__init__()
        ctk.set_appearance_mode("light")
        self.title("Zeytursan Günlük Puantaj")
        self.geometry("1180x760")
        self.minsize(980, 640)
        ttk.Style(self).configure("Treeview", rowheight=24, font=("Arial", 10))
        ttk.Style(self).configure("Treeview.Heading", font=("Arial", 10, "bold"))

        self.hazir = False
        self.yol = Path(ayarlar_yolu) if ayarlar_yolu else self._ayarlar_dosyasi_sec()
        if self.yol is None:
            self.destroy()
            return
        self.hazir = True
        self.kaydedilmedi = False
        self._adlar = None
        self.son_rapor = None
        self.protocol("WM_DELETE_WINDOW", self._kapat)
        self._kur()

    # --- ayarlar dosyası ---
    def _ayarlar_dosyasi_sec(self):
        kayitli = uygulama_ayari_oku().get("ayarlar_yolu")
        if kayitli and Path(kayitli).exists():
            return Path(kayitli)
        if messagebox.askyesno("Ayarlar dosyası",
                               "Puantaj_Ayarlar.xlsx dosyası seçilmemiş.\n\n"
                               "Evet: mevcut bir dosya seç\nHayır: yeni boş dosya oluştur"):
            yol = filedialog.askopenfilename(title="Puantaj_Ayarlar.xlsx seçin", filetypes=[("Excel", "*.xlsx")])
        else:
            yol = filedialog.asksaveasfilename(title="Yeni ayarlar dosyası", defaultextension=".xlsx",
                                               initialfile="Puantaj_Ayarlar.xlsx", filetypes=[("Excel", "*.xlsx")])
            if yol:
                ay.sablon_olustur(yol)
        if not yol:
            return None
        uygulama_ayari_yaz({**uygulama_ayari_oku(), "ayarlar_yolu": yol})
        return Path(yol)

    def _kur(self):
        self.veriler = ay.satirlari_oku(self.yol)
        self.editorler = {}

        ust = ctk.CTkFrame(self, fg_color="transparent")
        ust.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(ust, text="ZEYTURSAN GÜNLÜK PUANTAJ", font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        ctk.CTkButton(ust, text="Kaydet", width=100, command=self.kaydet).pack(side="right")
        ctk.CTkButton(ust, text="Ayarları Excel'de Aç", width=150, fg_color="gray40",
                      command=lambda: dosya_ac(self.yol)).pack(side="right", padx=8)
        self.durum_etiketi = ctk.CTkLabel(ust, text="", text_color=KIRMIZI)
        self.durum_etiketi.pack(side="right", padx=8)

        self.sekmeler = ctk.CTkTabview(self)
        self.sekmeler.pack(fill="both", expand=True, padx=16, pady=12)
        self._rapor_sekmesi(self.sekmeler.add("Rapor Üret"))
        self._duzeltme_sekmesi(self.sekmeler.add("Günlük Düzeltmeler"))
        self._istisna_sekmesi(self.sekmeler.add("İstisnalar"))
        self._ayar_sekmesi(self.sekmeler.add("Ayarlar"))

    def _ayarlar(self):
        return ay.yukle(self.yol)

    def adlar(self):
        if self._adlar is None:
            try:
                self._adlar = bilinen_adlar(self._ayarlar(), date.today())
            except Exception:
                self._adlar = []
        return self._adlar

    def degisti(self):
        self.kaydedilmedi = True
        self.durum_etiketi.configure(text="● Kaydedilmemiş değişiklik var")

    def kaydet(self):
        for sekme, editor in self.editorler.items():
            self.veriler[sekme] = editor.satirlar
        try:
            ay.satirlari_kaydet(self.yol, self.veriler)
        except PermissionError as e:
            messagebox.showerror("Kaydedilemedi", str(e))
            return False
        self.kaydedilmedi = False
        self.durum_etiketi.configure(text="")
        return True

    def _kapat(self):
        if self.kaydedilmedi:
            cevap = messagebox.askyesnocancel("Çıkış", "Kaydedilmemiş değişiklikler var. Kaydedilsin mi?")
            if cevap is None or (cevap and not self.kaydet()):
                return
        self.destroy()

    def _editor(self, master, sekme, **kw):
        e = TabloEditoru(master, sekme, self.veriler.get(sekme, []), self.degisti, self.adlar, **kw)
        self.editorler[sekme] = e
        return e

    # --- Rapor Üret ---
    def _rapor_sekmesi(self, s):
        ust = ctk.CTkFrame(s, fg_color="transparent")
        ust.pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(ust, text="Rapor tarihi").pack(side="left")
        self.tarih = ctk.CTkEntry(ust, width=110)
        self.tarih.pack(side="left", padx=(6, 16))
        ctk.CTkLabel(ust, text="Rapor saati").pack(side="left")
        self.saat = ctk.CTkEntry(ust, width=70)
        self.saat.pack(side="left", padx=(6, 16))
        ctk.CTkButton(ust, text="Şimdi", width=70, fg_color="gray40", command=self._simdi).pack(side="left")
        ctk.CTkButton(ust, text="Dosyaları Kontrol Et", width=160, command=self.kontrol).pack(side="left", padx=16)
        self._simdi()

        self.kaynak_cercevesi = ctk.CTkFrame(s)
        self.kaynak_cercevesi.pack(fill="x", pady=4)

        orta = ctk.CTkFrame(s, fg_color="transparent")
        orta.pack(fill="x", pady=10)
        ctk.CTkButton(orta, text="RAPORU OLUŞTUR", height=44, width=240,
                      font=ctk.CTkFont(size=15, weight="bold"), command=self.rapor).pack(side="left")
        self.ac_buton = ctk.CTkButton(orta, text="Raporu Aç", width=120, state="disabled",
                                      command=lambda: dosya_ac(self.son_rapor))
        self.ac_buton.pack(side="left", padx=12)
        ctk.CTkButton(orta, text="Rapor Klasörünü Aç", width=150, fg_color="gray40",
                      command=lambda: dosya_ac(cikti_klasoru(self._ayarlar()))).pack(side="left")

        self.ozet = ctk.CTkLabel(s, text="", font=ctk.CTkFont(size=14, weight="bold"), anchor="w")
        self.ozet.pack(fill="x", pady=(6, 2))
        self.notlar = ctk.CTkTextbox(s, wrap="word", font=ctk.CTkFont(family="Arial", size=12))
        self.notlar.pack(fill="both", expand=True)
        self.after(200, self.kontrol)

    def _simdi(self):
        simdi = datetime.now()
        self.tarih.delete(0, "end")
        self.tarih.insert(0, simdi.strftime("%d.%m.%Y"))
        self.saat.delete(0, "end")
        self.saat.insert(0, simdi.strftime("%H:%M"))

    def _gun_ve_an(self):
        gun = tarih_oku(self.tarih.get())
        try:
            saat = datetime.strptime(self.saat.get().strip(), "%H:%M").time()
        except ValueError:
            saat = None
        if gun is None or saat is None:
            raise ValueError("Tarih GG.AA.YYYY, saat SS:DD biçiminde olmalı.")
        return gun, datetime.combine(gun, saat)

    def kontrol(self):
        for w in self.kaynak_cercevesi.winfo_children():
            w.destroy()
        try:
            gun, _ = self._gun_ve_an()
            durumlar = kaynak_durumu(self._ayarlar(), gun)
        except Exception as e:
            durumlar = [("Kontrol", False, str(e))]
        for i, (etiket, var, ayrinti) in enumerate(durumlar):
            ctk.CTkLabel(self.kaynak_cercevesi, text="✔" if var else "✖", text_color=YESIL if var else KIRMIZI,
                         font=ctk.CTkFont(size=14, weight="bold")).grid(row=i, column=0, padx=(12, 6), pady=2)
            ctk.CTkLabel(self.kaynak_cercevesi, text=etiket, font=ctk.CTkFont(weight="bold"), anchor="w"
                         ).grid(row=i, column=1, sticky="w", padx=6)
            ctk.CTkLabel(self.kaynak_cercevesi, text=ayrinti, anchor="w", justify="left", wraplength=800
                         ).grid(row=i, column=2, sticky="w", padx=6)

    def rapor(self):
        if self.kaydedilmedi:
            if not messagebox.askyesno("Kaydet", "Kaydedilmemiş değişiklikler var. Kaydedip rapor üretilsin mi?"):
                return
            if not self.kaydet():
                return
        try:
            gun, an = self._gun_ve_an()
        except ValueError as e:
            messagebox.showwarning("Hatalı tarih/saat", str(e))
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            try:
                sonuc, yol = rapor_uret(self.yol, gun, an)
            except FileExistsError as e:
                if not messagebox.askyesno("Rapor zaten var",
                                           f"{Path(str(e)).name} zaten var.\n\n"
                                           "Üzerine yazılsın mı? (Eski rapor yeni verilerle değiştirilir.)"):
                    return
                sonuc, yol = rapor_uret(self.yol, gun, an, uzerine_yaz=True)
        except EksikDosya as e:
            messagebox.showerror("Rapor üretilmedi", str(e))
            self.kontrol()
            return
        except PermissionError as e:
            messagebox.showerror("Rapor üretilmedi", str(e))
            return
        except Exception as e:
            messagebox.showerror("Beklenmeyen hata", f"{type(e).__name__}: {e}")
            return
        finally:
            self.configure(cursor="")
        self.son_rapor = yol
        self.ac_buton.configure(state="normal")
        self.ozet.configure(text=ozet_metni(sonuc))
        self.notlar.delete("1.0", "end")
        self.notlar.insert("end", f"Rapor kaydedildi: {yol}\n\nNOTLAR\n" + "\n".join(f"• {n}" for n in sonuc.notlar))
        self.kontrol()

    # --- Günlük Düzeltmeler ---
    def _duzeltme_sekmesi(self, s):
        self._editor(
            s, "Günlük Düzeltmeler",
            secenekler={"İşlem": ay.DUZELTME_ISLEMLERI},
            bagimli={"Değer": ("İşlem", {"İZİN": ay.IZIN_KATEGORILERI, "VARDİYA": VARDIYA_ONERILERI,
                                         "MEVCUT": ["08:00", "16:00", "00:00"], "AYRILDI": []})},
            varsayilanlar={"Tarih": lambda: date.today().strftime("%d.%m.%Y")},
            zorunlu=("Tarih", "Ad Soyad", "İşlem"),
        ).pack(fill="both", expand=True)

    # --- İstisnalar ---
    def _istisna_sekmesi(self, s):
        alan = ctk.CTkFrame(s, fg_color="transparent")
        editorler = {
            "Vardiya İstisnaları": self._editor(alan, "Vardiya İstisnaları",
                                                oneriler={"Vardiya": VARDIYA_ONERILERI},
                                                zorunlu=("Ad Soyad", "Vardiya")),
            "İzin-Rapor Kayıtları": self._editor(alan, "İzin-Rapor Kayıtları",
                                                 secenekler={"Durum": ay.IZIN_KATEGORILERI},
                                                 zorunlu=("Ad Soyad", "Durum")),
            "Lise Stajyerleri": self._editor(alan, "Lise Stajyerleri", oneriler={"Vardiya": VARDIYA_ONERILERI}),
            "Sabit Departman": self._editor(alan, "Sabit Departman", oneriler={"Vardiya": VARDIYA_ONERILERI},
                                            zorunlu=("Ad Soyad", "Departman")),
            "Ek Mevsimlik": self._editor(alan, "Ek Mevsimlik"),
            "Departman Gruplama": self._editor(alan, "Departman Gruplama",
                                               zorunlu=("Ham Departman Adı", "Rapordaki Grup")),
        }

        def goster(ad):
            for e in editorler.values():
                e.pack_forget()
            editorler[ad].pack(fill="both", expand=True)

        secici = ctk.CTkSegmentedButton(s, values=ISTISNA_SEKMELERI, command=goster)
        secici.pack(fill="x", pady=(4, 8))
        alan.pack(fill="both", expand=True)
        secici.set(ISTISNA_SEKMELERI[0])
        goster(ISTISNA_SEKMELERI[0])

    # --- Ayarlar ---
    def _ayar_sekmesi(self, s):
        self._editor(s, "Genel", zorunlu=("Ayar",)).pack(fill="both", expand=True)

        alt = ctk.CTkFrame(s)
        alt.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(alt, text="Otomatik çalışma (her gün)", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=12, pady=8, sticky="w")
        self.gorev_saati = ctk.CTkEntry(alt, width=70)
        self.gorev_saati.insert(0, uygulama_ayari_oku().get("gorev_saati", "09:30"))
        self.gorev_saati.grid(row=0, column=1, padx=6)
        ctk.CTkButton(alt, text="Görevi Kur / Güncelle", command=self.gorev_kur).grid(row=0, column=2, padx=6)
        ctk.CTkButton(alt, text="Görevi Kaldır", fg_color="gray40", command=self.gorev_kaldir
                      ).grid(row=0, column=3, padx=6)
        ctk.CTkLabel(alt, text=f"Ayarlar dosyası: {self.yol}", text_color=GRI
                     ).grid(row=1, column=0, columnspan=3, padx=12, pady=(0, 8), sticky="w")
        ctk.CTkButton(alt, text="Başka Ayarlar Dosyası Seç", fg_color="gray40", command=self.dosya_degistir
                      ).grid(row=1, column=3, padx=6, pady=(0, 8))

    def _gorev_komutu(self):
        if getattr(sys, "frozen", False):  # paketlenmiş .exe
            return f'"{sys.executable}" --ayarlar "{self.yol}"'
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        baslatici = Path(__file__).resolve().parent.parent / "Puantaj.pyw"
        return f'"{pythonw}" "{baslatici}" --ayarlar "{self.yol}"'

    def gorev_kur(self):
        saat = self.gorev_saati.get().strip()
        try:
            datetime.strptime(saat, "%H:%M")
        except ValueError:
            messagebox.showwarning("Hatalı saat", "Saat SS:DD biçiminde olmalı (örn. 09:30).")
            return
        komut = ["schtasks", "/Create", "/F", "/TN", GOREV_ADI, "/SC", "DAILY", "/ST", saat,
                 "/TR", self._gorev_komutu()]
        sonuc = subprocess.run(komut, capture_output=True, text=True)
        if sonuc.returncode == 0:
            uygulama_ayari_yaz({**uygulama_ayari_oku(), "gorev_saati": saat})
            messagebox.showinfo("Otomatik çalışma", f"Rapor her gün {saat}'da otomatik üretilecek.\n"
                                                    f"Günlük kayıt: {UYGULAMA_KLASORU / 'calisma_gunlugu.txt'}")
        else:
            messagebox.showerror("Görev kurulamadı", sonuc.stderr or sonuc.stdout)

    def gorev_kaldir(self):
        sonuc = subprocess.run(["schtasks", "/Delete", "/F", "/TN", GOREV_ADI], capture_output=True, text=True)
        messagebox.showinfo("Otomatik çalışma", "Görev kaldırıldı." if sonuc.returncode == 0
                            else (sonuc.stderr or "Görev bulunamadı."))

    def dosya_degistir(self):
        yol = filedialog.askopenfilename(title="Puantaj_Ayarlar.xlsx seçin", filetypes=[("Excel", "*.xlsx")])
        if yol:
            uygulama_ayari_yaz({**uygulama_ayari_oku(), "ayarlar_yolu": yol})
            messagebox.showinfo("Ayarlar dosyası", "Değişikliğin geçerli olması için uygulamayı yeniden açın.")


def baslat(ayarlar_yolu=None):
    app = Uygulama(ayarlar_yolu)
    if app.hazir:
        app.mainloop()
