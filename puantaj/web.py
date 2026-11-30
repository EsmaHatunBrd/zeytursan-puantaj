"""Tarayıcıda açılan arayüz. Başlatma: Puantaj.pyw (veya: python -m streamlit run puantaj/web.py)."""
import os
import sys
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from puantaj import ayarlar as ay  # noqa: E402
from puantaj import uygulama  # noqa: E402
from puantaj.calistir import bilinen_adlar, cikti_klasoru, kaynak_durumu, rapor_uret  # noqa: E402
from puantaj.metin import dk_metin, norm, tarih_oku  # noqa: E402
from puantaj.motor import HENUZ  # noqa: E402
from puantaj.okuyucular import EksikDosya  # noqa: E402

KPI_RENKLERI = ["#6FA8DC", "#A79BD1", "#93C47D", "#D97C6B"]
ISTISNA_SEKMELERI = ["Vardiya İstisnaları", "İzin-Rapor Kayıtları", "Lise Stajyerleri",
                     "Sabit Departman", "Ek Mevsimlik", "Departman Gruplama"]

st.set_page_config(page_title="Zeytursan Puantaj", page_icon="📋", layout="wide")
st.html("""<style>
.block-container {padding-top: 2rem; max-width: 1400px;}
.kpi {border-radius: 14px; padding: 18px 22px; color: #fff; height: 100%; min-height: 124px;}
.kpi .deger {font-size: 2.6rem; font-weight: 700; line-height: 1.1;}
.kpi .etiket {font-size: .8rem; font-weight: 700; letter-spacing: .06em; opacity: .95;}
.kpi .alt {font-size: .8rem; opacity: .9; margin-top: 2px;}
</style>""")


# ----------------------------------------------------------------- yardımcılar
def ayarlar_yolu():
    yol = os.environ.get("PUANTAJ_AYARLAR") or uygulama.ayar_oku().get("ayarlar_yolu")
    return Path(yol) if yol and Path(yol).exists() else None


@st.cache_data(ttl=120, show_spinner=False)
def _adlar(yol: str, gun: date, _surum: int):
    return bilinen_adlar(ay.yukle(yol), gun)


@st.cache_data(ttl=60, show_spinner=False)
def _kaynaklar(yol: str, gun: date, _surum: int):
    try:
        return kaynak_durumu(ay.yukle(yol), gun)
    except Exception as e:
        return [("Kontrol", False, str(e))]


def surum():
    return st.session_state.setdefault("surum", 0)


def surum_artir():
    st.session_state["surum"] = surum() + 1


def df_yap(sekme, satirlar):
    sutunlar = ay.SEKMELER[sekme]
    df = pd.DataFrame(satirlar, columns=sutunlar)
    for s in sutunlar:
        if s in ay.TARIH_SUTUNLARI:
            df[s] = pd.to_datetime(pd.Series([tarih_oku(v) for v in df[s]], dtype=object), errors="coerce")
        else:
            df[s] = df[s].astype("string")
    return df


def satirlar_yap(df):
    satirlar = []
    for _, r in df.iterrows():
        satir = []
        for v in r.tolist():
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                satir.append("")
            elif hasattr(v, "strftime"):
                satir.append(v.strftime("%d.%m.%Y"))
            else:
                satir.append(str(v).strip())
        if any(satir):
            satirlar.append(satir)
    return satirlar


def sutun_ayari(sekme):
    c = st.column_config
    ayar = {}
    for s in ay.SEKMELER[sekme]:
        if s in ay.TARIH_SUTUNLARI:
            ayar[s] = c.DateColumn(s, format="DD.MM.YYYY", width="small")
        elif s == "Durum":
            ayar[s] = c.SelectboxColumn(s, options=ay.IZIN_KATEGORILERI, width="medium")
        elif s == "İşlem":
            ayar[s] = c.SelectboxColumn(s, options=ay.DUZELTME_ISLEMLERI, width="small")
        elif s == "Vardiya":
            ayar[s] = c.TextColumn(s, help="örn. 08:00-16:00, 16:00-00:00", width="small")
        elif s == "Değer":
            ayar[s] = c.TextColumn(s, width="medium", help="MEVCUT: giriş saati (boşsa vardiya başı) · "
                                                           "İZİN: izin kategorisi · VARDİYA: örn. 16:00-00:00")
        elif s in ("Açıklama", "Not"):
            ayar[s] = c.TextColumn(s, width="large")
        else:
            ayar[s] = c.TextColumn(s, width="medium")
    return ayar


def kaydet(yol, veriler, sekme, satirlar):
    veriler[sekme] = satirlar
    try:
        ay.satirlari_kaydet(yol, veriler)
    except PermissionError as e:
        st.error(str(e))
        return
    surum_artir()
    st.session_state["bildirim"] = f"{sekme} kaydedildi."
    st.rerun()


def tablo_editoru(yol, veriler, sekme, adlar=None):
    """Bir ayarlar sekmesini düzenlenebilir tablo olarak gösterir; Kaydet ile dosyaya yazar."""
    sutunlar = ay.SEKMELER[sekme]
    satirlar = veriler.get(sekme, [])
    st.caption(ay.ACIKLAMA_SATIRLARI.get(sekme, ""))

    gizli, gorunen = [], satirlar
    tarih_sut = "Bitiş" if "Bitiş" in sutunlar else ("Tarih" if "Tarih" in sutunlar else None)
    if tarih_sut:
        i = sutunlar.index(tarih_sut)
        gecmis = [s for s in satirlar if tarih_oku(s[i]) and tarih_oku(s[i]) < date.today()]
        if gecmis and st.toggle(f"Geçmiş tarihli {len(gecmis)} kaydı gizle", value=True, key=f"gizle-{sekme}",
                                help="Gizlenen kayıtlar dosyada kalır ama artık hesaplamaya alınmaz."):
            gizli, gorunen = gecmis, [s for s in satirlar if s not in gecmis]

    duzenlenen = st.data_editor(df_yap(sekme, gorunen), column_config=sutun_ayari(sekme), num_rows="dynamic",
                                hide_index=True, width="stretch", key=f"editor-{sekme}-{surum()}")
    yeni = satirlar_yap(duzenlenen)
    degisti = yeni != gorunen
    hatalar = ay.dogrula(sekme, yeni)

    if adlar is not None and "Ad Soyad" in sutunlar:
        bilinen = {norm(a) for a in adlar}
        bilinmeyen = sorted({s[0] for s in yeni if s[0] and norm(s[0]) not in bilinen})
        if bilinmeyen and bilinen:
            st.warning("Personel listelerinde bulunamayan isimler (yazımı kontrol edin): " + ", ".join(bilinmeyen))

    for h in hatalar:
        st.error(h)
    sol, sag = st.columns([1, 5], vertical_alignment="center")
    if sol.button("💾 Kaydet", key=f"kaydet-{sekme}", type="primary", disabled=not degisti or bool(hatalar),
                  width="stretch"):
        kaydet(yol, veriler, sekme, gizli + yeni)
    if degisti:
        sag.markdown(":orange[● Kaydedilmemiş değişiklik var]")


def kpi_karti(etiket, deger, renk, alt=""):
    return (f'<div class="kpi" style="background:{renk}"><div class="deger">{deger}</div>'
            f'<div class="etiket">{etiket}</div><div class="alt">{alt}</div></div>')


# ----------------------------------------------------------------- ilk kurulum
yol = ayarlar_yolu()
if yol is None:
    st.title("📋 Zeytursan Günlük Puantaj")
    st.info("Henüz bir ayarlar dosyası seçilmedi. Ayarlar dosyası tüm istisnaları ve klasör yollarını tutar; "
            "ana NARSOFT- PUANTAJ klasöründe durması önerilir.")
    girilen = st.text_input("Puantaj_Ayarlar.xlsx dosyasının tam yolu",
                            value=str(Path.home() / "Desktop" / "NARSOFT- PUANTAJ" / "Puantaj_Ayarlar.xlsx"))
    c1, c2, _ = st.columns([1, 1, 3])
    if c1.button("Bu dosyayı kullan", type="primary"):
        if Path(girilen).exists():
            uygulama.ayar_yaz(ayarlar_yolu=girilen)
            st.rerun()
        st.error("Bu konumda dosya yok.")
    if c2.button("Bu konumda yeni oluştur"):
        if Path(girilen).exists():
            st.error("Bu konumda zaten bir dosya var; üzerine yazılmadı. 'Bu dosyayı kullan' seçeneğini kullanın.")
        else:
            ay.sablon_olustur(girilen)
            uygulama.ayar_yaz(ayarlar_yolu=girilen)
            st.rerun()
    st.stop()

veriler = ay.satirlari_oku(yol)
if "bildirim" in st.session_state:
    st.toast(st.session_state.pop("bildirim"), icon="✅")

st.title("📋 Zeytursan Günlük Puantaj")
sekme_rapor, sekme_duzeltme, sekme_istisna, sekme_ayar = st.tabs(
    ["📊 Rapor", "✏️ Günlük Düzeltmeler", "📌 İstisnalar", "⚙️ Ayarlar"])

# ----------------------------------------------------------------- Rapor
with sekme_rapor:
    c1, c2, c3 = st.columns([1, 1, 3], vertical_alignment="bottom")
    gun = c1.date_input("Rapor tarihi", value=date.today(), format="DD.MM.YYYY", key="gun")
    saat = c2.time_input("Rapor saati", value=datetime.now().time().replace(second=0, microsecond=0),
                         step=300, key="saat", help="Bu saatte vardiyası başlamamış olanlar devamsız sayılmaz.")
    if c3.button("🔄 Dosyaları yeniden kontrol et"):
        _kaynaklar.clear()

    durumlar = _kaynaklar(str(yol), gun, surum())
    for kol, (etiket, var, ayrinti) in zip(st.columns(len(durumlar)), durumlar):
        with kol.container(border=True, height="stretch"):
            st.markdown(f"{'✅' if var else '❌'} **{etiket}**")
            # hata kartında yol ve sütun listesi gösterilmez (tamamı ? ipucunda ve rapor hatasında)
            kisa = ayrinti if var else ayrinti.split(" klasöründe ", 1)[-1].split(" (")[0]
            st.caption(kisa, help=ayrinti if kisa != ayrinti else None)

    an = datetime.combine(gun, saat)
    olustur = st.button("Raporu Oluştur", type="primary", icon="▶️")
    if st.session_state.get("uzerine_sor") == gun:
        with st.container(border=True):
            st.warning(f"{gun:%d.%m.%Y} tarihli rapor zaten var. Üzerine yazılırsa eski rapor yeni verilerle "
                       "değiştirilir.")
            e1, e2, _ = st.columns([1, 1, 4])
            if e1.button("Üzerine yaz", type="primary"):
                st.session_state["uzerine_sor"] = None
                st.session_state["uzerine_onay"] = True
                olustur = True
            if e2.button("Vazgeç"):
                st.session_state["uzerine_sor"] = None
                st.rerun()

    if olustur:
        try:
            with st.spinner("Rapor hazırlanıyor..."):
                sonuc, rapor_yolu = rapor_uret(yol, gun, an, uzerine_yaz=st.session_state.pop("uzerine_onay", False))
            st.session_state.update(sonuc=sonuc, rapor_yolu=rapor_yolu, bildirim="Rapor oluşturuldu.")
            st.rerun()  # üzerine yazma uyarısı kutusu ekranda kalmasın
        except FileExistsError:
            st.session_state["uzerine_sor"] = gun
            st.rerun()
        except (EksikDosya, PermissionError) as e:
            st.session_state.pop("sonuc", None)
            st.error(f"**Rapor üretilmedi.** {e}")

    sonuc = st.session_state.get("sonuc")
    if sonuc is not None and sonuc.gun == gun:
        rapor_yolu = st.session_state["rapor_yolu"]
        st.divider()
        st.subheader(f"{sonuc.gun:%d.%m.%Y} özeti")
        henuz = sum(k.durum == HENUZ for k in sonuc.kisiler)
        kartlar = [
            ("TOPLAM PERSONEL", sonuc.toplam, f"Kadrolu {sonuc.kadrolu} · Mevsimlik {sonuc.mevsimlik}"),
            ("MEVSİMLİK PERSONEL", sonuc.mevsimlik, ""),
            ("BUGÜN İÇERİDE", sonuc.iceride, ""),
            ("DEVAMSIZLIK", len(sonuc.devamsizlar), f"{henuz} kişinin vardiyası başlamadı" if henuz else ""),
        ]
        for kol, (etiket, deger, alt), renk in zip(st.columns(4), kartlar, KPI_RENKLERI):
            kol.html(kpi_karti(etiket, deger, renk, alt))

        b1, b2, b3, _ = st.columns([1, 1, 1, 3])
        if b1.button("📂 Raporu Excel'de aç", width="stretch"):
            os.startfile(rapor_yolu)
        if b2.button("📁 Rapor klasörünü aç", width="stretch"):
            os.startfile(rapor_yolu.parent)
        b3.download_button("⬇️ İndir", data=rapor_yolu.read_bytes(), file_name=rapor_yolu.name, width="stretch")
        st.caption(f"Kaydedildi: {rapor_yolu}")

        tablolar = st.tabs([f"Devamsızlar ({len(sonuc.devamsizlar)})", f"Geç girişler ({len(sonuc.gec_girenler)})",
                            f"İzinli / raporlu ({len(sonuc.izinliler)})", f"Tüm liste ({len(sonuc.kisiler)})",
                            f"Notlar ({len(sonuc.notlar)})"])
        with tablolar[0]:
            st.dataframe(pd.DataFrame([(k.ad, k.departman, k.vardiya_etiketi) for k in sonuc.devamsizlar],
                                      columns=["Ad Soyad", "Departman", "Vardiya"]), hide_index=True, width="stretch")
        with tablolar[1]:
            st.dataframe(pd.DataFrame([(k.ad, k.departman, dk_metin(k.giris), k.vardiya_etiketi, k.gecikme)
                                       for k in sonuc.gec_girenler],
                                      columns=["Ad Soyad", "Departman", "Giriş", "Vardiya", "Gecikme (dk)"]),
                         hide_index=True, width="stretch")
        with tablolar[2]:
            st.dataframe(pd.DataFrame([(k.ad, k.departman, k.izin, k.aciklama) for k in sonuc.izinliler],
                                      columns=["Ad Soyad", "Departman", "Durum", "Açıklama"]),
                         hide_index=True, width="stretch")
        with tablolar[3]:
            st.dataframe(pd.DataFrame([(k.ad, k.departman, dk_metin(k.giris), dk_metin(k.cikis), k.durum,
                                        k.vardiya_etiketi) for k in sonuc.kisiler],
                                      columns=["Ad Soyad", "Departman", "Giriş", "Çıkış", "Durum", "Vardiya"]),
                         hide_index=True, width="stretch", height=500)
        with tablolar[4]:
            st.markdown("\n".join(f"- {n}" for n in sonuc.notlar))

# ----------------------------------------------------------------- Düzeltmeler
with sekme_duzeltme:
    st.markdown("Narsoft'taki kaydı **yalnızca o gün için** düzeltmek gerektiğinde kullanın: kart okutmadan "
                "içeride olan, o gün izinli olan, o gün başka vardiyaya gelen veya işten ayrılan personel.")
    tablo_editoru(yol, veriler, "Günlük Düzeltmeler", _adlar(str(yol), date.today(), surum()))

# ----------------------------------------------------------------- İstisnalar
with sekme_istisna:
    secim = st.segmented_control("Tablo", ISTISNA_SEKMELERI, default=ISTISNA_SEKMELERI[0],
                                 label_visibility="collapsed", key="istisna_secim") or ISTISNA_SEKMELERI[0]
    tablo_editoru(yol, veriler, secim,
                  _adlar(str(yol), date.today(), surum()) if secim != "Departman Gruplama" else None)

# ----------------------------------------------------------------- Ayarlar
with sekme_ayar:
    sol, sag = st.columns(2, gap="large")
    with sol:
        st.subheader("Klasörler ve varsayılanlar")
        genel = {s[0]: s for s in veriler.get("Genel", [])}
        with st.form("genel"):
            yeni_degerler = {}
            for anahtar, deger, aciklama in ay.GENEL_VARSAYILAN:
                mevcut = genel.get(anahtar, [anahtar, "", aciklama])[1]
                yeni_degerler[anahtar] = st.text_input(anahtar, value=str(mevcut or ""), help=aciklama)
            if st.form_submit_button("💾 Kaydet", type="primary"):
                hatalar = [f"'{k}' sayı olmalı." for k, v in yeni_degerler.items()
                           if ("Sayısı" in k or "Eşiği" in k) and v and not v.isdigit()]
                if yeni_degerler["Ana Klasör"] and not Path(yeni_degerler["Ana Klasör"]).is_dir():
                    hatalar.append("Ana Klasör bulunamadı.")
                for h in hatalar:
                    st.error(h)
                if not hatalar:
                    kaydet(yol, veriler, "Genel", [[k, v, a] for (k, _, a), v in
                                                   zip(ay.GENEL_VARSAYILAN, yeni_degerler.values())])
        st.caption(f"Ayarlar dosyası: `{yol}`")
        if st.button("Ayarlar dosyasını Excel'de aç"):
            os.startfile(yol)

    with sag:
        st.subheader("Otomatik çalışma")
        var = uygulama.gorev_var_mi()
        st.markdown(("✅ Görev kurulu, rapor her gün otomatik üretiliyor." if var
                     else "⚪ Otomatik görev kurulu değil."))
        kayitli = uygulama.ayar_oku().get("gorev_saati", "09:30")
        gorev_saati = st.time_input("Her gün şu saatte çalıştır", value=time.fromisoformat(kayitli), step=300)
        g1, g2 = st.columns(2)
        if g1.button("Görevi kur / güncelle", type="primary", width="stretch"):
            ok, mesaj = uygulama.gorev_kur(gorev_saati.strftime("%H:%M"), yol)
            (st.success if ok else st.error)(f"Görev her gün {gorev_saati:%H:%M}'de çalışacak." if ok else mesaj)
        if g2.button("Görevi kaldır", width="stretch", disabled=not var):
            ok, mesaj = uygulama.gorev_kaldir()
            (st.success if ok else st.error)("Görev kaldırıldı." if ok else mesaj)
        st.caption("Bilgisayar o saatte açık ve kullanıcı oturumu açık olmalıdır. Aynı tarihli rapor varsa "
                   "otomatik görev üzerine yazmaz.")
        satirlar = uygulama.son_gunluk_satirlari()
        if satirlar:
            st.markdown("**Son otomatik çalışmalar**")
            st.code("\n".join(satirlar), language=None)
