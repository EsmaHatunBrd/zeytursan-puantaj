"use strict";
// Zeytursan Puantaj arayüzü. Tüm hesaplama yerel Python sunucusunda (puantaj/sunucu.py) yapılır.

const D = { meta: null, bugun: null, simdi: null, adlar: [], sonuc: null, tarih: null, saat: null,
            kaynaklar: null, istisna: null, raporSekme: "devamsiz", arama: "", kirli: null };

// ------------------------------------------------------------------ yardımcılar
const $ = (s, k = document) => k.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const IKON = {
  tamam: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>',
  carpi: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  uyari: '<svg viewBox="0 0 24 24"><path d="M12 3l10 18H2L12 3zM12 10v5M12 18v.5"/></svg>',
  bilgi: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>',
  yenile: '<svg viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/></svg>',
  oynat: '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8V4z" fill="currentColor"/></svg>',
  excel: '<svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 8l6 8M15 8l-6 8"/></svg>',
  klasor: '<svg viewBox="0 0 24 24"><path d="M3 6h6l2 2h10v11H3z"/></svg>',
  indir: '<svg viewBox="0 0 24 24"><path d="M12 4v11M7 10l5 5 5-5M4 20h16"/></svg>',
  arti: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  cop: '<svg viewBox="0 0 24 24"><path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/></svg>',
  ara: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  kisiler: '<svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6.5 6.5 0 0 1 4 6"/></svg>',
  yaprak: '<svg viewBox="0 0 24 24"><path d="M5 19C5 10 11 4 20 4c0 9-6 15-15 15zM5 19l8-8"/></svg>',
  giris: '<svg viewBox="0 0 24 24"><path d="M10 17l5-5-5-5M15 12H3M14 4h5a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5"/></svg>',
  bos: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>',
  kapat: '<svg viewBox="0 0 24 24"><path d="M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0"/></svg>',
};

async function api(yol, govde) {
  const ayar = govde === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Puantaj": "1" }, body: JSON.stringify(govde) };
  let y;
  try { y = await fetch(yol, ayar); } catch (e) { throw { kod: 0, hata: "Uygulama sunucusuna ulaşılamadı. Puantaj uygulamasını yeniden başlatın." }; }
  const veri = await y.json().catch(() => ({}));
  if (!y.ok) throw { kod: y.status, ...veri };
  return veri;
}

function toast(metin, hata = false) {
  const t = document.createElement("div");
  t.className = "toast" + (hata ? " hata" : "");
  t.innerHTML = (hata ? IKON.uyari : IKON.tamam) + `<span>${esc(metin)}</span>`;
  $("#toastlar").append(t);
  setTimeout(() => t.remove(), hata ? 7000 : 3500);
}

function onayla(baslik, metin, evet = "Evet", tehlike = false) {
  return new Promise((coz) => {
    const p = document.createElement("div");
    p.className = "perde";
    p.innerHTML = `<div class="pencere" role="dialog" aria-modal="true"><h3>${esc(baslik)}</h3><div class="aciklama">${esc(metin)}</div>
      <div class="eylemler"><button class="btn btn-ikincil" data-c="0">Vazgeç</button>
      <button class="btn ${tehlike ? "btn-tehlike" : "btn-ana"}" data-c="1">${esc(evet)}</button></div></div>`;
    p.addEventListener("click", (e) => {
      const c = e.target.closest("[data-c]")?.dataset.c ?? (e.target === p ? "0" : null);
      if (c !== null) { p.remove(); coz(c === "1"); }
    });
    document.body.append(p);
    p.querySelector("[data-c='1']").focus();
  });
}

const trTarih = (iso) => (iso ? iso.split("-").reverse().join(".") : "");
const isoTarih = (tr) => { const m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(tr || ""); return m ? `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : ""; };
const uzunTarih = (iso) => new Date(iso + "T00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric", weekday: "long" });
const trNorm = (s) => String(s || "").toLocaleUpperCase("tr-TR").replace(/[İI]/g, "I").replace(/Ş/g, "S").replace(/Ğ/g, "G")
  .replace(/Ü/g, "U").replace(/Ö/g, "O").replace(/Ç/g, "C").replace(/\s+/g, " ").trim();

function kirliMi() { return D.kirli && JSON.stringify(D.kirli.satirlar) !== D.kirli.ilk; }

// ------------------------------------------------------------------ yönlendirme
const SAYFALAR = { rapor: raporSayfasi, pano: panoSayfasi, dosyalar: dosyalarSayfasi, notlar: notlarSayfasi, duzeltmeler: notlarSayfasi /* eski bağlantı */, istisnalar: istisnaSayfasi, kadro: kadroGruplariSayfasi, ayarlar: ayarSayfasi,
  cikislar: cikisSayfasi, sgk: sgkSayfasi };
let oncekiHash = location.hash;

async function git() {
  if (kirliMi() && location.hash !== oncekiHash) {
    if (!(await onayla("Kaydedilmemiş değişiklikler", "Tabloda kaydetmediğiniz değişiklikler var. Sayfadan çıkarsanız kaybolacak.", "Kaydetmeden çık", true))) {
      history.replaceState(null, "", oncekiHash);
      return;
    }
  }
  D.kirli = null;
  kaydetCubugu();
  oncekiHash = location.hash;
  const ad = (location.hash || "#rapor").slice(1);
  document.querySelectorAll(".menu a").forEach((a) => a.classList.toggle("aktif", a.dataset.sayfa === ad));
  (SAYFALAR[ad] || raporSayfasi)();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", git);
window.addEventListener("beforeunload", (e) => { if (kirliMi()) { e.preventDefault(); e.returnValue = ""; } });

// ------------------------------------------------------------------ başlangıç / kurulum
async function basla() {
  const b = await api("/api/baslangic");
  Object.assign(D, { meta: b.meta, bugun: b.bugun, simdi: b.simdi });
  D.tarih ??= b.bugun;
  D.saat ??= b.simdi;
  if (!b.ayarlar_yolu) return kurulum(b.oneri);
  $("#kurulum").hidden = true;
  $("#kabuk").hidden = false;
  adlariYukle();
  git();
}

function kurulum(oneri) {
  $("#kabuk").hidden = true;
  const k = $("#kurulum");
  k.hidden = false;
  k.className = "kurulum";
  k.innerHTML = `<div class="kart"><img src="logo-acik-zemin.png" alt="Zeytursan">
    <h1>Günlük Puantaj uygulamasına hoş geldiniz</h1>
    <p class="aciklama">Başlamak için ayarlar dosyasını seçin. Bu dosya tüm istisnaları, günlük düzeltmeleri ve klasör yollarını tutar;
    <b>NARSOFT- PUANTAJ</b> klasöründe durması önerilir.</p>
    <label class="alan" style="margin:20px 0 18px">Puantaj_Ayarlar.xlsx dosyasının tam yolu<input id="k-yol" value="${esc(oneri)}"></label>
    <div id="k-hata"></div>
    <div class="eylemler"><button class="btn btn-ana" id="k-kullan">Bu dosyayı kullan</button>
    <button class="btn btn-ikincil" id="k-yeni">Bu konumda yeni oluştur</button></div></div>`;
  const gonder = async (yeni) => {
    try { await api("/api/ayarlar-dosyasi", { yol: $("#k-yol").value, yeni }); basla(); }
    catch (e) { $("#k-hata").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; }
  };
  $("#k-kullan").onclick = () => gonder(false);
  $("#k-yeni").onclick = () => gonder(true);
}

async function adlariYukle() {
  try { D.adlar = await api(`/api/adlar?gun=${D.bugun}`); } catch { D.adlar = []; }
  let dl = $("#adlar");
  if (!dl) { dl = document.createElement("datalist"); dl.id = "adlar"; document.body.append(dl); }
  dl.innerHTML = D.adlar.map((a) => `<option value="${esc(a)}">`).join("");
}

// ------------------------------------------------------------------ RAPOR
function raporSayfasi() {
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Günlük Rapor</div><h1>${esc(uzunTarih(D.tarih))}</h1>
      <p>Narsoft, vardiya planı ve personel listelerinden günlük puantaj raporunu oluşturur.</p></div></div>
    <div class="kart kart-ic">
      <div class="kontrol">
        <label class="alan">Rapor tarihi<input type="date" id="r-tarih" value="${D.tarih}"></label>
        <label class="alan" title="Bu saatte vardiyası henüz başlamamış olanlar devamsız sayılmaz. Geçmiş bir günde boş bırakılırsa panodaki gibi Narsoft'un çekildiği saat kullanılır.">Rapor saati<input type="time" id="r-saat" value="${raporSaati()}" step="300"></label>
        <button class="btn btn-ikincil" id="r-kontrol">${IKON.yenile}Dosyaları kontrol et</button>
        <a class="btn btn-ikincil" href="#dosyalar">${IKON.indir}Dosya yükle</a>
        <div class="bosluk"></div>
        <button class="btn btn-ana btn-buyuk" id="r-olustur">${IKON.oynat}Raporu Oluştur</button>
      </div>
      <div class="kaynaklar" id="r-kaynaklar">${'<div class="iskelet"></div>'.repeat(5)}</div>
      <div id="r-gun-oneri"></div>
      <div class="not-ozeti" id="r-notlar"></div>
    </div>
    <div id="r-hata"></div>
    <div id="r-sonuc"></div>`;
  $("#r-tarih").onchange = (e) => { D.tarih = e.target.value || D.bugun; $("#r-saat").value = raporSaati(); $(".baslik h1").textContent = uzunTarih(D.tarih); kaynaklariYukle(); sonucuGoster(); };
  $("#r-saat").onchange = (e) => { D.saat = e.target.value || D.simdi; D.saatElle = !!e.target.value; };
  $("#r-kontrol").onclick = kaynaklariYukle;
  $("#r-olustur").onclick = () => raporOlustur(false);
  kaynaklariYukle();
  sonucuGoster();
}

async function kaynaklariYukle() {
  const kutu = $("#r-kaynaklar");
  if (!kutu) return;
  let liste;
  try { liste = await api(`/api/kaynaklar?gun=${D.tarih}`); }
  catch (e) { liste = [{ etiket: "Kontrol", var: false, ayrinti: e.hata }]; }
  kutu.innerHTML = liste.map((k) => {
    const kisa = k.var ? k.ayrinti : k.ayrinti.split(" klasöründe ").pop().split(" (")[0];
    return `<div class="kaynak ${k.var ? "var" : "yok"}" title="${esc(k.ayrinti)}"><div class="nokta">${k.var ? IKON.tamam : IKON.carpi}</div>
      <div style="min-width:0"><b>${esc(k.etiket)}</b><span>${esc(kisa)}</span></div></div>`;
  }).join("");
  const nars = liste.find((k) => k.etiket === "Narsoft puantaj" && !k.var);
  const oneri = $("#r-gun-oneri");
  if (oneri) oneri.innerHTML = !nars ? "" : `<div class="uyari dikkat gun-oneri">${IKON.uyari}<div>
    <b>${esc(trTarih(D.tarih))}</b> tarihli Narsoft verisi yok, bu yüzden rapor üretilemez.
    ${nars.gunler?.length ? `Klasördeki Narsoft dosyalarında şu günler var; birini seçip o günün raporunu üretebilirsiniz:
      <div class="gun-dugmeleri">${nars.gunler.slice(-7).reverse().map((g) => `<button class="btn btn-ikincil" data-gun="${g}">${esc(trTarih(g))}</button>`).join("")}</div>` : ""}
    Bugünün raporu için Narsoft'tan bugünün puantajını çekip <a href="#dosyalar">Dosyalar</a> sayfasından yükleyin.</div></div>`;
  oneri?.querySelectorAll("[data-gun]").forEach((b) => (b.onclick = () => {
    D.tarih = b.dataset.gun; $("#r-tarih").value = D.tarih; $(".baslik h1").textContent = uzunTarih(D.tarih); kaynaklariYukle(); sonucuGoster(); }));
  try {
    const { notlar } = await api(`/api/notlar?gun=${D.tarih}`);
    const ozet = $("#r-notlar");
    if (ozet) ozet.innerHTML = notlar.length
      ? `${IKON.bilgi} Bu tarih için <b>${notlar.length} not</b> rapora uygulanacak (${notlar.slice(0, 4).map((n) => esc(n.ad)).join(", ")}${notlar.length > 4 ? "…" : ""}). <a href="#notlar">Notları gör</a>`
      : `Bu tarih için girilmiş not yok. <a href="#notlar">Not ekle</a>`;
  } catch { /* not özeti isteğe bağlı */ }
}

// Bugün: seçilen saat. Geçmiş gün: saat elle girilmediyse boş -> sunucu panodaki gibi Narsoft'un çekildiği saati kullanır
function raporSaati() { return D.saatElle || D.tarih === D.bugun ? D.saat : ""; }

async function raporOlustur(uzerineYaz) {
  const btn = $("#r-olustur");
  btn.disabled = true;
  btn.innerHTML = `<span class="dondur"></span>Hazırlanıyor…`;
  $("#r-hata").innerHTML = "";
  try {
    D.sonuc = await api("/api/rapor", { gun: D.tarih, saat: raporSaati(), uzerine_yaz: uzerineYaz });
    D.raporSekme = D.sonuc.devamsizlar.length ? "devamsiz" : "gec";
    toast("Rapor oluşturuldu ve kaydedildi.");
    if ($("#r-sonuc")) {  // rapor hazırlanırken başka sayfaya geçildiyse yalnızca bildirim gösterilir
      sonucuGoster();
      $("#r-sonuc").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (e) {
    if (e.kod === 409 && e.var) {
      if (await onayla("Bu tarihli rapor zaten var", `${trTarih(D.tarih)} tarihli rapor daha önce oluşturulmuş. Üzerine yazılırsa eski rapor güncel verilerle değiştirilir.`, "Üzerine yaz")) {
        return raporOlustur(true);
      }
    } else if ($("#r-hata")) {
      $("#r-hata").innerHTML = `<div class="uyari hata" style="margin-top:18px">${IKON.uyari}<div><b>Rapor üretilmedi.</b> ${esc(e.hata)}</div></div>`;
    } else {
      toast(`Rapor üretilmedi: ${e.hata}`, true);
    }
  } finally {
    btn.disabled = false;
    btn.innerHTML = `${IKON.oynat}Raporu Oluştur`;
  }
}

function rozet(k) {
  const metin = k.tur === "iceride" ? "İçeride" : k.tur === "mevcut" ? (k.cikis ? "Çıkış yaptı" : "Geldi") : k.durum;
  return `<span class="rozet r-${k.tur}">${esc(metin)}</span>`;
}

function sonucuGoster() {
  const kutu = $("#r-sonuc");
  if (!kutu) return;
  const s = D.sonuc;
  if (!s || s.gun !== trTarih(D.tarih)) { kutu.innerHTML = ""; return; }
  const kpi = (sinif, ikon, etiket, deger, alt) => `<div class="kpi ${sinif}"><div class="ikon">${ikon}</div>
    <div class="etiket">${etiket}</div><div class="deger">${deger}</div><div class="alt">${alt || ""}</div></div>`;
  const oran = s.toplam ? Math.round((s.iceride / s.toplam) * 100) : 0;
  kutu.innerHTML = `
    <div class="rapor-ust"><div><h2>${esc(s.gun)} ${esc(s.gun_adi)} özeti</h2>
      <div class="aciklama">Saat ${esc(s.saat)} itibarıyla · ${esc(s.rapor_adi)}</div></div>
      <div class="eylemler">
        <button class="btn btn-ana" id="r-belge">${IKON.excel}Rapor belgesi (PDF)</button>
        <button class="btn btn-ikincil" data-ac="rapor">${IKON.excel}Excel'de aç</button>
        <button class="btn btn-ikincil" data-ac="klasor">${IKON.klasor}Klasörü aç</button>
        <a class="btn btn-ikincil" href="/api/indir">${IKON.indir}İndir</a></div></div>
    <div class="kpiler">
      ${kpi("koyu", IKON.kisiler, "Toplam personel", s.toplam, `Kadrolu ${s.kadrolu} · Mevsimlik ${s.mevsimlik}`)}
      ${kpi("zeytin", IKON.yaprak, "Mevsimlik personel", s.mevsimlik, s.toplam ? `Toplamın %${Math.round((s.mevsimlik / s.toplam) * 100)}'i` : "")}
      ${kpi("yaprak", IKON.giris, "Bugün içeride", s.iceride, `Toplamın %${oran}'i`)}
      ${kpi("kirmizi", IKON.uyari, "Devamsızlık", s.devamsizlar.length, s.henuz ? `${s.henuz} kişinin vardiyası henüz başlamadı` : "")}
    </div>
    <div class="kart"><div class="sekmeler" id="r-sekmeler"></div><div id="r-icerik"></div></div>`;
  kutu.querySelectorAll("[data-ac]").forEach((b) => (b.onclick = () => api("/api/ac", { hedef: b.dataset.ac }).catch((e) => toast(e.hata, true))));
  $("#r-belge").onclick = (e) => belgeOlustur(D.tarih, raporSaati(), e.currentTarget);
  raporSekmeleri();
}

function raporSekmeleri() {
  const s = D.sonuc;
  const sekmeler = [["devamsiz", "Devamsızlar", s.devamsizlar.length], ["gec", "Geç girişler", s.gec_girenler.length],
    ["izin", "İzinli / raporlu", s.izinliler.length], ["departman", "Departmanlar", s.departmanlar.length],
    ["kadro", "Kadro dağılımı", (s.kadro || []).reduce((t, g) => t + g.kadrolu + g.mevsimlik, 0)],
    ["bakiye", "Yıllık izin bakiyeleri", (s.izin_kisiler || []).length],
    ["tum", "Tüm liste", s.kisiler.length], ["not", "Notlar", s.notlar.length]];
  $("#r-sekmeler").innerHTML = sekmeler.map(([k, ad, n]) =>
    `<button class="sekme ${D.raporSekme === k ? "aktif" : ""}" data-k="${k}">${ad}<span class="sayac">${n}</span></button>`).join("");
  $("#r-sekmeler").onclick = (e) => { const b = e.target.closest("[data-k]"); if (b) { D.raporSekme = b.dataset.k; raporSekmeleri(); } };
  $("#r-icerik").innerHTML = raporIcerik(D.raporSekme);
  const ara = $("#r-ara");
  if (ara) ara.oninput = () => { D.arama = ara.value; $("#r-tum").innerHTML = tumSatirlar(); };
}

const bosMesaj = (m) => `<div class="bos">${IKON.bos}${esc(m)}</div>`;
function tablo(basliklar, satirlar, bos) {
  if (!satirlar.length) return bosMesaj(bos);
  return `<div class="tablo-kap"><table><thead><tr>${basliklar.map((b) => `<th>${b}</th>`).join("")}</tr></thead>
    <tbody>${satirlar.join("")}</tbody></table></div>`;
}

function tumSatirlar() {
  const q = trNorm(D.arama);
  return D.sonuc.kisiler.filter((k) => !q || trNorm(`${k.ad} ${k.departman} ${k.durum}`).includes(q)).map((k) =>
    `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="sayi">${esc(k.giris)}</td><td class="sayi">${esc(k.cikis)}</td>
     <td>${esc(k.vardiya)}</td><td>${rozet(k)}</td></tr>`).join("");
}

function raporIcerik(k) {
  const s = D.sonuc;
  if (k === "devamsiz") return tablo(["Ad Soyad", "Departman", "Vardiya", "Durum"],
    s.devamsizlar.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.departman)}</td><td>${esc(x.vardiya)}</td><td>${rozet(x)}</td></tr>`),
    "Bugün devamsız personel yok.");
  if (k === "gec") return tablo(["Ad Soyad", "Departman", "Vardiya", "Giriş", "Gecikme", "Açıklama"],
    s.gec_girenler.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.departman)}</td><td>${esc(x.vardiya)}</td>
      <td class="sayi">${esc(x.giris)}</td><td class="sayi gecikme">${x.gecikme} dk</td><td>${esc(x.aciklama && x.aciklama !== "-" ? x.aciklama : "")}</td></tr>`),
    `${s.gec_esik} dakika ve üzeri geç giriş yok.`);
  if (k === "izin") return tablo(["Ad Soyad", "Departman", "Durum", "Açıklama"],
    s.izinliler.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.departman)}</td><td><span class="rozet r-izin">${esc(x.izin)}</span></td>
      <td class="aciklama">${esc(x.aciklama)}</td></tr>`), "İzinli veya raporlu personel yok.");
  if (k === "departman") {
    const enCok = Math.max(1, ...s.departmanlar.map((d) => d.toplam));
    return tablo(["Departman", "Personel", "İçeride", "Devamsız", "İzinli/Raporlu", "Dağılım"],
      s.departmanlar.map((d) => {
        const diger = d.toplam - d.iceride - d.devamsiz - d.izinli;
        const p = (n) => (n / enCok) * 100;
        return `<tr><td><b>${esc(d.ad)}</b></td><td class="sayi">${d.toplam}</td><td class="sayi">${d.iceride}</td>
          <td class="sayi" style="color:${d.devamsiz ? "var(--kirmizi)" : "inherit"}">${d.devamsiz}</td><td class="sayi">${d.izinli}</td>
          <td style="width:30%"><div class="cubuk" title="İçeride ${d.iceride} · Devamsız ${d.devamsiz} · İzinli ${d.izinli} · Diğer ${diger}">
            <i style="width:${p(d.iceride)}%;background:var(--yaprak)"></i><i style="width:${p(d.devamsiz)}%;background:var(--kirmizi)"></i>
            <i style="width:${p(d.izinli)}%;background:var(--mor)"></i><i style="width:${p(diger)}%;background:#C9D3BF"></i></div></td></tr>`;
      }), "Departman bilgisi yok.");
  }
  if (k === "kadro") return kadroIcerik(s.kadro || []);
  if (k === "bakiye") return bakiyeIcerik(s);
  if (k === "tum") return `<div style="padding:14px 14px 0" class="arama">${IKON.ara}<input id="r-ara" placeholder="İsim, departman veya durum ara" value="${esc(D.arama)}"></div>
    <div class="tablo-kap"><table><thead><tr><th>Ad Soyad</th><th>Departman</th><th>Giriş</th><th>Çıkış</th><th>Vardiya</th><th>Durum</th></tr></thead>
    <tbody id="r-tum">${tumSatirlar()}</tbody></table></div>`;
  return s.notlar.length ? `<ul class="notlar">${s.notlar.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : bosMesaj("Not yok.");
}

const gunSayi = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1)).replace(".", ",");

function kadroIcerik(gruplar) {
  if (!gruplar.length) return bosMesaj("PERLİST veya mevsimlik listesi bulunamadığı için hesaplanamadı.");
  const k = gruplar.reduce((t, g) => t + g.kadrolu, 0), m = gruplar.reduce((t, g) => t + g.mevsimlik, 0);
  const enCok = Math.max(1, ...gruplar.map((g) => g.kadrolu + g.mevsimlik));
  return `<div class="kadro">
    <div class="kadro-ozet"><div><b>${k + m}</b><span>Toplam</span></div>
      <div><i style="background:var(--zeytin)"></i><b>${k}</b><span>Kadrolu</span></div>
      <div><i style="background:var(--yaprak)"></i><b>${m}</b><span>Mevsimlik</span></div></div>
    ${gruplar.map((g) => `<div class="kadro-satir"><div class="kadro-ad">${esc(g.grup)}</div>
      <div class="kadro-cubuk"><i style="width:${(g.kadrolu / enCok) * 100}%;background:var(--zeytin)">${g.kadrolu || ""}</i><i
        style="width:${(g.mevsimlik / enCok) * 100}%;background:var(--yaprak);color:var(--murekkep)">${g.mevsimlik || ""}</i></div>
      <div class="sayi">${g.kadrolu + g.mevsimlik}</div></div>`).join("")}</div>`;
}

function bakiyeIcerik(s) {
  const kisiler = s.izin_kisiler || [];
  if (!kisiler.length) return bosMesaj("Yıllık izin raporu bulunamadı. Narsoft'tan alınan 'yıllık izin raporu' dosyasını ana klasöre koyun.");
  const t = (alan) => s.izin_departman.reduce((x, d) => x + d[alan], 0);
  const kisiSatir = (x) => `<tr><td>${esc(x.ad)}</td><td>${esc(x.gorev)}</td><td class="sayi">${esc(x.kidem)}</td>
    <td class="sayi">${gunSayi(x.toplam)}</td><td class="sayi">${gunSayi(x.kullanilan)}</td>
    <td class="sayi ${x.kalan < 0 ? "eksi" : ""}"><b>${gunSayi(x.kalan)}</b></td></tr>`;
  return `<div class="bakiye-ust">Kaynak: ${esc(s.izin_kaynagi)} · Departmana tıklayınca kişi listesi açılır.</div>
    <div class="bakiye">
    <div class="bakiye-satir bakiye-baslik"><span>Departman</span><span>Kişi</span><span>Kullanılan</span><span>Kalan gün</span><span>Eksi bakiye</span></div>
    ${s.izin_departman.map((d) => `<details><summary class="bakiye-satir"><span><b>${esc(d.departman)}</b></span>
      <span class="sayi">${d.kisi}</span><span class="sayi">${gunSayi(d.kullanilan)}</span><span class="sayi"><b>${gunSayi(d.kalan)}</b></span>
      <span class="sayi">${d.eksi ? `<span class="rozet r-devamsiz">${d.eksi} kişi</span>` : "-"}</span></summary>
      <div class="tablo-kap"><table><thead><tr><th>Ad Soyad</th><th>Görev</th><th>Kıdem tarihi</th><th>Toplam hakedilen</th><th>Kullanılan</th><th>Kalan</th></tr></thead>
      <tbody>${kisiler.filter((x) => x.departman === d.departman).sort((a, b) => a.kalan - b.kalan).map(kisiSatir).join("")}</tbody></table></div></details>`).join("")}
    <div class="bakiye-satir bakiye-toplam"><span>TOPLAM</span><span class="sayi">${t("kisi")}</span><span class="sayi">${gunSayi(t("kullanilan"))}</span>
      <span class="sayi">${gunSayi(t("kalan"))}</span><span class="sayi">${t("eksi")} kişi</span></div></div>`;
}

// ------------------------------------------------------------------ DÜZENLENEBİLİR TABLO
// Ayarlar dosyasındaki bir sekmeyi tablo olarak düzenler. Satırlar sunucudaki gibi metin dizisidir (tarih GG.AA.YYYY).
function sutunTuru(sekme, s) {
  if (D.meta.tarih_sutunlari.includes(s)) return "tarih";
  if (s === "Durum" && sekme === "İzin-Rapor Kayıtları") return "izin";
  if (s === "İşlem") return "islem";
  if (s === "Ad Soyad") return "ad";
  return "metin";
}
const YER_TUTUCU = { Vardiya: "08:00-16:00", "Rapordaki Grup": "örn. Lojistik", Departman: "örn. Üretim",
  "Özet Grubu": "boşsa varsayılan" };

function gecmisMi(sekme, satir) {
  const sut = D.meta.sekmeler[sekme].sutunlar;
  const i = sut.indexOf("Bitiş") >= 0 ? sut.indexOf("Bitiş") : sut.indexOf("Tarih");
  const iso = i >= 0 ? isoTarih(satir[i]) : "";
  return !!iso && iso < D.bugun;
}

async function tabloEditoru(kap, sekme, ayar = {}) {
  kap.innerHTML = `<div class="iskelet" style="height:200px"></div>`;
  let veri;
  try { veri = await api(`/api/tablo?sekme=${encodeURIComponent(sekme)}`); }
  catch (e) { kap.innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; return; }
  D.kirli = { sekme, satirlar: veri.satirlar.map((s) => [...s]), ilk: JSON.stringify(veri.satirlar), gecmisGoster: false, hatalar: [], yeniler: new Set() };
  ciz();

  function ciz() {
    const k = D.kirli;
    const sutunlar = D.meta.sekmeler[sekme].sutunlar;
    const gecmisSay = k.satirlar.filter((s) => gecmisMi(sekme, s)).length;
    const bilinen = new Set(D.adlar.map(trNorm));
    const adSut = sutunlar.indexOf("Ad Soyad");
    const bilinmeyen = adSut >= 0 && D.adlar.length
      ? [...new Set(k.satirlar.map((s) => s[adSut]).filter((a) => a && !bilinen.has(trNorm(a))))] : [];
    const gorunur = k.satirlar.map((s, i) => [s, i]).filter(([s]) => k.gecmisGoster || !gecmisMi(sekme, s));

    const hucre = (s, i, j, ad) => {
      const v = s[j], tur = sutunTuru(sekme, ad), at = `data-i="${i}" data-j="${j}"`;
      if (tur === "tarih") return `<input type="date" ${at} value="${isoTarih(v)}">`;
      if (tur === "izin" || tur === "islem") {
        const sec = tur === "izin" ? D.meta.izin_kategorileri : D.meta.duzeltme_islemleri;
        return `<select ${at}><option value=""></option>${sec.map((o) => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
      }
      if (ad === "Değer" && sekme === "Günlük Düzeltmeler") {
        const islem = trNorm(s[2]);
        const liste = islem === "IZIN" ? "dl-izin" : islem === "VARDIYA" ? "dl-vardiya" : islem === "MEVCUT" ? "dl-saat" : "";
        const yer = { IZIN: "İzin kategorisi", VARDIYA: "16:00-00:00", MEVCUT: "Giriş saati (boşsa vardiya başı)", AYRILDI: "—" }[islem] || "";
        return `<input ${at} value="${esc(v)}" ${liste ? `list="${liste}"` : ""} placeholder="${yer}" ${islem === "AYRILDI" ? "disabled" : ""}>`;
      }
      return `<input ${at} value="${esc(v)}" ${tur === "ad" ? 'list="adlar" autocomplete="off"' : ""} placeholder="${YER_TUTUCU[ad] || ""}">`;
    };

    kap.innerHTML = `
      ${ayar.aciklama !== false ? `<div class="uyari bilgi">${IKON.bilgi}<div>${esc(D.meta.sekmeler[sekme].aciklama)}</div></div>` : ""}
      ${k.hatalar.length ? `<div class="uyari hata">${IKON.uyari}<div><b>Kaydedilemedi, lütfen düzeltin:</b><ul>${k.hatalar.map((h) => `<li>${esc(h)}</li>`).join("")}</ul></div></div>` : ""}
      ${bilinmeyen.length ? `<div class="uyari dikkat">${IKON.uyari}<div>Personel listelerinde bulunamayan isimler, yazımı kontrol edin: <b>${bilinmeyen.map(esc).join(", ")}</b></div></div>` : ""}
      <div class="kart"><div class="tablo-kap"><table class="duzen">
        <thead><tr>${sutunlar.map((s) => `<th>${esc(s)}${D.meta.sekmeler[sekme].zorunlu.includes(s) ? ' <span style="color:var(--kirmizi)">*</span>' : ""}</th>`).join("")}<th style="width:44px"></th></tr></thead>
        <tbody>${gorunur.length ? gorunur.map(([s, i]) => `<tr class="${gecmisMi(sekme, s) ? "gecmis" : ""} ${k.yeniler.has(i) ? "yeni" : ""} ${k.hataliSatirlar?.has(i) ? "hatali" : ""}">
          ${sutunlar.map((ad, j) => `<td>${hucre(s, i, j, ad)}</td>`).join("")}
          <td><button class="ikon-btn" data-sil="${i}" title="Satırı sil">${IKON.cop}</button></td></tr>`).join("")
          : `<tr><td colspan="${sutunlar.length + 1}">${bosMesaj(ayar.bos || "Kayıt yok. Yeni satır ekleyebilirsiniz.")}</td></tr>`}</tbody>
      </table></div>
      <div class="tablo-alt"><button class="btn btn-sade" id="t-ekle">${IKON.arti}Satır ekle</button>
        ${gecmisSay ? `<label class="anahtar"><input type="checkbox" id="t-gecmis" ${k.gecmisGoster ? "checked" : ""}>Süresi geçmiş ${gecmisSay} kaydı göster <span class="ipucu">(hesaplamaya alınmaz)</span></label>` : ""}
      </div></div>
      <datalist id="dl-izin">${D.meta.izin_kategorileri.map((o) => `<option value="${esc(o)}">`).join("")}</datalist>
      <datalist id="dl-vardiya"><option value="08:00-16:00"><option value="16:00-00:00"><option value="00:00-08:00"><option value="08:00-18:00"><option value="09:00-17:00"></datalist>
      <datalist id="dl-saat"><option value="07:30"><option value="08:00"><option value="08:30"><option value="09:00"></datalist>`;

    kap.oninput = kap.onchange = (e) => {
      const el = e.target;
      if (el.dataset.i === undefined) return;
      const i = +el.dataset.i, j = +el.dataset.j;
      k.satirlar[i][j] = el.type === "date" ? trTarih(el.value) : el.value;
      if (e.type === "change" && (el.tagName === "SELECT" || el.type === "date")) ciz();
      kaydetCubugu();
    };
    kap.onclick = (e) => {
      const sil = e.target.closest("[data-sil]");
      if (sil) { k.satirlar.splice(+sil.dataset.sil, 1); k.yeniler = new Set(); ciz(); kaydetCubugu(); }
      if (e.target.closest("#t-ekle")) {
        const yeni = sutunlar.map((s) => (s === "Tarih" ? trTarih(D.bugun) : ""));
        k.satirlar.push(yeni);
        k.yeniler.add(k.satirlar.length - 1);
        ciz();
        kaydetCubugu();
        const satirlar = kap.querySelectorAll("tbody tr");
        satirlar[satirlar.length - 1]?.querySelector(`input:not([type=date]), select`)?.focus();
      }
    };
    const g = $("#t-gecmis", kap);
    if (g) g.onchange = () => { k.gecmisGoster = g.checked; ciz(); };
  }
  D.kirli.ciz = ciz;
  D.kirli.sonra = ayar.sonra;
}

function kaydetCubugu() {
  let c = $("#kaydet-cubugu");
  if (!c) {
    c = document.createElement("div");
    c.id = "kaydet-cubugu";
    c.className = "kaydet-cubugu";
    c.innerHTML = `<div class="metin"><span class="nokta"></span>Kaydedilmemiş değişiklikler var</div>
      <button class="btn btn-ikincil" id="c-vazgec">Vazgeç</button><button class="btn btn-ana" id="c-kaydet">${IKON.tamam}Kaydet</button>`;
    document.body.append(c);
    $("#c-vazgec").onclick = () => {
      const k = D.kirli;
      k.satirlar = JSON.parse(k.ilk); k.hatalar = []; k.hataliSatirlar = null; k.yeniler = new Set();
      k.ciz(); kaydetCubugu();
    };
    $("#c-kaydet").onclick = async () => {
      const k = D.kirli, btn = $("#c-kaydet");
      btn.disabled = true;
      if (k.ozelKaydet) { await k.ozelKaydet(); btn.disabled = false; return; }
      try {
        const y = await api("/api/tablo", { sekme: k.sekme, satirlar: k.satirlar });
        k.satirlar = y.satirlar.map((s) => [...s]); k.ilk = JSON.stringify(y.satirlar); k.hatalar = []; k.hataliSatirlar = null; k.yeniler = new Set();
        toast(`${k.sekme} kaydedildi.`);
        k.sonra?.();
      } catch (e) {
        // sunucu tüm satırlara göre numara verir (gizli geçmiş kayıtlar dahil); kullanıcıya kişi adıyla göster
        const sut = D.meta.sekmeler[k.sekme].sutunlar, adSut = Math.max(0, sut.indexOf("Ad Soyad"));
        k.hataliSatirlar = new Set();
        k.hatalar = (e.hatalar || [e.hata]).map((h) => h.replace(/^(\d+)\. satır/, (m, n) => {
          k.hataliSatirlar.add(+n - 1);
          const ad = k.satirlar[+n - 1]?.[adSut];
          return ad ? `${ad}` : "Yeni satır";
        }));
        if (!e.hatalar) toast(e.hata, true);
      }
      btn.disabled = false;
      k.ciz(); kaydetCubugu();
      if (k.hatalar.length) window.scrollTo({ top: 0, behavior: "smooth" });
    };
  }
  c.classList.toggle("acik", !!kirliMi());
}

// ------------------------------------------------------------------ GÜNÜN NOTLARI
// Tek satırlık not (kim, ne oldu, ne kadar süre). Sunucu notu doğru sekmeye yazar: sadece bugün -> Günlük Düzeltmeler,
// bu hafta / tarih aralığı -> Vardiya İstisnaları veya İzin-Rapor Kayıtları (bkz. ayarlar.notlari_cevir).
const NOT_TURLERI = [["VARDIYA", "Vardiya değişti"], ["IZIN", "İzinli / raporlu"], ["GEC", "Geç geldi"], ["MEVCUT", "Kart okutmadan içeride"], ["AYRILDI", "İşten ayrıldı"], ["YENI", "Yeni işe giriş"]];
const VARSAYILAN_SURE = { VARDIYA: "hafta", IZIN: "bugun" };
const bosNot = () => ({ ad: "", tur: "", deger: "", sure: "bugun", bas: "", bit: "", aciklama: "", departman: "", vardiya: "" });
const doluNot = (n) => [n.ad, n.tur, n.deger, n.aciklama, n.departman].some((v) => String(v || "").trim());

function haftaSonuTr(iso) {
  const g = new Date(iso + "T00:00");
  g.setDate(g.getDate() + ((7 - g.getDay()) % 7));
  return g.toLocaleDateString("tr-TR", { day: "2-digit", month: "2-digit" });
}

function notlarSayfasi() {
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Günün Notları</div><h1>Vardiya değişikliği, izin ve rapor notları</h1>
      <p>Her notu bir satıra yazın; uygulama süresine göre doğru yere kaydeder ve süresi bitince kendiliğinden devre dışı bırakır.</p></div></div>
    <div class="kart kart-ic" style="margin-bottom:18px"><div class="kontrol">
      <label class="alan">Notların tarihi<input type="date" id="n-tarih" value="${D.tarih}"></label>
      <div class="aciklama" style="align-self:end;padding-bottom:9px">"Bu hafta" seçilen notlar <b id="n-hafta"></b> Pazar gününe kadar geçerli olur.</div>
    </div></div>
    <div id="n-giris"></div>
    <h2 style="margin:28px 0 12px">Bu tarihte geçerli notlar</h2>
    <div id="n-liste"><div class="iskelet" style="height:120px"></div></div>`;
  D.kirli = { sekme: "Günün Notları", satirlar: [bosNot()], ilk: JSON.stringify([bosNot()]), hatalar: [], ozelKaydet: notlariKaydet };
  if (D.notAktar) {  // panodaki 'Günün Notları'na aktar': satırlar hazır gelir, kullanıcı kontrol edip kaydeder
    D.kirli.satirlar = D.notAktar.map((n) => ({ ...bosNot(), ad: n.ad, tur: "IZIN", deger: n.oneri, aciklama: `Vardiya listesinde: ${n.metin}` }));
    D.notAktar = null;
  }
  D.kirli.ciz = notGirisCiz;
  $("#n-tarih").onchange = (e) => { D.tarih = e.target.value || D.bugun; notGirisCiz(); notListesi(); };
  notGirisCiz();
  notListesi();
}

function notGirisCiz() {
  const k = D.kirli, kap = $("#n-giris");
  if (!kap) return;
  $("#n-hafta").textContent = haftaSonuTr(D.tarih);
  const hataliSira = new Map(k.hatalar.map((h) => [h.sira, h.hata]));
  const bilinen = new Set(D.adlar.map(trNorm));
  const bilinmeyen = D.adlar.length ? [...new Set(k.satirlar.map((n) => n.ad.trim()).filter((a) => a && !bilinen.has(trNorm(a))))] : [];

  const degerHucresi = (n, i) => {
    const at = `data-i="${i}" data-a="deger"`;
    if (n.tur === "IZIN") return `<select ${at}><option value="">İzin türü seçin</option>${D.meta.izin_kategorileri.map((o) => `<option ${o === n.deger ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    if (n.tur === "VARDIYA") return `<input ${at} value="${esc(n.deger)}" list="dl-vardiya" placeholder="16:00-00:00" autocomplete="off">`;
    if (n.tur === "MEVCUT") return `<input ${at} value="${esc(n.deger)}" list="dl-saat" placeholder="Giriş saati (boşsa vardiya başı)">`;
    if (n.tur === "GEC") return `<input ${at} value="${esc(n.deger)}" list="dl-saat" placeholder="Geliş saati (kart okuttuysa boş)">`;
    if (n.tur === "YENI") return `<select ${at}><option value="">Kadrolu / Mevsimlik</option>${["Kadrolu", "Mevsimlik"].map((o) => `<option ${o === n.deger ? "selected" : ""}>${o}</option>`).join("")}</select>
      <div class="aralik"><input data-i="${i}" data-a="departman" value="${esc(n.departman)}" list="dl-departman" placeholder="Departman (zorunlu)" autocomplete="off"></div>`;
    return `<input ${at} disabled placeholder="—">`;
  };
  const sureHucresi = (n, i) => {
    if (n.tur === "YENI") return `<span class="aciklama" style="padding-left:10px">Bu tarihten itibaren (kalıcı)</span>
      <div class="aralik"><input data-i="${i}" data-a="vardiya" value="${esc(n.vardiya)}" list="dl-vardiya" placeholder="Vardiya (boşsa plandan)" autocomplete="off"></div>`;
    if (!VARSAYILAN_SURE[n.tur]) return `<span class="aciklama" style="padding-left:10px">Sadece bugün</span>`;
    const sec = [["bugun", "Sadece bugün"], ["hafta", `Bu hafta (${haftaSonuTr(D.tarih)}'e kadar)`], ["aralik", "Tarih aralığı"]];
    return `<select data-i="${i}" data-a="sure">${sec.map(([v, a]) => `<option value="${v}" ${v === n.sure ? "selected" : ""}>${a}</option>`).join("")}</select>
      ${n.sure === "aralik" ? `<div class="aralik"><input type="date" data-i="${i}" data-a="bas" value="${n.bas || D.tarih}" title="Başlangıç">
        <input type="date" data-i="${i}" data-a="bit" value="${n.bit}" title="Bitiş"></div>` : ""}`;
  };

  kap.innerHTML = `
    ${k.hatalar.length ? `<div class="uyari hata">${IKON.uyari}<div><b>Kaydedilemedi, işaretli satırları düzeltin.</b></div></div>` : ""}
    ${bilinmeyen.length ? `<div class="uyari dikkat">${IKON.uyari}<div>Personel listelerinde bulunamayan isimler, yazımı kontrol edin: <b>${bilinmeyen.map(esc).join(", ")}</b></div></div>` : ""}
    <div class="kart"><div class="tablo-kap"><table class="duzen not-tablo">
      <thead><tr><th style="width:22%">Ad Soyad</th><th style="width:17%">Ne oldu?</th><th style="width:17%">Değer</th><th style="width:20%">Süre</th><th>Açıklama</th><th style="width:44px"></th></tr></thead>
      <tbody>${k.satirlar.map((n, i) => `<tr class="${hataliSira.has(i) ? "hatali" : ""}">
        <td><input data-i="${i}" data-a="ad" value="${esc(n.ad)}" list="adlar" autocomplete="off" placeholder="Ad yazın, listeden seçin"></td>
        <td><select data-i="${i}" data-a="tur"><option value="">Seçin</option>${NOT_TURLERI.map(([v, a]) => `<option value="${v}" ${v === n.tur ? "selected" : ""}>${a}</option>`).join("")}</select></td>
        <td>${degerHucresi(n, i)}</td>
        <td>${sureHucresi(n, i)}</td>
        <td><input data-i="${i}" data-a="aciklama" value="${esc(n.aciklama)}" placeholder="${n.tur === "IZIN" ? "Boşsa otomatik yazılır" : n.tur === "GEC" ? "Nedeni (zorunlu), örn. doktor randevusu" : "İsteğe bağlı"}"></td>
        <td><button class="ikon-btn" data-sil="${i}" title="Satırı sil">${IKON.cop}</button></td></tr>
        ${hataliSira.has(i) ? `<tr class="hatali"><td colspan="6" class="satir-hata">${IKON.uyari}${esc(hataliSira.get(i))}</td></tr>` : ""}`).join("")}</tbody>
    </table></div>
    <div class="tablo-alt"><button class="btn btn-sade" id="n-ekle">${IKON.arti}Not ekle</button>
      <span class="ipucu">İpucu: satırın sonunda Enter'a basınca yeni satır açılır.</span>
      <button class="btn btn-ana" id="n-kaydet">${IKON.tamam}Notları kaydet</button></div>
    <div class="not-yapistir"><label>${IKON.excel}<b>Excel'den yapıştır:</b> satırları kopyalayıp bu kutuya yapıştırın
      (Ad Soyad · Ne oldu · Değer · Bitiş · Açıklama). Notlar yukarıdaki tabloya dolar, kontrol edip kaydedin.</label>
      <textarea id="n-yapistir" rows="2" placeholder="Ctrl+V"></textarea></div></div>
    <datalist id="dl-vardiya"><option value="08:00-16:00"><option value="16:00-00:00"><option value="00:00-08:00"><option value="08:00-18:00"><option value="09:00-17:00"></datalist>
    <datalist id="dl-departman">${(D.departmanlar || []).map((d) => `<option value="${esc(d)}">`).join("")}</datalist>
    <datalist id="dl-saat"><option value="07:30"><option value="08:00"><option value="08:30"><option value="09:00"></datalist>`;

  const satirEkle = () => {
    k.satirlar.push(bosNot());
    notGirisCiz(); kaydetCubugu();
    kap.querySelector(`[data-i="${k.satirlar.length - 1}"][data-a="ad"]`)?.focus();
  };
  $("#n-yapistir").onpaste = (e) => { e.preventDefault(); notYapistir(e.clipboardData.getData("text")); };
  kap.oninput = kap.onchange = (e) => {
    const el = e.target, a = el.dataset.a;
    if (!a) return;
    const n = k.satirlar[+el.dataset.i];
    n[a] = el.value;
    if (e.type === "change" && a === "tur") { n.deger = ""; n.sure = VARSAYILAN_SURE[n.tur] || "bugun"; }
    if (e.type === "change" && (a === "tur" || a === "sure")) notGirisCiz();
    kaydetCubugu();
  };
  kap.onkeydown = (e) => {
    if (e.key !== "Enter" || !e.target.dataset.a) return;
    e.preventDefault();
    if (+e.target.dataset.i === k.satirlar.length - 1) satirEkle();
  };
  kap.onclick = (e) => {
    const sil = e.target.closest("[data-sil]");
    if (sil) { k.satirlar.splice(+sil.dataset.sil, 1); if (!k.satirlar.length) k.satirlar.push(bosNot()); k.hatalar = []; notGirisCiz(); kaydetCubugu(); }
    if (e.target.closest("#n-ekle")) satirEkle();
    if (e.target.closest("#n-kaydet")) notlariKaydet();
  };
}

async function notlariKaydet() {
  const k = D.kirli;
  const dolu = k.satirlar.map((n, i) => [n, i]).filter(([n]) => doluNot(n));
  if (!dolu.length) return toast("Kaydedilecek not yok.", true);
  const gonder = dolu.map(([n]) => (n.sure === "aralik" ? { ...n, bas: trTarih(n.bas || D.tarih), bit: trTarih(n.bit) } : n));
  try {
    const y = await api("/api/notlar", { gun: D.tarih, notlar: gonder });
    k.satirlar = [bosNot()]; k.ilk = JSON.stringify(k.satirlar); k.hatalar = [];
    toast(`${y.eklenen} not kaydedildi.`);
    notGirisCiz(); notListesi(y);
  } catch (e) {
    if (e.hatalar) k.hatalar = e.hatalar.map((h) => ({ sira: dolu[h.sira][1], hata: h.hata }));
    else toast(e.hata, true);
    notGirisCiz();
  }
  kaydetCubugu();
}

async function notListesi(veri) {
  const kap = $("#n-liste");
  if (!kap) return;
  try { veri ??= await api(`/api/notlar?gun=${D.tarih}`); }
  catch (e) { kap.innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; return; }
  if (veri.departmanlar) {   // Yeni işe giriş satırındaki Departman önerileri
    D.departmanlar = veri.departmanlar;
    const dl = $("#dl-departman");
    if (dl) dl.innerHTML = D.departmanlar.map((d) => `<option value="${esc(d)}">`).join("");
  }
  const sure = (n) => (n.bas && n.bas === n.bit ? `Sadece ${n.bas}` : `${n.bas || "…"} – ${n.bit || "süresiz"}`);
  kap.innerHTML = `<div class="kart">${tablo(["Ad Soyad", "Ne oldu?", "Değer", "Geçerlilik", "Açıklama", ""],
    veri.notlar.map((n, i) => `<tr><td><b>${esc(n.ad)}</b></td><td>${esc(n.ne)}</td><td>${n.ne === "İzinli / raporlu" ? `<span class="rozet r-izin">${esc(n.deger)}</span>` : esc(n.deger || "—")}</td>
      <td class="sayi">${esc(sure(n))}</td><td class="aciklama">${esc(n.aciklama || "")}</td>
      <td style="width:44px"><button class="ikon-btn" data-nsil="${i}" title="Notu sil">${IKON.cop}</button></td></tr>`),
    `${trTarih(D.tarih)} için geçerli not yok.`)}</div>
    <p class="aciklama" style="margin-top:10px">Süresiz kalıcı kurallar (ör. sabit vardiya istisnaları) <a href="#istisnalar">İstisnalar</a> sayfasındadır.</p>`;
  kap.onclick = async (e) => {
    const b = e.target.closest("[data-nsil]");
    if (!b) return;
    const n = veri.notlar[+b.dataset.nsil];
    if (!(await onayla("Not silinsin mi?", `${n.ad} · ${n.ne} ${n.deger ? `(${n.deger})` : ""} · ${sure(n)}`, "Sil", true))) return;
    try { notListesi(await api("/api/not-sil", { sekme: n.sekme, no: n.no, satir: n.satir, gun: D.tarih })); toast("Not silindi."); }
    catch (er) { toast(er.hata, true); notListesi(); }
  };
}

// ------------------------------------------------------------------ İSTİSNALAR
async function istisnaSayfasi() {
  D.istisna ??= D.meta.istisna_sekmeleri[0];
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">İstisnalar</div><h1>Kalıcı ve süreli kurallar</h1>
      <p>Başlangıç / Bitiş tarihi olan kayıtlar yalnızca o aralıkta uygulanır; süresi dolanlar kendiliğinden devre dışı kalır.</p></div></div>
    <div class="haplar" id="i-haplar"></div><div id="t-kap"></div>`;
  const haplar = async () => {
    const sayilar = await Promise.all(D.meta.istisna_sekmeleri.map((s) =>
      api(`/api/tablo?sekme=${encodeURIComponent(s)}`).then((v) => v.satirlar.filter((r) => !gecmisMi(s, r)).length).catch(() => "–")));
    $("#i-haplar").innerHTML = D.meta.istisna_sekmeleri.map((s, i) =>
      `<button class="hap ${s === D.istisna ? "aktif" : ""}" data-s="${esc(s)}">${esc(s)}<span class="sayac">${sayilar[i]}</span></button>`).join("");
  };
  $("#i-haplar").onclick = async (e) => {
    const b = e.target.closest("[data-s]");
    if (!b || b.dataset.s === D.istisna) return;
    if (kirliMi() && !(await onayla("Kaydedilmemiş değişiklikler", "Bu tablodaki değişiklikleri kaydetmeden başka tabloya geçilsin mi?", "Kaydetmeden geç", true))) return;
    D.istisna = b.dataset.s;
    document.querySelectorAll(".hap").forEach((h) => h.classList.toggle("aktif", h.dataset.s === D.istisna));
    tabloEditoru($("#t-kap"), D.istisna, { sonra: haplar });
    kaydetCubugu();
  };
  haplar();
  tabloEditoru($("#t-kap"), D.istisna, { sonra: haplar });
}

// ------------------------------------------------------------------ KADRO GRUPLARI
// Kadro Dağılımı'ndaki özet grupları kullanıcı belirler. Her grup bir kart, içindeki departmanlar etiket:
// etiketi başka karta sürükleyince birleşir, "Yeni grup" kartına bırakınca ayrılır.
// Seçimler ayarlar dosyasındaki "Departman Gruplama > Özet Grubu" sütununa yazılır (sunucu: /api/kadro-gruplari).
function adSor(baslik, metin, deger = "") {
  return new Promise((coz) => {
    const p = document.createElement("div");
    p.className = "perde";
    p.innerHTML = `<div class="pencere" role="dialog" aria-modal="true"><h3>${esc(baslik)}</h3><div class="aciklama">${esc(metin)}</div>
      <input id="ad-sor" value="${esc(deger)}" style="width:100%;margin-top:14px" autocomplete="off">
      <div class="eylemler"><button class="btn btn-ikincil" data-c="0">Vazgeç</button><button class="btn btn-ana" data-c="1">Tamam</button></div></div>`;
    const bitir = (tamam) => { const v = $("#ad-sor", p).value.replace(/\s+/g, " ").trim(); p.remove(); coz(tamam && v ? v : null); };
    p.addEventListener("click", (e) => {
      const c = e.target.closest("[data-c]")?.dataset.c ?? (e.target === p ? "0" : null);
      if (c !== null) bitir(c === "1");
    });
    p.addEventListener("keydown", (e) => { if (e.key === "Enter") bitir(true); if (e.key === "Escape") bitir(false); });
    document.body.append(p);
    const i = $("#ad-sor", p); i.focus(); i.select();
  });
}

async function kadroGruplariSayfasi() {
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Kadro Grupları</div><h1>Kadro dağılımı grupları</h1>
      <p>Departmanı <b>başka bir grubun kartına sürükleyin</b>, birleşsin. <b>“Yeni grup”</b> kartına bırakın, ayrı gösterilsin.
      Sürüklemek yerine departmanın yanındaki <b>▾</b> düğmesini de kullanabilirsiniz.</p></div>
      <button class="btn btn-ikincil" id="kg-sifirla">${IKON.yenile}Tümünü varsayılana döndür</button></div>
    <div class="kg-ust" id="kg-ust"></div>
    <div class="kg-kartlar" id="kg-kartlar"><div class="iskelet" style="height:180px"></div><div class="iskelet" style="height:180px"></div><div class="iskelet" style="height:180px"></div></div>
    <p class="aciklama" style="margin-top:18px">Yalnızca Kadro Dağılımı ve İK Panosu etkilenir; günlük rapordaki departman tabloları değişmez.</p>`;
  let veri;
  try { veri = await api(`/api/kadro-gruplari?gun=${D.tarih}`); }
  catch (e) { $("#kg-kartlar").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; return; }

  const grupOf = (i) => D.kirli.satirlar[i] || veri.departmanlar[i].varsayilan;
  const kur = (v) => {
    veri = v;
    const gruplar = v.departmanlar.map((d) => d.grup);
    D.kirli = { sekme: "Kadro Grupları", satirlar: gruplar, ilk: JSON.stringify(gruplar), hatalar: [], ciz, ozelKaydet: kaydet };
    ciz(); kaydetCubugu();
  };
  const kaydet = async () => {
    const k = D.kirli, ilk = JSON.parse(k.ilk);
    const atamalar = veri.departmanlar.map((d, i) => ({ departman: d.departman, grup: k.satirlar[i] }))
      .filter((a, i) => a.departman && a.grup !== ilk[i]);
    try { kur(await api("/api/kadro-gruplari", { gun: D.tarih, atamalar })); toast("Kadro grupları kaydedildi."); }
    catch (e) { toast(e.hata, true); kaydetCubugu(); }
  };
  const tasi = (i, grup) => { D.kirli.satirlar[i] = grup; ciz(); kaydetCubugu(); };

  function ciz() {
    menuKapat();
    const ozet = new Map();
    veri.departmanlar.forEach((d, i) => {
      const g = grupOf(i), o = ozet.get(g) || { kadrolu: 0, mevsimlik: 0, deps: [] };
      o.kadrolu += d.kadrolu; o.mevsimlik += d.mevsimlik; o.deps.push(i);
      ozet.set(g, o);
    });
    const gruplar = [...ozet].sort((a, b) => b[1].kadrolu - a[1].kadrolu || b[1].mevsimlik - a[1].mevsimlik || a[0].localeCompare(b[0], "tr"));
    const top = gruplar.reduce((t, [, o]) => t + o.kadrolu + o.mevsimlik, 0);
    const elle = veri.departmanlar.filter((d, i) => d.duzenlenebilir && trNorm(grupOf(i)) !== trNorm(d.varsayilan)).length;
    $("#kg-ust").innerHTML = `<span><b>${gruplar.length}</b> grup</span><span><b>${top}</b> kişi</span>
      <span>${elle ? `<b>${elle}</b> departman elle taşındı` : "Tümü varsayılan gruplarında"}</span>
      <span class="aciklama">${esc(veri.gun)} verisine göre</span>`;
    const etiket = (i) => {
      const d = veri.departmanlar[i], tasindi = d.duzenlenebilir && trNorm(grupOf(i)) !== trNorm(d.varsayilan);
      return `<span class="kg-dep ${tasindi ? "tasindi" : ""} ${d.duzenlenebilir ? "" : "sabit"}" ${d.duzenlenebilir ? `draggable="true" data-i="${i}"` : ""}
        title="${d.duzenlenebilir ? (tasindi ? `Varsayılan grubu: ${esc(d.varsayilan)}` : "Başka bir karta sürükleyin") : "Departmanı bilinmeyen kişiler taşınamaz"}">
        ${d.duzenlenebilir ? '<span class="tutamak">⋮⋮</span>' : ""}<span class="ad">${esc(d.departman || "Departmanı bilinmeyen")}</span>
        <span class="say">${d.kadrolu + d.mevsimlik}</span>
        ${d.duzenlenebilir ? `<button class="kg-menu-btn" data-menu="${i}" title="Taşı / ayır">▾</button>` : ""}</span>`;
    };
    $("#kg-kartlar").innerHTML = gruplar.map(([g, o]) => `
      <div class="kart kg-kart" data-grup="${esc(g)}">
        <div class="kg-kart-bas"><div><h3>${esc(g)}</h3>
          <div class="aciklama">${o.kadrolu} kadrolu · ${o.mevsimlik} mevsimlik</div></div>
          <div class="kg-toplam">${o.kadrolu + o.mevsimlik}</div>
          ${o.deps.some((i) => veri.departmanlar[i].duzenlenebilir) ? `<button class="ikon-btn kg-kalem" data-yenidenadlandir="${esc(g)}" title="Grubun adını değiştir"><svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4"/></svg></button>` : ""}
        </div>
        <div class="kg-depler">${o.deps.map(etiket).join("")}</div>
      </div>`).join("") + `
      <div class="kg-kart kg-yeni" data-yeni="1">${IKON.arti}<b>Yeni grup</b><span class="aciklama">Ayrı göstermek istediğiniz departmanı buraya bırakın</span></div>`;
  }

  // ---- ▾ menüsü
  function menuKapat() { $("#kg-menu")?.remove(); }
  function menuAc(i, btn) {
    menuKapat();
    const d = veri.departmanlar[i], simdiki = grupOf(i);
    const digerler = [...new Set(veri.departmanlar.map((_, j) => grupOf(j)))].filter((g) => g !== simdiki).sort((a, b) => a.localeCompare(b, "tr"));
    const m = document.createElement("div");
    m.id = "kg-menu"; m.className = "kg-menu";
    m.innerHTML = `<div class="kg-menu-bas">${esc(d.departman)}</div>
      <button data-ayri="1">${IKON.arti}Ayrı grup yap…</button>
      ${trNorm(simdiki) !== trNorm(d.varsayilan) ? `<button data-varsayilan="1">${IKON.yenile}Varsayılana dön (${esc(d.varsayilan)})</button>` : ""}
      <div class="kg-menu-ara">Şu gruba taşı</div>
      ${digerler.map((g) => `<button data-hedef="${esc(g)}">${esc(g)}</button>`).join("")}`;
    document.body.append(m);
    const r = btn.getBoundingClientRect();
    m.style.left = `${Math.min(r.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - m.offsetWidth - 12)}px`;
    m.style.top = `${r.bottom + window.scrollY + 4}px`;
    m.onclick = async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.hedef) tasi(i, b.dataset.hedef);
      else if (b.dataset.varsayilan) tasi(i, d.varsayilan);
      else if (b.dataset.ayri) { menuKapat(); const ad = await adSor("Ayrı grup", `${d.departman} hangi adla gösterilsin?`, d.departman); if (ad) tasi(i, ad); }
    };
  }

  // ---- olaylar (yalnızca bu sayfanın alanında)
  const alan = $("#kg-kartlar");
  alan.onclick = async (e) => {
    const mb = e.target.closest("[data-menu]");
    if (mb) { e.stopPropagation(); return $("#kg-menu") && $("#kg-menu").dataset.i === mb.dataset.menu ? menuKapat() : (menuAc(+mb.dataset.menu, mb), $("#kg-menu").dataset.i = mb.dataset.menu); }
    const kb = e.target.closest("[data-yenidenadlandir]");
    if (kb) {
      const eski = kb.dataset.yenidenadlandir, yeni = await adSor("Grubun adı", "Bu gruptaki tüm departmanlar yeni adla gösterilir.", eski);
      if (yeni && yeni !== eski) { veri.departmanlar.forEach((d, i) => { if (d.duzenlenebilir && grupOf(i) === eski) D.kirli.satirlar[i] = yeni; }); ciz(); kaydetCubugu(); }
    }
  };
  document.addEventListener("click", (e) => { if (!e.target.closest("#kg-menu")) menuKapat(); });
  let surukle = null;
  alan.ondragstart = (e) => {
    const t = e.target.closest("[data-i]");
    if (!t) return;
    surukle = +t.dataset.i;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", t.dataset.i);
    t.classList.add("suruklenen"); alan.classList.add("surukleniyor"); menuKapat();
  };
  alan.ondragend = () => { surukle = null; alan.classList.remove("surukleniyor"); alan.querySelectorAll(".suruklenen,.hedef").forEach((x) => x.classList.remove("suruklenen", "hedef")); };
  alan.ondragover = (e) => {
    const kart = e.target.closest(".kg-kart");
    if (surukle === null || !kart || kart.dataset.grup === grupOf(surukle)) return;
    e.preventDefault(); e.dataTransfer.dropEffect = "move";
    alan.querySelectorAll(".hedef").forEach((x) => x !== kart && x.classList.remove("hedef"));
    kart.classList.add("hedef");
  };
  alan.ondragleave = (e) => { const kart = e.target.closest(".kg-kart"); if (kart && !kart.contains(e.relatedTarget)) kart.classList.remove("hedef"); };
  alan.ondrop = async (e) => {
    const kart = e.target.closest(".kg-kart"), i = surukle;
    if (i === null || !kart) return;
    e.preventDefault();
    if (kart.dataset.yeni) {
      const d = veri.departmanlar[i], ad = await adSor("Yeni grup", `${d.departman} hangi adla ayrı gösterilsin?`, d.departman);
      if (ad) tasi(i, ad); else ciz();
    } else tasi(i, kart.dataset.grup);
  };
  $("#kg-sifirla").onclick = async () => {
    if (!veri || !(await onayla("Tümü varsayılana dönsün mü?", "Elle yapılan tüm birleştirme ve ayırmalar kaldırılır. Kaydet'e basana kadar dosyaya yazılmaz.", "Varsayılana döndür"))) return;
    veri.departmanlar.forEach((d, i) => { if (d.duzenlenebilir) D.kirli.satirlar[i] = d.varsayilan; });
    ciz(); kaydetCubugu();
  };
  kur(veri);
}

// ------------------------------------------------------------------ AYARLAR
async function ayarSayfasi() {
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Ayarlar</div><h1>Klasörler ve otomatik çalışma</h1></div></div>
    <div class="izgara-2">
      <div class="kart"><div class="kart-baslik"><h2>Klasörler ve varsayılanlar</h2></div><div class="kart-ic" id="a-genel"><div class="iskelet"></div></div></div>
      <div class="yigin">
        <div class="kart"><div class="kart-baslik"><h2>Otomatik çalışma</h2></div><div class="kart-ic" id="a-gorev"><div class="iskelet"></div></div></div>
        <div class="kart"><div class="kart-baslik"><h2>Ayarlar dosyası</h2></div><div class="kart-ic" id="a-dosya"><div class="iskelet"></div></div></div>
        <div class="kart"><div class="kart-baslik"><h2>Güncelleme</h2></div><div class="kart-ic" id="a-guncelleme"><div class="iskelet"></div></div></div>
      </div></div>`;
  genelForm();
  gorevKarti();
  guncellemeKarti();
  const b = await api("/api/baslangic");
  $("#a-dosya").innerHTML = `<div class="yol">${esc(b.ayarlar_yolu)}</div>
    <p class="aciklama">İstisnalar ve düzeltmeler bu Excel dosyasında saklanır. Excel'de açıkken uygulama kaydedemez.</p>
    <div class="eylemler"><button class="btn btn-ikincil" id="a-ac">${IKON.excel}Excel'de aç</button>
      <button class="btn btn-sade" id="a-degis">Farklı dosya seç</button>
      <span style="flex:1"></span><button class="btn btn-tehlike" id="a-kapat">${IKON.kapat}Uygulamayı kapat</button></div>`;
  $("#a-ac").onclick = () => api("/api/ac", { hedef: "ayarlar" }).catch((e) => toast(e.hata, true));
  $("#a-degis").onclick = () => kurulum(b.ayarlar_yolu);
  $("#a-kapat").onclick = async () => {
    if (!(await onayla("Uygulama kapatılsın mı?", "Arka planda çalışan puantaj uygulaması durdurulur. Tekrar açmak için masaüstündeki Puantaj simgesine çift tıklayın.", "Kapat", true))) return;
    await api("/api/kapat", {}).catch(() => {});
    document.body.innerHTML = `<div class="kurulum"><div class="kart" style="text-align:center"><img src="logo-acik-zemin.png" alt="Zeytursan" style="margin:0 auto 20px">
      <h1>Uygulama kapatıldı</h1><p class="aciklama">Bu sekmeyi kapatabilirsiniz.</p></div></div>`;
  };
}

async function genelForm() {
  const kap = $("#a-genel");
  const v = await api("/api/tablo?sekme=Genel");
  const deger = Object.fromEntries(v.satirlar.map((s) => [s[0], s[1]]));
  const KADRO = "Devamsızlığa Dahil Olmayan Kadrolar";
  let kadrolar = [];
  try { kadrolar = await api("/api/kadro-adlari"); } catch { kadrolar = ["Stajyer"]; }
  const secili = new Set(String(deger[KADRO] || "Stajyer").split(",").map((x) => trNorm(x)).filter((x) => x && x !== "YOK"));
  kadrolar = [...new Set([...kadrolar, ...String(deger[KADRO] || "").split(",").map((x) => x.trim()).filter((x) => x && trNorm(x) !== "YOK")])];
  const kadroAlani = (g) => `<div class="alan tam">${esc(g.ayar)} <span class="ipucu">Narsoft'taki kadro türlerinden devamsızlığa ve personel sayısına dahil edilmeyecek olanları seçin.</span>
    <div class="cip-liste">${kadrolar.map((k) => `<label class="cip"><input type="checkbox" data-kadro="${esc(k)}" ${secili.has(trNorm(k)) ? "checked" : ""}><span>${esc(k)}</span></label>`).join("")}</div>
    <input type="hidden" name="${esc(g.ayar)}"></div>`;
  // Ay Klasörü / Çıktı Klasörü bağlantısı kaldırılabilir: boş = uygulama klasörü kendisi bulur (Ana Klasör zorunludur)
  const KALDIRILABILIR = new Set(["Ay Klasörü", "Çıktı Klasörü"]);
  // Evet/Hayır ayarları yazılmaz, seçilir (İK isteği 30.12.2026)
  const evetHayir = (g) => {
    const v = trNorm(String(deger[g.ayar] ?? "").trim() || g.varsayilan || "Hayır") === "EVET" ? "Evet" : "Hayır";
    return `<label class="alan">${esc(g.ayar)} <span class="ipucu">${esc(g.aciklama)}</span>
      <select name="${esc(g.ayar)}">${["Evet", "Hayır"].map((x) => `<option ${x === v ? "selected" : ""}>${x}</option>`).join("")}</select></label>`;
  };
  const alan = (g, i) => {
    if (g.evet_hayir) return evetHayir(g);
    const input = `<input name="${esc(g.ayar)}" value="${esc(deger[g.ayar] ?? "")}" placeholder="${esc(g.varsayilan || "")}" ${/Sayısı|Eşiği/.test(g.ayar) ? 'inputmode="numeric"' : ""}>`;
    return `<label class="alan ${i < 3 ? "tam" : ""}">${esc(g.ayar)} <span class="ipucu">${esc(g.aciklama)}</span>
      ${KALDIRILABILIR.has(g.ayar) ? `<span class="klasor-satir">${input}<button type="button" class="btn btn-sade" data-kaldir="${esc(g.ayar)}"
        title="Bağlı klasörü kaldır; boş bırakılınca uygulama klasörü kendisi bulur">Bağlantıyı kaldır</button></span>` : input}</label>`;
  };
  kap.innerHTML = `<form id="a-form">
    ${String(deger["Ay Klasörü"] || "").trim() ? `<div class="uyari dikkat" id="a-ay-uyari">${IKON.uyari}<div><b>Ay klasörü sabitlenmiş:</b> ${esc(deger["Ay Klasörü"])}.
      Her ayın Narsoft dosyaları bu klasöre gider ve yeni ay klasörü kullanılmaz. Normalde boş olmalı; "Bağlantıyı kaldır" deyip kaydedin.</div></div>` : ""}
    <div class="form-izgara">
    ${D.meta.genel.map((g, i) => g.ayar === KADRO ? kadroAlani(g) : alan(g, i)).join("")}
    </div><div id="a-hata" style="margin-top:14px"></div>
    <button class="btn btn-ana" style="margin-top:4px">${IKON.tamam}Kaydet</button></form>`;
  kap.querySelectorAll("[data-kaldir]").forEach((b) => (b.onclick = () => {
    const inp = b.parentElement.querySelector("input");
    if (!inp.value.trim()) return toast(`${b.dataset.kaldir} zaten bağlı değil (otomatik).`);
    inp.value = "";
    inp.dispatchEvent(new Event("input"));
    toast(`${b.dataset.kaldir} bağlantısı kaldırıldı. Geçerli olması için Kaydet'e basın.`);
  }));
  $("#a-form").onsubmit = async (e) => {
    e.preventDefault();
    const isaretli = [...e.target.querySelectorAll("[data-kadro]:checked")].map((c) => c.dataset.kadro);
    e.target.elements[KADRO].value = isaretli.length ? isaretli.join(", ") : "Yok";
    const degerler = Object.fromEntries(new FormData(e.target));
    try {
      await api("/api/genel", { degerler });
      $("#a-hata").innerHTML = "";
      toast("Ayarlar kaydedildi.");
      adlariYukle();
      genelForm();  // sabit ay klasörü uyarısı güncellensin
    } catch (h) {
      $("#a-hata").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${(h.hatalar || [h.hata]).map(esc).join("<br>")}</div></div>`;
    }
  };
}

// Güncelleme: GitHub'da yayınlanan yeni sürümü indirir, eski kodu yedekler, uygulamayı yeniden başlatır
async function guncellemeKarti() {
  const kap = $("#a-guncelleme");
  let g;
  try { g = await api("/api/guncelleme"); } catch (e) { kap.innerHTML = `<p class="aciklama">${esc(e.hata || "Sürüm bilgisi okunamadı.")}</p>`; return; }
  const geri = g.yedekler[0];
  kap.innerHTML = `<div class="durum-satiri acik"><span class="isik"></span>Kullanılan sürüm: <b>&nbsp;${esc(g.surum)}</b></div>
    <div class="eylemler"><button class="btn btn-ana" id="gu-denetle">Güncellemeleri denetle</button>
      ${geri ? `<button class="btn btn-sade" id="gu-geri">Önceki sürüme dön (${esc(geri.surum)})</button>` : ""}</div>
    <div id="gu-sonuc"></div>
    <p class="aciklama">Güncelleme yalnızca uygulamanın kodunu değiştirir. Ayarlar dosyası, istisnalar ve notlar olduğu gibi kalır.
      Eski sürüm yedeklenir; sorun olursa "Önceki sürüme dön" ile geri alınır. İnternet bağlantısı gerekir.</p>
    ${g.gelistirme ? `<p class="aciklama">Bu, geliştirme klasörü: denetleyebilirsiniz ama güncelleme burada uygulanmaz.</p>` : ""}`;
  $("#gu-denetle").onclick = async (e) => {
    const b = e.currentTarget, sonuc = $("#gu-sonuc");
    b.disabled = true; b.textContent = "Denetleniyor…";
    try {
      const d = await api("/api/guncelleme/denetle", {});
      if (d.guncel) { sonuc.innerHTML = `<p class="aciklama"><b>Uygulama güncel.</b> Yeni bir sürüm yok.</p>`; return; }
      const y = d.yeni;
      sonuc.innerHTML = `<div class="gu-yeni"><div><b>Yeni sürüm: ${esc(y.surum)}</b>${y.tarih ? ` · ${esc(tarihTR(y.tarih))}` : ""}</div>
        ${y.notlar ? `<div class="gu-notlar">${esc(y.notlar)}</div>` : ""}
        <button class="btn btn-ana" id="gu-uygula">Güncelle</button></div>`;
      $("#gu-uygula").onclick = () => guncellemeUygula("/api/guncelleme/uygula", `Sürüm ${y.surum} kurulsun mu?`,
        "Yeni sürüm indirilir, eski sürüm yedeklenir ve uygulama birkaç saniye içinde yeniden başlar.", "Güncelle");
    } catch (h) { sonuc.innerHTML = `<p class="aciklama" style="color:var(--kirmizi,#b42318)">${esc(h.hata || "Denetlenemedi.")}</p>`; }
    finally { b.disabled = false; b.textContent = "Güncellemeleri denetle"; }
  };
  const gb = $("#gu-geri");
  if (gb) gb.onclick = () => guncellemeUygula("/api/guncelleme/geri-al", `Sürüm ${geri.surum}'a dönülsün mü?`,
    "Şu anki sürüm yedeklenir, önceki sürüm geri yüklenir ve uygulama yeniden başlar.", "Geri dön");
}

function tarihTR(iso) { const [y, a, g] = iso.split("-"); return `${g}.${a}.${y}`; }

async function guncellemeUygula(yol, baslik, metin, evet) {
  if (!(await onayla(baslik, metin, evet))) return;
  const perde = document.createElement("div");
  perde.className = "perde";
  perde.innerHTML = `<div class="pencere"><h3>Lütfen bekleyin</h3><p id="gu-durum">İşlem yapılıyor…</p></div>`;
  document.body.appendChild(perde);
  let sonuc;
  try { sonuc = await api(yol, {}); }
  catch (e) { perde.remove(); return toast(e.hata || "İşlem yapılamadı.", true); }
  $("#gu-durum").textContent = `Sürüm ${sonuc.surum} kuruldu. Uygulama yeniden başlıyor…`;
  await new Promise((r) => setTimeout(r, 1500));
  for (let i = 0; i < 60; i++) {  // en fazla ~60 sn bekle
    try { const g = await fetch("/api/guncelleme").then((y) => y.json()); if (g.surum === sonuc.surum) return location.reload(); } catch (e) { /* henüz açılmadı */ }
    await new Promise((r) => setTimeout(r, 1000));
  }
  $("#gu-durum").textContent = "Uygulama kendiliğinden açılmadı. Masaüstündeki Puantaj simgesiyle yeniden açın.";
}

async function gorevKarti(veri) {
  const kap = $("#a-gorev");
  const g = veri || (await api("/api/gorev"));
  if (g.tasinabilir) {
    kap.innerHTML = `<div class="durum-satiri"><span class="isik"></span>Flash'tan çalışıyor: otomatik görev kapalı</div>
      <p class="aciklama">${esc(g.tasinabilir_mesaj)} Raporu her gün <b>Günlük Rapor</b> sayfasından oluşturabilirsiniz.</p>`;
    return;
  }
  kap.innerHTML = `<div class="durum-satiri ${g.var ? "acik" : ""}"><span class="isik"></span>
      ${g.var ? `Kurulu: rapor her gün ${esc(g.saat)}'da otomatik oluşturulur` : "Otomatik görev kurulu değil"}</div>
    <div class="kontrol"><label class="alan">Her gün şu saatte<input type="time" id="g-saat" value="${esc(g.saat)}" step="300"></label>
      <button class="btn btn-ana" id="g-kur">${g.var ? "Saati güncelle" : "Görevi kur"}</button>
      ${g.var ? `<button class="btn btn-tehlike" id="g-kaldir">Görevi kaldır</button>` : ""}</div>
    <p class="aciklama">Bilgisayar o saatte açık ve kullanıcı oturumu açık olmalıdır. Aynı tarihli rapor varsa otomatik görev üzerine yazmaz.</p>
    ${g.gunluk.length ? `<div class="ipucu" style="margin:14px 0 6px;font-weight:600">Son otomatik çalışmalar</div><div class="gunluk">${g.gunluk.map(esc).join("\n")}</div>` : ""}`;
  $("#g-kur").onclick = async () => {
    try { gorevKarti(await api("/api/gorev", { islem: "kur", saat: $("#g-saat").value })); toast("Otomatik görev kaydedildi."); }
    catch (e) { toast(e.hata, true); }
  };
  const k = $("#g-kaldir");
  if (k) k.onclick = async () => {
    try { gorevKarti(await api("/api/gorev", { islem: "kaldir" })); toast("Otomatik görev kaldırıldı."); }
    catch (e) { toast(e.hata, true); }
  };
}

basla().catch((e) => {
  document.body.innerHTML = `<div class="kurulum"><div class="kart"><img src="logo-acik-zemin.png" alt="Zeytursan">
    <div class="uyari hata">${IKON.uyari}<div>${esc(e.hata || e)}</div></div></div></div>`;
});

// ------------------------------------------------------------------ İK PANOSU
// Rapor dosyası üretmeden canlı pano (ECharts, yerel dosya: echarts.min.js — internet gerekmez).
const P = { veri: null, tarih: null, grup: null, dep: null, ara: "", eksi: false, sira: "kalan", liste: "yuksek", grafikler: [],
  durumGorunum: "grup", lsekme: "gelen", lvardiya: null, ldep: "", lara: "", hsGun: null, okGun: null, okSekme: "devamsiz", mailAcik: false, izinForm: null };
// Doğrulanmış palet (dataviz validate_palette.js): kadrolu/mevsimlik ve durum renkleri
const RENK = { kadrolu: "#3F7A1F", mevsimlik: "#7FB23A", iceride: "#3F7A1F", cikti: "#B5C4A8", henuz: "#2E86C1",
  devamsiz: "#C0392B", izinli: "#8E44AD", murekkep: "#1A331C", soluk: "#5B6B5B", cizgi: "#E3E9DC" };
const YAZI = '"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif';
const sayiTr = (n) => Number(n).toLocaleString("tr-TR", { maximumFractionDigits: 1 });

function grafikKur(id, secenek, tikla) {
  const el = document.getElementById(id);
  if (!el || !window.echarts) return null;
  const g = echarts.init(el, null, { renderer: "svg" });
  g.setOption({ textStyle: { fontFamily: YAZI, color: RENK.murekkep }, animationDuration: 700,
    animation: !/Headless/.test(navigator.userAgent), // ekran görüntüsü testlerinde animasyon beklenmez
    tooltip: { backgroundColor: "#fff", borderColor: RENK.cizgi, textStyle: { color: RENK.murekkep, fontFamily: YAZI, fontSize: 12.5 },
      extraCssText: "box-shadow:0 6px 24px rgba(26,51,28,.14);border-radius:10px;padding:10px 12px;" }, ...secenek });
  if (tikla) g.on("click", tikla);
  P.grafikler.push(g);
  return g;
}
window.addEventListener("resize", () => P.grafikler.forEach((g) => g.resize()));

async function panoSayfasi() {
  P.tarih ??= D.bugun;
  $("#sayfa").innerHTML = `
    <div class="pano-bant">
      <div><div class="ust-etiket">İK Panosu</div><h1>Personel ve İzin Panosu</h1>
        <div class="bant-alt" id="p-bant-alt">Yükleniyor…</div></div>
      <div class="pano-kontrol"><label class="alan">Tarih<input type="date" id="p-tarih" value="${P.tarih}"></label>
        <button class="btn btn-ikincil" id="p-yenile">${IKON.yenile}Yenile</button>
        <a class="btn btn-ikincil" href="#dosyalar">${IKON.indir}Dosya yükle</a>
        <button class="btn btn-ana" id="p-belge">${IKON.excel}Rapor belgesi (PDF)</button></div></div>
    <div id="p-icerik"><div class="kpiler">${'<div class="iskelet"></div>'.repeat(4)}</div></div>`;
  $("#p-tarih").onchange = (e) => { P.tarih = e.target.value || D.bugun; panoYukle(); };
  $("#p-yenile").onclick = panoYukle;
  $("#p-belge").onclick = (e) => belgeOlustur(P.veri?.iso || P.tarih, null, e.currentTarget);
  panoYukle();
}

async function panoYukle() {
  try { P.veri = await api(`/api/pano?gun=${P.tarih}`); }
  catch (e) {
    P.veri = null;
    $("#p-bant-alt").textContent = "";
    $("#p-icerik").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}<br><a href="#dosyalar">Dosyalar sayfasından eksik dosyayı yükleyin →</a></div></div>`;
    return;
  }
  panoCiz();
}

function panoCiz() {
  const v = P.veri;
  if (!$("#p-icerik") || !v) return;
  P.grafikler.forEach((g) => g.dispose());
  P.grafikler = [];
  const kalan = v.izin_departman.reduce((t, d) => t + d.kalan, 0), eksi = v.izin_departman.reduce((t, d) => t + d.eksi, 0);
  const izinVar = v.izin_kisiler.length > 0;
  P.dep = v.izin_departman.some((d) => d.departman === P.dep) ? P.dep : v.izin_departman[0]?.departman;
  const eksik = v.dosyalar.filter((d) => !d.ad && !(d.tur === "narsoft" && v.gun !== v.istenen));
  $("#p-bant-alt").innerHTML = `${esc(v.gun)} ${esc(v.gun_adi)} · Narsoft verisi saat ${esc(v.saat)} itibarıyla`;
  const kutu = (sinif, etiket, deger, alt, ikon) => `<div class="pkpi ${sinif}"><div class="pkpi-ust"><span>${etiket}</span>${ikon}</div>
    <div class="pkpi-deger">${deger}</div><div class="pkpi-alt">${alt}</div></div>`;
  $("#p-icerik").innerHTML = `
    ${v.gun !== v.istenen ? `<div class="uyari dikkat">${IKON.bilgi}<div>${esc(v.istenen)} tarihli Narsoft verisi yok; en yakın gün <b>${esc(v.gun)} ${esc(v.gun_adi)}</b> gösteriliyor. <a href="#dosyalar">Bugünün dosyasını yükle →</a></div></div>` : ""}
    ${eksik.length ? `<div class="uyari dikkat">${IKON.uyari}<div>${eksik.map((d) => `<b>${esc(d.etiket)}</b>`).join(", ")} yüklenmedi. <a href="#dosyalar">Dosyalar sayfasından yükleyin →</a></div></div>` : ""}
    ${(v.plan_notlari || []).length ? `<div class="uyari dikkat" id="p-plan-notu">${IKON.uyari}<div><b>Vardiya listesinde izin/rapor yazan ${v.plan_notlari.length} kişinin Narsoft'ta kodu yok</b>, puantaja göre değerlendirildi:
      ${v.plan_notlari.map((n) => `${esc(n.ad)} (“${esc(n.metin)}”)`).join(", ")}. Doğruysa Günün Notları'na aktarıp kaydedin.
      <button class="btn btn-ikincil" id="p-plan-aktar" style="margin-left:8px">Günün Notları'na aktar</button></div></div>` : ""}
    <div class="pkpiler">
      ${kutu("koyu", "Toplam personel", v.toplam, `Kadrolu <b>${v.kadrolu}</b> · Mevsimlik <b>${v.mevsimlik}</b>`, IKON.kisiler)}
      ${kutu("acik", "Mevsimlik personel", v.mevsimlik, `Toplamın <b>%${v.toplam ? Math.round((v.mevsimlik / v.toplam) * 100) : 0}</b>'i`, IKON.yaprak)}
      ${kutu("", "Bugün içeride", v.iceride, `Toplamın <b>%${v.toplam ? Math.round((v.iceride / v.toplam) * 100) : 0}</b>'i`, IKON.giris)}
      ${kutu("kirmizi", "Devamsız", v.devamsiz, v.henuz ? `${v.henuz} kişinin vardiyası henüz başlamadı` : "Vardiyası başlamış, kartı yok", IKON.uyari)}
      ${kutu("mor", "İzinli / raporlu", v.izinli, "Bugün", IKON.bilgi)}
      ${kutu("", "Kalan yıllık izin", izinVar ? `${sayiTr(kalan)}<small>gün</small>` : "–", izinVar ? `${v.izin_kisiler.length} mavi yaka · <b class="k">${eksi} eksi bakiye</b>` : "İzin raporu yüklenmedi", IKON.yaprak)}
    </div>

    <section class="pkart pbi-kart"><header><div><h2>Departman (Grup) Aktif Çalışan Kişi Sayıları</h2><p>Power BI ekranının aynısı · bir gruba tıklayınca kişiler listelenir</p></div>
        <div class="lejant"><button class="mini-btn" id="p-pbi-indir" title="Power BI'daki görünümle aynı görsel">${IKON.indir}PNG indir</button><button class="mini-btn" id="p-pbi-kopyala" title="E-postaya yapıştırmak için">Kopyala</button></div></header>
      <div class="grafik" id="g-kadro" style="margin:0 auto 16px;padding:0"></div>
      <div id="p-grup-liste"></div></section>

    <div class="pizgara bir-bir">
      <section class="pkart"><header><div><h2>Bugünün Durumu</h2><p>Saat ${esc(v.saat)} itibarıyla · ${P.durumGorunum === "grup" ? "departman gruplarına" : "departmanlara"} göre</p></div>
        <div class="gecis" id="p-durum-gecis"><button data-g="grup">Grup</button><button data-g="departman">Departman</button></div></header>
        <div class="grafik" id="g-durum"></div></section>
      <section class="pkart"><header><div><h2>Vardiya Özeti</h2><p>Vardiyaya tıklayınca aşağıdaki liste o vardiyaya süzülür</p></div></header>
        <div class="grafik" id="g-vardiya"></div></section>
    </div>

    <section class="pkart" id="p-liste-kart"><header><div><h2>Bugünün Personel Listesi</h2><p>Giriş-çıkış saatleriyle; vardiya, departman ve isimle süzülebilir</p></div></header>
      <div id="p-personel"></div></section>

    <div id="p-hafta-sonu"></div>

    <div id="p-onceki"></div>

    <section class="pkart"><header><div><h2>Günlük Devam</h2><p>Narsoft dosyasındaki günler${v.trend.some((t) => t.kismi) ? " · son gün anlık" : ""}</p></div></header>
      <div class="grafik" id="g-trend" style="height:260px"></div></section>

    <div class="pizgara bir-bir">
      <section class="pkart"><header><div><h2>Bu Ay: Günlük Devamsızlık Oranı</h2>
        <p>${v.aylik.rapor_gunu} rapor günü · ortalama %${String(v.aylik.oran).replace(".", ",")} · üretilmiş günlük raporlardan</p></div></header>
        <div class="grafik" id="g-ay" style="height:240px"></div>
        <div class="ay-tablo">${tablo(["Departman", "Kişi-gün", "Devamsız", "İzinli", "Oran"],
          v.aylik.departmanlar.filter((d) => d.devamsiz || d.izinli).slice(0, 8).map((d) => `<tr><td><b>${esc(d.departman)}</b></td><td class="sayi">${d.gun}</td>
            <td class="sayi">${d.devamsiz}</td><td class="sayi">${d.izinli}</td><td class="sayi"><span class="bakiye-rozet ${d.oran >= 10 ? "eksi" : ""}">%${String(d.oran).replace(".", ",")}</span></td></tr>`),
          "Bu ay devamsızlık yok.")}</div></section>
      <section class="pkart"><header><div><h2>İK Takip Listesi</h2>
        <p>Üst üste devamsızlık, ayda 3+ gün devamsızlık, uzun süreli rapor, eksi bakiyede izin · hatırlatma listesidir</p></div>
        <span class="rozet ${v.takip.length ? "r-devamsiz" : "r-mevcut"}">${v.takip.length} kişi</span></header>
        ${v.takip.length ? `<ul class="takip">${v.takip.map((x) => `<li class="sv${x.seviye}"><span class="takip-ikon">${x.seviye === 3 ? IKON.uyari : IKON.bilgi}</span>
          <div><b>${esc(x.ad)}</b><small>${esc(x.departman)}</small></div><div class="takip-baslik">${esc(x.baslik)}<small>${esc(x.ayrinti)}</small></div></li>`).join("")}</ul>`
          : `<div style="padding:8px 22px 22px">${bosMesaj("Takip gerektiren durum yok.")}</div>`}
        ${v.aylik.en_cok_devamsiz.length ? `<h3 class="alt-baslik" style="margin-top:14px">Bu ay en çok devamsız</h3><ol class="ozet-liste">${v.aylik.en_cok_devamsiz.slice(0, 6).map((k) =>
          `<li><span>${esc(k.ad)}<small>${esc(k.departman)} · ${esc(k.tarihler.join(", "))}</small></span><span class="bakiye-rozet eksi">${k.gun} gün</span></li>`).join("")}</ol>` : ""}</section>
    </div>

    <section class="pkart"><header><div><h2>Mavi Yaka Yıllık İzin Bakiyeleri</h2>
      <p>${v.izin_kaynagi ? `Kaynak: ${esc(v.izin_kaynagi)} · Departmana tıklayınca kişi listesi açılır` : "Yıllık izin raporu yüklenmedi"}</p></div>
      ${izinVar ? `<div class="lejant"><button class="btn btn-ikincil" id="p-yapistir-ac">${IKON.excel}Excel'den izin yapıştır</button></div>` : ""}</header>
      ${izinVar ? `<div id="p-yapistir"></div>${izinBelirsizKutusu(v)}<div class="pizgara izin-izgara">
        <div><h3 class="alt-baslik">Departman bazında kalan gün</h3><div class="grafik" id="g-izin-dep" style="height:${Math.max(280, v.izin_departman.length * 30 + 30)}px"></div></div>
        <div><h3 class="alt-baslik">Bakiye dağılımı (kişi)</h3><div class="grafik" id="g-izin-dagilim" style="height:280px"></div>
          <div class="liste-sekme" id="p-liste-sekme"><button data-l="yuksek">En yüksek bakiye</button><button data-l="eksi">Eksi bakiyeliler</button></div>
          <div id="p-ozet-liste"></div></div>
      </div>
      <div class="izin-detay" id="p-kisiler">${kisiTablosu()}</div>`
      : `<div style="padding:22px">${bosMesaj("Yıllık izin raporu yüklenmedi.")}<p style="text-align:center"><a class="btn btn-ana" href="#dosyalar">${IKON.indir}Dosyalar sayfasına git</a></p></div>`}</section>`;
  kadroGrafigi(v); durumGrafigi(v); vardiyaGrafigi(v); trendGrafigi(v); ayGrafigi(v);
  personelCiz(); haftaSonuCiz(); oncekiGunCiz();
  document.querySelectorAll("#p-durum-gecis button").forEach((b) => b.classList.toggle("aktif", b.dataset.g === P.durumGorunum));
  $("#p-durum-gecis").onclick = (e) => { const b = e.target.closest("[data-g]"); if (b && b.dataset.g !== P.durumGorunum) { P.durumGorunum = b.dataset.g; panoCiz(); } };
  if (izinVar) { izinDepGrafigi(v); dagilimGrafigi(v); ozetListe(); kisiOlaylari();
    $("#p-liste-sekme").onclick = (e) => { const b = e.target.closest("[data-l]"); if (b) { P.liste = b.dataset.l; ozetListe(); } }; }
  grupListesiCiz();
  $("#p-yapistir-ac")?.addEventListener("click", izinYapistir);
  document.querySelectorAll("[data-dahil]").forEach((b) => (b.onclick = async () => {
    const r = (v.izin_hareket_kayitlari || []).find((x) => String(x.no) === b.dataset.no);
    try { await api("/api/izin-hareket-dahil", { no: r.no, satir: r.satir, deger: b.dataset.dahil });
      toast(b.dataset.dahil === "EVET" ? "Excel'de var olarak işaretlendi, tekrar düşülmeyecek." : "Bakiyeden düşülecek."); await panoYukle(); }
    catch (e) { toast(e.hata || "Kaydedilemedi.", true); }
  }));
  const planAktar = $("#p-plan-aktar");
  if (planAktar) planAktar.onclick = () => { D.notAktar = v.plan_notlari; D.tarih = v.iso || D.tarih; location.hash = "#notlar"; };
  $("#p-pbi-indir").onclick = () => powerBiGorseli(v, "indir");
  $("#p-pbi-kopyala").onclick = () => powerBiGorseli(v, "kopyala");
}

// ----- Power BI "Departman (Grup) Aktif Çalışan Kişi Sayıları" görselinin aynısı (PNG indir / panoya kopyala)
// PBI, PBI_G, pbiYukseklik ve pbiSecenek pbi_grafik.js dosyasındadır (PDF belgesiyle ortak).

async function powerBiGorseli(v, islem) {
  if (!window.echarts) return toast("Grafik kütüphanesi yüklenemedi.", true);
  const G = PBI_G, Y = pbiYukseklik(v.kadro.length);
  const kap = document.createElement("div");
  kap.style.cssText = `position:fixed;left:-10000px;top:0;width:${G}px;height:${Y}px`;
  document.body.append(kap);
  const g = echarts.init(kap, null, { renderer: "canvas", width: G, height: Y });
  g.setOption({ ...pbiSecenek(v, 1), animation: false, backgroundColor: "#fff" });
  const url = g.getDataURL({ type: "png", pixelRatio: 2.5, backgroundColor: "#fff" });
  g.dispose(); kap.remove();
  const [yil, ay_, gun] = (v.iso || "").split("-");
  const ad = `${ay_}-${gun}-${yil}-departman-grup-aktif-calisan.png`;
  if (islem === "kopyala") {
    try {
      const blob = await (await fetch(url)).blob();
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      return toast("Görsel panoya kopyalandı; e-postaya Ctrl+V ile yapıştırabilirsiniz.");
    } catch { toast("Bu tarayıcı panoya görsel kopyalamaya izin vermedi; PNG olarak indiriliyor.", true); }
  }
  const a = Object.assign(document.createElement("a"), { href: url, download: ad });
  document.body.append(a); a.click(); a.remove();
  toast(`${ad} indirildi.`);
}

const eksen = (ek = {}) => ({ axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: RENK.cizgi } },
  axisLabel: { color: RENK.soluk, fontSize: 12 }, ...ek });

function kadroGrafigi(v) {
  // Power BI ekranının aynısı (pbiSecenek); bir gruba tıklayınca o grubun kişileri listelenir
  // Ölçülen 470 px'lik görüntü kart genişliğine göre büyütülür (oranlar birebir korunur)
  const el = document.getElementById("g-kadro");
  const k = Math.max(0.7, Math.min(1.6, ((el?.parentElement?.clientWidth || 800) - 40) / PBI_G));
  if (el) Object.assign(el.style, { width: `${Math.round(PBI_G * k)}px`, height: `${Math.round(pbiYukseklik(v.kadro.length) * k)}px` });
  grafikKur("g-kadro", pbiSecenek(v, k),
    (p) => { if (p.seriesType !== "bar") return; P.grup = P.grup === p.name ? null : p.name; grupListesiCiz(); });
}

function halkaGrafigi(v) {
  grafikKur("g-halka", {
    tooltip: { trigger: "item", formatter: (p) => `${p.marker}${p.name}: <b>${p.value}</b> (%${Math.round(p.percent)})` },
    title: { text: String(v.toplam), subtext: "TOPLAM", left: "center", top: "39%", itemGap: 2,
      textStyle: { fontSize: 46, fontWeight: 800, color: RENK.murekkep, fontFamily: YAZI },
      subtextStyle: { fontSize: 11, color: RENK.soluk, fontWeight: 600, fontFamily: YAZI } },
    series: [{ type: "pie", radius: ["60%", "86%"], center: ["50%", "50%"], padAngle: 2, itemStyle: { borderRadius: 6, borderColor: "#fff", borderWidth: 2 },
      label: { show: false },

      data: [{ name: "Kadrolu", value: v.kadrolu, itemStyle: { color: RENK.kadrolu } }, { name: "Mevsimlik", value: v.mevsimlik, itemStyle: { color: RENK.mevsimlik } }] }],
  });
}

const DURUM_SERILERI = [["İçeride", "iceride", RENK.iceride, "#fff"], ["Çıkış yaptı", "cikti", RENK.cikti, RENK.murekkep],
  ["Vardiyası başlamadı", "henuz", RENK.henuz, "#fff"], ["Devamsız", "devamsiz", RENK.devamsiz, "#fff"], ["İzinli / raporlu", "izinli", RENK.izinli, "#fff"]];
const TUR_ALAN = { iceride: "iceride", mevcut: "cikti", henuz: "henuz", devamsiz: "devamsiz", izin: "izinli" };

function sayimla(kisiler, anahtar) {
  const s = {};
  for (const k of kisiler) {
    const alan = TUR_ALAN[k.tur];
    if (!alan) continue;  // stajyer vb.
    const d = (s[anahtar(k)] ??= { iceride: 0, cikti: 0, henuz: 0, devamsiz: 0, izinli: 0, diger: 0 });
    d[alan] += 1;
  }
  return s;
}

function yigilmisCubuk(id, sira, veri, tikla) {
  const el = document.getElementById(id);
  if (el) el.style.height = `${Math.max(240, sira.length * 34 + 64)}px`;
  const seriler = DURUM_SERILERI.filter(([, alan]) => sira.some((g) => veri[g][alan]));
  grafikKur(id, {
    legend: { bottom: 0, icon: "roundRect", itemWidth: 10, itemHeight: 10, textStyle: { color: RENK.soluk, fontSize: 12 },
      data: seriler.map((s) => s[0]) },
    grid: { left: 8, right: 40, top: 6, bottom: 34, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: "rgba(63,122,31,.06)" } },
      formatter: (p) => `<b>${esc(p[0].axisValue)}</b><br>${p.filter((x) => x.value).map((x) => `${x.marker}${x.seriesName}: <b>${x.value}</b>`).join("<br>")}` },
    xAxis: eksen({ type: "value", splitLine: { show: false }, axisLabel: { show: false } }),
    yAxis: eksen({ type: "category", data: sira, inverse: true, axisLabel: { color: RENK.murekkep, fontSize: 12.5, fontWeight: 600 } }),
    series: seriler.map(([ad, alan, renk, yazi]) => ({ name: ad, type: "bar", stack: "d", barWidth: 20, data: sira.map((g) => veri[g][alan]),
      itemStyle: { color: renk, borderColor: "#fff", borderWidth: 2 },
      label: { show: true, color: yazi, fontSize: 11.5, fontWeight: 700, formatter: (p) => (p.value >= 5 ? p.value : "") } }))
      .concat([{ name: "Toplam", type: "bar", stack: "d", data: sira.map(() => 0), tooltip: { show: false }, legend: { show: false },
        label: { show: true, position: "right", fontWeight: 700, color: RENK.murekkep,
          formatter: (p) => Object.values(veri[sira[p.dataIndex]]).reduce((a, b) => a + b, 0) } }]),
  }, tikla);
}

function durumGrafigi(v) {
  if (P.durumGorunum === "grup") {
    const sira = v.kadro.map((g) => g.grup).filter((g) => v.grup_durum[g]).concat(Object.keys(v.grup_durum).filter((g) => !v.kadro.some((k) => k.grup === g)));
    return yigilmisCubuk("g-durum", sira, v.grup_durum);
  }
  const veri = sayimla(v.kisiler, (k) => k.departman || "Diğer");
  const sira = Object.keys(veri).sort((a, b) => Object.values(veri[b]).reduce((x, y) => x + y, 0) - Object.values(veri[a]).reduce((x, y) => x + y, 0));
  yigilmisCubuk("g-durum", sira, veri, (p) => { P.ldep = p.name; P.lvardiya = null; personelCiz(true); });
}

const vardiyaSirasi = (a) => { const m = /^(\d{2}):(\d{2})/.exec(a); return m ? +m[1] * 60 + +m[2] : 9999; };
function vardiyaGrafigi(v) {
  const veri = sayimla(v.kisiler, (k) => k.vardiya || "Vardiya bilgisi yok");
  const sira = Object.keys(veri).sort((a, b) => vardiyaSirasi(a) - vardiyaSirasi(b) || a.localeCompare(b, "tr"));
  yigilmisCubuk("g-vardiya", sira, veri, (p) => { P.lvardiya = p.name; P.lsekme = "tum"; personelCiz(true); });
}

// ----- Bugünün personel listesi
const LISTE_SEKMELERI = [["gelen", "Gelenler", (k) => k.tur === "iceride" || k.tur === "mevcut"], ["devamsiz", "Devamsız", (k) => k.tur === "devamsiz"],
  ["izin", "İzinli / raporlu", (k) => k.tur === "izin"], ["henuz", "Vardiyası başlamadı", (k) => k.tur === "henuz"], ["tum", "Tümü", () => true]];

function personelCiz(kaydir) {
  const kap = $("#p-personel");
  if (!kap) return;
  const v = P.veri;
  const vardiyalar = [...new Set(v.kisiler.map((k) => k.vardiya || "Vardiya bilgisi yok"))].sort((a, b) => vardiyaSirasi(a) - vardiyaSirasi(b));
  const departmanlar = [...new Set(v.kisiler.map((k) => k.departman))].sort((a, b) => a.localeCompare(b, "tr"));
  const q = trNorm(P.lara);
  const suz = (k) => (!P.lvardiya || (k.vardiya || "Vardiya bilgisi yok") === P.lvardiya) && (!P.ldep || k.departman === P.ldep)
    && (!q || trNorm(`${k.ad} ${k.departman}`).includes(q));
  const taban = v.kisiler.filter(suz);
  const sekme = LISTE_SEKMELERI.find((s) => s[0] === P.lsekme) || LISTE_SEKMELERI[0];
  const liste = taban.filter(sekme[2]).sort((a, b) => (a.giris || "99").localeCompare(b.giris || "99") || a.ad.localeCompare(b.ad, "tr"));
  kap.innerHTML = `
    <div class="liste-arac">
      <div class="liste-sekme genis">${LISTE_SEKMELERI.map(([k, ad, f]) => `<button data-s="${k}" class="${k === sekme[0] ? "aktif" : ""}">${ad}<span>${taban.filter(f).length}</span></button>`).join("")}</div>
      <div class="liste-suz">
        <div class="cip-liste kucuk"><span class="suz-etiket">Vardiya:</span><label class="cip"><input type="radio" name="p-var" value="" ${!P.lvardiya ? "checked" : ""}><span>Tümü</span></label>
          ${vardiyalar.map((x) => `<label class="cip"><input type="radio" name="p-var" value="${esc(x)}" ${P.lvardiya === x ? "checked" : ""}><span>${esc(x)}</span></label>`).join("")}</div>
        <select id="p-ldep"><option value="">Tüm departmanlar</option>${departmanlar.map((d) => `<option ${P.ldep === d ? "selected" : ""}>${esc(d)}</option>`).join("")}</select>
        <div class="arama">${IKON.ara}<input id="p-lara" placeholder="İsim ara" value="${esc(P.lara)}"></div>
      </div></div>
    <div class="izin-detay">${tablo(["Ad Soyad", "Departman", "Vardiya", "Giriş", "Çıkış", "Durum", "Açıklama"], liste.map((k) => `<tr>
      <td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td>${esc(k.vardiya)}</td>
      <td class="sayi">${esc(k.giris)}${k.gecikme >= (v.gec_esik || 15) && k.gecikme <= 300 ? ` <span class="rozet r-devamsiz">+${k.gecikme} dk</span>` : ""}</td>
      <td class="sayi">${esc(k.cikis)}</td><td>${rozet(k)}</td><td class="aciklama">${k.aciklama && k.aciklama !== "-" ? esc(k.aciklama) : ""}</td></tr>`), "Bu süzgeçle kişi yok.")}</div>`;
  kap.querySelectorAll("[data-s]").forEach((b) => (b.onclick = () => { P.lsekme = b.dataset.s; personelCiz(); }));
  kap.querySelectorAll("input[name=p-var]").forEach((r) => (r.onchange = () => { P.lvardiya = r.value || null; personelCiz(); }));
  $("#p-ldep").onchange = (e) => { P.ldep = e.target.value; personelCiz(); };
  const ara = $("#p-lara");
  ara.oninput = () => { const k = ara.selectionStart; P.lara = ara.value; personelCiz(); const y = $("#p-lara"); y.focus(); y.setSelectionRange(k, k); };
  if (kaydir) $("#p-liste-kart").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ----- Hafta sonu mesaisi (pazartesi raporunda cumartesi/pazar)
function haftaSonuCiz() {
  const kap = $("#p-hafta-sonu");
  if (!kap) return;
  const v = P.veri, gunler = v.hafta_sonu || [];
  if (!gunler.length && !v.hafta_sonu_uyari) { kap.innerHTML = ""; return; }
  if (!gunler.some((g) => g.iso === P.hsGun)) P.hsGun = gunler[0]?.iso;
  const g = gunler.find((x) => x.iso === P.hsGun);
  const sayac = {};
  (g?.kisiler || []).forEach((k) => (sayac[k.departman] = (sayac[k.departman] || 0) + 1));
  const sure = (k) => { const a = /^(\d+):(\d+)/.exec(k.giris || ""), b = /^(\d+):(\d+)/.exec(k.cikis || "");
    if (!a || !b) return "-"; let d = (+b[1] * 60 + +b[2]) - (+a[1] * 60 + +a[2]); if (d < 0) d += 1440; return `${Math.floor(d / 60)} sa ${d % 60} dk`; };
  kap.innerHTML = `<section class="pkart"><header><div><h2>Hafta Sonu Mesaisi</h2><p>Pazartesi raporunda cumartesi ve pazar işe gelenler</p></div>
      ${gunler.length ? `<div class="gecis" id="p-hs-gecis">${gunler.map((x) => `<button data-h="${x.iso}" class="${x.iso === P.hsGun ? "aktif" : ""}">${esc(x.gun_adi)} ${esc(x.gun.slice(0, 5))}<span>${x.kisiler.length}</span></button>`).join("")}</div>` : ""}</header>
    ${v.hafta_sonu_uyari ? `<div style="padding:0 22px"><div class="uyari dikkat">${IKON.uyari}<div>${esc(v.hafta_sonu_uyari)}</div></div></div>` : ""}
    ${g?.plan ? (() => { const p = g.plan, gelmeyen = p.planli.filter((x) => !x.geldi);
      return `<div style="padding:0 22px 10px"><div class="hs-plan"><span>Planlı <b>${p.planli.length}</b></span><span>Plandan gelen <b>${p.planli.length - gelmeyen.length}</b></span>
        <span class="${gelmeyen.length ? "k" : ""}">Planlı olup gelmeyen <b>${gelmeyen.length}</b></span><span>Plan dışı gelen <b>${p.plansiz.length}</b></span>
        <small>Kaynak: ${esc(p.plan_dosyasi)}</small></div>
        ${gelmeyen.length ? `<div class="izin-detay">${tablo(["Planlı olup gelmeyen", "Departman", "Planlanan vardiya"], gelmeyen.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.departman)}</td><td>${esc(x.vardiya)}</td></tr>`), "")}</div>` : ""}
        ${p.plansiz.length ? `<p class="kart-not" style="padding-left:0">Plan dışı gelenler: ${p.plansiz.map(esc).join(", ")}</p>` : ""}</div>`; })() : ""}
    ${g ? `<div class="cip-liste kucuk" style="padding:0 22px 8px">${Object.entries(sayac).sort((a, b) => b[1] - a[1]).map(([d, n]) => `<span class="dep-cip">${esc(d)} <b>${n}</b></span>`).join("")}</div>
      <div class="izin-detay">${tablo(["Ad Soyad", "Departman", "Giriş", "Çıkış", "Süre"], g.kisiler.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td>
        <td class="sayi">${esc(k.giris)}</td><td class="sayi">${esc(k.cikis)}</td><td class="sayi">${sure(k)}</td></tr>`), "Kimse gelmedi.")}</div>` : ""}</section>`;
  const gecis = $("#p-hs-gecis");
  if (gecis) gecis.onclick = (e) => { const b = e.target.closest("[data-h]"); if (b) { P.hsGun = b.dataset.h; haftaSonuCiz(); } };
}

// ----- Önceki gün(ler): kesinleşmiş devamsız/izinli, olası eksik kart, hafta tatili + departman bazlı e-posta metni
const OK_SEKMELERI = [["devamsiz", "Devamsız / İzinli"], ["eksik", "Olası eksik kart"], ["tatil", "Hafta tatili"]];

function mailMetni(v, g) {
  const deps = {};
  const ekle = (d) => (deps[d] ??= { devamsiz: [], eksik: [], tatil: 0 });
  g.devamsiz_izinli.forEach((k) => ekle(k.departman).devamsiz.push(`- ${k.ad} - ${k.durum}${k.aciklama && k.aciklama !== "-" ? ` (${k.aciklama})` : ""}`));
  g.eksik_kart.forEach((k) => ekle(k.departman).eksik.push(`- ${k.ad} (giriş ${k.giris || "yok"}, çıkış ${k.cikis || "yok"})`));
  g.tatil.forEach((t) => (ekle(t.departman).tatil = t.sayi));
  const bloklar = Object.keys(deps).sort((a, b) => a.localeCompare(b, "tr")).map((d) => {
    const x = deps[d], satir = [d];
    if (x.devamsiz.length) satir.push("Devamsız / İzinli:", ...x.devamsiz);
    if (x.eksik.length) satir.push("Olası Eksik Kart:", ...x.eksik);
    if (x.tatil) satir.push(`Hafta Tatili: ${x.tatil} kişi`);
    return satir.join("\n");
  });
  return ["Merhaba,", "",
    `${v.gun} ${v.gun_adi} saat ${v.saat} itibarıyla: toplam personel ${v.toplam} (mevsimlik ${v.mevsimlik}), içeride ${v.iceride}, devamsız ${v.devamsiz}, izinli/raporlu ${v.izinli}.`, "",
    `${g.gun} ${g.gun_adi} günü devamsızlık, eksik kart ve hafta tatili durumu departman bazında aşağıdaki gibidir:`, "",
    bloklar.length ? bloklar.join("\n\n") : "Devamsız, izinli ya da eksik kartlı personel yok.", "",
    "Not: Olası eksik kart listesi gece vardiyası nedeniyle hatalı olabilir, gönderim öncesi kontrol ediniz.", "", "Saygılarımla,"].join("\n");
}

function oncekiGunCiz() {
  const kap = $("#p-onceki");
  if (!kap) return;
  const v = P.veri, gunler = v.kesin_gunler || [];
  if (!gunler.length) {
    kap.innerHTML = `<section class="pkart"><header><div><h2>Önceki Gün</h2><p>Kesinleşmiş devamsızlık, eksik kart ve hafta tatili</p></div></header>
      <div style="padding:0 22px 22px">${bosMesaj("Narsoft dosyasında önceki güne ait veri yok. Narsoft'tan çekerken önceki günü de dahil edin.")}</div></section>`;
    return;
  }
  if (!gunler.some((g) => g.iso === P.okGun)) P.okGun = gunler[0].iso;
  const g = gunler.find((x) => x.iso === P.okGun);
  const tatilToplam = g.tatil.reduce((t, x) => t + x.sayi, 0);
  const sayi = { devamsiz: g.devamsiz_izinli.length, eksik: g.eksik_kart.length, tatil: tatilToplam };
  const bugunTatil = (v.bugun_tatil || []).reduce((t, x) => t + x.sayi, 0);
  let govde;
  if (P.okSekme === "eksik") {
    govde = `<div class="izin-detay">${tablo(["Ad Soyad", "Departman", "Giriş", "Çıkış", "Not"], g.eksik_kart.map((k) => `<tr><td><b>${esc(k.ad)}</b></td>
      <td>${esc(k.departman)}</td><td class="sayi">${esc(k.giris)}</td><td class="sayi">${esc(k.cikis)}</td><td class="aciklama">${esc(k.aciklama)}</td></tr>`), "Eksik kart okutan yok.")}</div>
      <p class="kart-not">Giriş ya da çıkışından yalnızca biri olanlar. Gece vardiyasında çıkış ertesi güne düştüğü için hatalı görünebilir, kontrol ediniz.</p>`;
  } else if (P.okSekme === "tatil") {
    govde = `<div class="izin-detay">${tablo(["Departman", "Hafta tatili (kişi)"], g.tatil.map((t) => `<tr><td><b>${esc(t.departman)}</b></td><td class="sayi">${t.sayi}</td></tr>`), "Hafta tatilinde kimse yok.")}</div>
      <p class="kart-not">CUMARTESİ / HAFTA TATİLİ kodlu personel; devamsızlık sayılmaz.${bugunTatil ? ` Bugün (${esc(v.gun)}) ${bugunTatil} kişi hafta tatilinde: ${v.bugun_tatil.map((t) => `${esc(t.departman)} ${t.sayi}`).join(", ")}.` : ""}</p>`;
  } else {
    govde = `<div class="izin-detay">${tablo(["Ad Soyad", "Departman", "Durum", "Giriş", "Çıkış", "Açıklama"], g.devamsiz_izinli.map((k) => `<tr><td><b>${esc(k.ad)}</b></td>
      <td>${esc(k.departman)}</td><td>${rozet(k)}</td><td class="sayi">${esc(k.giris)}</td><td class="sayi">${esc(k.cikis)}</td>
      <td class="aciklama">${k.aciklama && k.aciklama !== "-" ? esc(k.aciklama) : ""}</td></tr>`), "Devamsız ya da izinli yok.")}</div>`;
  }
  kap.innerHTML = `<section class="pkart"><header><div><h2>Önceki Gün (Kesinleşmiş)</h2><p>Narsoft'ta tamamlanmış gün · izin kayıtları ve düzeltmeler uygulanmıştır</p></div>
      <div class="pano-kontrol">${gunler.length > 1 ? `<div class="gecis" id="p-ok-gun">${gunler.map((x) => `<button data-o="${x.iso}" class="${x.iso === P.okGun ? "aktif" : ""}">${esc(x.gun_adi)} ${esc(x.gun.slice(0, 5))}</button>`).join("")}</div>` : `<span class="rozet r-mevcut">${esc(g.gun_adi)} ${esc(g.gun)}</span>`}
        <button class="btn btn-ikincil" id="p-mail-ac">${IKON.excel}${P.mailAcik ? "E-posta metnini gizle" : "E-posta metni"}</button></div></header>
    ${P.mailAcik ? `<div class="mail-kutu"><textarea id="p-mail-metin" readonly>${esc(mailMetni(v, g))}</textarea>
      <div class="mail-arac"><span>Departman bazlı metin; e-postanıza yapıştırabilirsiniz. Gönderim yapılmaz.</span><button class="btn btn-ana" id="p-mail-kopyala">Kopyala</button></div></div>` : ""}
    <div style="padding:0 22px"><div class="liste-sekme genis" id="p-ok-sekme">${OK_SEKMELERI.map(([k, ad]) => `<button data-k="${k}" class="${k === P.okSekme ? "aktif" : ""}">${ad}<span>${sayi[k]}</span></button>`).join("")}</div></div>
    ${govde}</section>`;
  const gg = $("#p-ok-gun");
  if (gg) gg.onclick = (e) => { const b = e.target.closest("[data-o]"); if (b) { P.okGun = b.dataset.o; oncekiGunCiz(); } };
  $("#p-ok-sekme").onclick = (e) => { const b = e.target.closest("[data-k]"); if (b) { P.okSekme = b.dataset.k; oncekiGunCiz(); } };
  $("#p-mail-ac").onclick = () => { P.mailAcik = !P.mailAcik; oncekiGunCiz(); };
  const kop = $("#p-mail-kopyala");
  if (kop) kop.onclick = async () => {
    const t = $("#p-mail-metin");
    try { await navigator.clipboard.writeText(t.value); } catch { t.select(); document.execCommand("copy"); }
    toast("E-posta metni panoya kopyalandı.");
  };
}

function trendGrafigi(v) {
  const t = v.trend;
  grafikKur("g-trend", {
    legend: { bottom: 0, icon: "roundRect", itemWidth: 10, itemHeight: 10, textStyle: { color: RENK.soluk, fontSize: 12 } },
    grid: { left: 8, right: 16, top: 18, bottom: 34, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "line", lineStyle: { color: RENK.soluk, type: "dashed" } } },
    xAxis: eksen({ type: "category", data: t.map((x) => `${x.gun}\n${x.gun_adi}${x.kismi ? " (anlık)" : ""}`), axisLabel: { color: RENK.soluk, fontSize: 11.5, lineHeight: 16 } }),
    yAxis: eksen({ type: "value", minInterval: 1 }),
    series: [
      { name: "Gelen", type: "bar", stack: "g", barMaxWidth: 46, data: t.map((x) => x.geldi), itemStyle: { color: RENK.iceride, borderColor: "#fff", borderWidth: 2 },
        label: { show: t.length <= 12, position: "inside", color: "#fff", fontWeight: 700, fontSize: 11.5 } },
      { name: "İzinli / raporlu", type: "bar", stack: "g", data: t.map((x) => x.izinli), itemStyle: { color: RENK.izinli, borderColor: "#fff", borderWidth: 2 } },
      { name: "Devamsız", type: "bar", stack: "g", data: t.map((x) => x.devamsiz), itemStyle: { color: RENK.devamsiz, borderColor: "#fff", borderWidth: 2, borderRadius: [5, 5, 0, 0] },
        label: { show: t.length <= 12, position: "top", color: RENK.devamsiz, fontWeight: 700, fontSize: 11.5 } },
    ],
  });
}

function izinDepGrafigi(v) {
  const d = v.izin_departman;
  grafikKur("g-izin-dep", {
    grid: { left: 8, right: 70, top: 4, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: (p) => { const x = d[p.dataIndex];
      return `<b>${esc(x.departman)}</b><br>Kalan: <b>${sayiTr(x.kalan)} gün</b><br>${x.kisi} kişi · kullanılan ${sayiTr(x.kullanilan)} gün${x.eksi ? `<br><span style="color:${RENK.devamsiz}">${x.eksi} kişi eksi bakiyede</span>` : ""}`; } },
    xAxis: eksen({ type: "value", splitLine: { show: false }, axisLabel: { show: false } }),
    yAxis: eksen({ type: "category", data: d.map((x) => x.departman), inverse: true,
      axisLabel: { fontSize: 12, fontWeight: 600, color: RENK.murekkep, formatter: (a) => (a === P.dep ? `{s|${a}}` : a), rich: { s: { color: RENK.kadrolu, fontWeight: 800, fontSize: 12.5 } } } }),
    series: [{ type: "bar", barWidth: 16, data: d.map((x) => ({ value: Math.max(0, x.kalan),
      itemStyle: { color: x.departman === P.dep ? RENK.kadrolu : "#A9CB86", borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: "right", fontWeight: 700, fontSize: 12, color: RENK.murekkep,
        formatter: (p) => `${sayiTr(d[p.dataIndex].kalan)}${d[p.dataIndex].eksi ? `  {e|${d[p.dataIndex].eksi} eksi}` : ""}`,
        rich: { e: { color: RENK.devamsiz, fontWeight: 700, fontSize: 11 } } } }],
  }, (p) => { P.dep = d[p.dataIndex].departman; izinSecimiYenile(); });
}

const DILIMLER = [["Eksi", (k) => k < 0, RENK.devamsiz], ["0", (k) => k === 0, "#B5C4A8"], ["0,5–5", (k) => k > 0 && k <= 5, "#C5E0A5"],
  ["5–10", (k) => k > 5 && k <= 10, "#9CCB5E"], ["10–20", (k) => k > 10 && k <= 20, "#5E9B2E"], ["20+", (k) => k > 20, "#2F5E16"]];

function dagilimGrafigi(v) {
  const l = v.izin_kisiler.filter((x) => x.departman === P.dep);
  grafikKur("g-izin-dagilim", {
    grid: { left: 8, right: 8, top: 24, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: (p) => `${esc(P.dep)} · ${p.name} gün: <b>${p.value} kişi</b>` },
    xAxis: eksen({ type: "category", data: DILIMLER.map((x) => x[0]) }),
    yAxis: eksen({ type: "value", minInterval: 1 }),
    series: [{ type: "bar", barWidth: "62%", data: DILIMLER.map(([, f, renk]) => ({ value: l.filter((x) => f(x.kalan)).length, itemStyle: { color: renk, borderRadius: [5, 5, 0, 0] } })),
      label: { show: true, position: "top", fontWeight: 700, color: RENK.murekkep, formatter: (p) => p.value || "" } }],
  });
}

function izinSecimiYenile() {
  P.grafikler.filter((g) => ["g-izin-dep", "g-izin-dagilim"].includes(g.getDom().id)).forEach((g) => { g.dispose(); P.grafikler.splice(P.grafikler.indexOf(g), 1); });
  izinDepGrafigi(P.veri); dagilimGrafigi(P.veri); ozetListe();
  $("#p-kisiler").innerHTML = kisiTablosu(); kisiOlaylari();
}

function ozetListe() {
  document.querySelectorAll("#p-liste-sekme button").forEach((b) => b.classList.toggle("aktif", b.dataset.l === P.liste));
  const l = P.veri.izin_kisiler.filter((x) => x.departman === P.dep);
  const secili = P.liste === "eksi" ? l.filter((x) => x.kalan < 0).sort((a, b) => a.kalan - b.kalan) : [...l].sort((a, b) => b.kalan - a.kalan).slice(0, 8);
  $("#p-ozet-liste").innerHTML = secili.length ? `<ol class="ozet-liste">${secili.map((x) => `<li><span>${esc(x.ad)}<small>${esc(x.gorev)}</small></span>
    <span class="bakiye-rozet ${x.kalan < 0 ? "eksi" : x.kalan >= 20 ? "yuksek" : ""}">${gunSayi(x.kalan)}</span></li>`).join("")}</ol>`
    : `<div class="ozet-bos">${P.liste === "eksi" ? "Bu departmanda eksi bakiyeli kişi yok." : "Kişi yok."}</div>`;
}

function grupListesiCiz() {
  const kap = $("#p-grup-liste");
  if (!kap) return;
  const g = P.veri.kadro.find((x) => x.grup === P.grup);
  if (!g) { kap.innerHTML = ""; return; }
  kap.innerHTML = `<div class="grup-liste"><div class="grup-liste-ust"><span><b>${esc(g.grup)}</b> · ${g.kisiler.length} kişi (${g.kadrolu} kadrolu, ${g.mevsimlik} mevsimlik)</span>
    <button class="btn btn-ikincil" id="p-grup-kapat">${IKON.carpi}Kapat</button></div>
    ${tablo(["Ad Soyad", "Departman", "Kadro"], g.kisiler.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.departman)}</td>
      <td><span class="rozet ${x.tur === "Kadrolu" ? "r-kadrolu" : "r-mevsimlik"}">${x.tur}</span></td></tr>`), "Kişi yok.")}</div>`;
  $("#p-grup-kapat").onclick = () => { P.grup = null; grupListesiCiz(); };
}

function kisiTablosu() {
  const q = trNorm(P.ara);
  let l = P.veri.izin_kisiler.filter((x) => x.departman === P.dep && (!P.eksi || x.kalan < 0) && (!q || trNorm(`${x.ad} ${x.gorev}`).includes(q)));
  l = l.sort(P.sira === "ad" ? (a, b) => a.ad.localeCompare(b.ad, "tr") : P.sira === "kalan-az" ? (a, b) => a.kalan - b.kalan : (a, b) => b.kalan - a.kalan);
  const d = P.veri.izin_departman.find((x) => x.departman === P.dep) || {};
  const HAREKET_AD = { KULLANIM: "Kullanım", DUZELTME: "Düzeltme", EKLE: "Eklendi", "HAKEDİŞ": "Hakediş" };
  const hareketMetni = (x) => (x.hareketler || []).map((h) => `${h.tarih} ${HAREKET_AD[h.islem] || h.islem} ${h.gun > 0 ? "+" : ""}${gunSayi(h.gun)}${h.aciklama ? ` (${h.aciklama})` : ""}`).join("\n");
  const degisim = (x) => (x.hareketler || []).filter((h) => h.islem !== "EKLE").reduce((t, h) => t + h.gun, 0);
  return `<div class="kisi-ust"><h3>${esc(P.dep)} <span>${d.kisi || 0} kişi · ${sayiTr(d.kalan || 0)} gün kalan</span></h3>
    <div class="arama">${IKON.ara}<input id="p-ara" placeholder="İsim veya görev ara" value="${esc(P.ara)}"></div>
    <label class="secim"><input type="checkbox" id="p-eksi" ${P.eksi ? "checked" : ""}>Yalnız eksi bakiye</label>
    <select id="p-sira"><option value="kalan">Kalan: çoktan aza</option><option value="kalan-az">Kalan: azdan çoğa</option><option value="ad">Ada göre</option></select>
    <button class="btn btn-ana" data-izin="EKLE">+ Yeni personel</button></div>
    ${izinOtoKutusu()}
    <div id="p-izin-form">${izinFormu()}</div>
    ${tablo(["Sicil", "Ad Soyad", "Görev", "Düzen", "Kıdem tarihi", `Excel (${esc(P.veri.izin_bakiye_tarihi || "-")})`, "Değişim", "Kalan", ""],
      l.map((x) => { const dg = degisim(x); return `<tr><td class="sayi">${esc(x.sicil || "")}</td><td><b>${esc(x.ad)}</b>${x.eklenen ? ' <span class="rozet r-mevcut">yeni</span>' : ""}</td>
        <td>${esc(x.gorev)}</td><td><span class="rozet ${x.duzen === 5 ? "r-izin" : "r-mevcut"}" title="1 hafta izinde ${x.duzen} gün düşülür">${x.duzen} gün</span></td><td class="sayi">${esc(x.kidem)}</td>
        <td class="sayi">${x.excel_kalan == null ? "-" : gunSayi(x.excel_kalan)}</td>
        <td class="sayi" title="${esc(hareketMetni(x))}">${dg ? `<span class="degisim ${dg < 0 ? "eksi" : "arti"}">${dg > 0 ? "+" : ""}${gunSayi(dg)}</span>` : "-"}</td>
        <td class="sayi"><span class="bakiye-rozet ${x.kalan < 0 ? "eksi" : x.kalan >= 20 ? "yuksek" : ""}">${gunSayi(x.kalan)}</span></td>
        <td class="islemler"><button class="mini-btn" data-izin="KULLANIM" data-ad="${esc(x.ad)}">İzin düş</button><button class="mini-btn" data-izin="DUZELTME" data-ad="${esc(x.ad)}">Düzelt</button><button class="mini-btn tehlike" data-izin="CIKAR" data-ad="${esc(x.ad)}">Çıkar</button></td></tr>`; }),
      P.eksi ? "Bu departmanda eksi bakiyeli kişi yok." : "Kişi bulunamadı.")}
    <p class="kart-not">Excel sütunu ${esc(P.veri.izin_bakiye_tarihi || "")} tarihli izin dosyasındaki bakiyedir. Değişim: o tarihten sonra uygulamadan girilen kullanım/düzeltmeler ve yıl dönümü hakedişleri (14 / 20 / 26 gün); ayrıntı için üzerine gelin. Excel dosyası değiştirilmez.</p>
    ${izinKayitlari()}`;
}

function izinOtoKutusu() {
  const o = P.veri.izin_oto || {}, e = o.eklenen || [], c = o.cikan || [];
  if (!e.length && !c.length) return o.perlist_tarihi ? `<p class="kart-not" style="padding-left:0">${IKON.tamam} Liste, ${esc(o.perlist_tarihi)} tarihli personel listesi ve mevsimlik listesiyle uyumlu; otomatik değişiklik yok.</p>` : "";
  return `<details class="oto-kutu" ${P.otoAcik ? "open" : ""} id="p-oto"><summary>${IKON.bilgi}<span><b>Personel listelerine göre otomatik güncellendi:</b>
      ${e.length ? `${e.length} kişi eklendi` : ""}${e.length && c.length ? ", " : ""}${c.length ? `${c.length} kişi çıkarıldı` : ""}. Kontrol etmek için tıklayın.</span></summary>
    ${e.length ? `<h4>Eklenenler (bakiye 0'dan başlar; kıdem = işe giriş tarihi)</h4>${tablo(["Ad Soyad", "Departman", "Giriş", "Kaynak", ""], e.map((x) => `<tr><td><b>${esc(x.ad)}</b></td>
      <td>${esc(x.departman)}</td><td class="sayi">${esc(x.kidem)}</td><td>${esc(x.kaynak)}</td>
      <td class="islemler"><button class="mini-btn" data-izin="EKLE" data-ad="${esc(x.ad)}" data-dep="${esc(x.departman)}">Bakiye gir</button><button class="mini-btn tehlike" data-oto="HARIC" data-ad="${esc(x.ad)}">Eklenmesin</button></td></tr>`), "")}` : ""}
    ${c.length ? `<h4>Çıkarılanlar</h4>${tablo(["Ad Soyad", "Departman", "Neden", "Son bakiye", ""], c.map((x) => `<tr><td><b>${esc(x.ad)}</b></td>
      <td>${esc(x.departman)}</td><td>${esc(x.sebep)}</td><td class="sayi">${gunSayi(x.kalan)}</td>
      <td class="islemler"><button class="mini-btn" data-oto="TUT" data-ad="${esc(x.ad)}">Listede tut</button></td></tr>`), "")}` : ""}
  </details>`;
}

// Çift düşme koruması: izin Excel'iyle aynı gün girilmiş kullanım/düzeltme, Excel'e zaten yansımış olabilir
function izinBelirsizKutusu(v) {
  const bt = v.izin_bakiye_tarihi;
  const l = (v.izin_hareket_kayitlari || []).filter((r) => bt && r["Tarih"] === bt && ["KULLANIM", "DÜZELTME"].includes(r["İşlem"]) && !r["Excel'e Dahil"]);
  if (!l.length) return "";
  return `<div class="uyari dikkat" style="margin:0 22px 12px">${IKON.uyari}<div><b>${l.length} hareket izin Excel'iyle aynı gün (${esc(bt)}) girilmiş.</b>
    Excel bu izinleri zaten içeriyorsa "Excel'de var" deyin, yoksa iki kez düşülür. Karar verilene kadar bakiyeden düşülüyor.
    <ul class="belirsiz">${l.map((r) => `<li><b>${esc(r["Ad Soyad"])}</b> · ${esc(r["İşlem"])} ${esc(r["Gün"])} gün <small>${esc(r["Açıklama"])}</small>
      <button class="mini-btn" data-dahil="EVET" data-no="${r.no}">Excel'de var (düşme)</button><button class="mini-btn" data-dahil="HAYIR" data-no="${r.no}">Excel'de yok (düş)</button></li>`).join("")}</ul></div></div>`;
}

function izinKayitlari() {
  const k = P.veri.izin_hareket_kayitlari || [];
  if (!k.length) return "";
  return `<h3 class="alt-baslik" style="margin:14px 0 6px">Uygulamadan girilen değişiklikler (${k.length})</h3>
    ${tablo(["Tarih", "Ad Soyad", "İşlem", "Gün", "Departman", "Açıklama", ""], k.slice(0, 30).map((r) => `<tr><td class="sayi">${esc(r["Tarih"])}</td>
      <td><b>${esc(r["Ad Soyad"])}</b></td><td>${esc(r["İşlem"])}</td><td class="sayi">${esc(r["Gün"])}</td><td>${esc(r["Departman"])}</td>
      <td class="aciklama">${esc(r["Açıklama"])}</td><td><button class="mini-btn" data-geri="${r.no}">Geri al</button></td></tr>`), "")}`;
}

function izinFormu() {
  const f = P.izinForm;
  if (!f) return "";
  const bugun = D.bugun;
  const deps = [...new Set(P.veri.izin_kisiler.map((x) => x.departman))].sort((a, b) => a.localeCompare(b, "tr"));
  const baslik = { KULLANIM: `${esc(f.ad)}: izin kullanımı (bakiyeden düşer)`, DUZELTME: `${esc(f.ad)}: bakiye düzeltme`, EKLE: f.ad ? `${esc(f.ad)}: başlangıç bakiyesi ve kıdem` : "Yeni personel ekle" }[f.islem];
  return `<form class="izin-form" id="p-izin-f"><b>${baslik}</b>
    ${f.islem === "EKLE" ? `<label class="alan">Ad Soyad<input name="ad" value="${esc(f.ad || "")}" required></label>
      <label class="alan">Departman<input name="departman" list="p-dep-liste" value="${esc(f.dep || P.dep || "")}" required><datalist id="p-dep-liste">${deps.map((d) => `<option value="${esc(d)}">`).join("")}</datalist></label>
      <label class="alan">Kıdem tarihi<input type="date" name="kidem"></label>
      <label class="alan">Başlangıç bakiyesi (gün)<input type="number" step="0.5" name="gun" value="0"></label>` : ""}
    ${f.islem === "KULLANIM" ? (() => { const k = P.veri.izin_kisiler.find((x) => x.ad === f.ad) || {}, dz = k.duzen || 6;
      return `<label class="alan">İzin başlangıcı<input type="date" name="izin_bas" value="${bugun}" required></label>
      <label class="alan">İzin bitişi<input type="date" name="izin_bit" value="${bugun}" required></label>
      <label class="alan">Düşülecek gün<input type="number" step="0.5" min="0.5" name="gun" required></label>
      <span class="gun-hesap" id="p-gun-hesap" data-duzen="${dz}">Haftada ${dz} gün çalışıyor: ${dz === 5 ? "cumartesi ve pazar" : "pazar"} ile resmi tatiller sayılmaz.</span>`; })() : ""}
    ${f.islem === "DUZELTME" ? `<label class="alan">Gün (+ ekler, − düşer)<input type="number" step="0.5" name="gun" required autofocus></label>` : ""}
    ${f.islem === "KULLANIM" ? "" : `<label class="alan">Tarih<input type="date" name="tarih" value="${bugun}" required></label>`}
    <label class="alan genis">Açıklama<input name="aciklama" placeholder="İsteğe bağlı"></label>
    <div class="izin-form-dugme"><button type="submit" class="btn btn-ana">Kaydet</button><button type="button" class="btn btn-ikincil" id="p-izin-iptal">Vazgeç</button></div></form>`;
}

// puantaj/izin.py izin_gunu ile aynı kural: 5 günlükte cumartesi+pazar, 6 günlükte pazar; resmi tatil (arife 0,5) düşülmez
function izinGunuHesapla(bas, bit, duzen, tatiller) {
  let gun = 0; const tatil = [];
  if (!bas || !bit || bit < bas) return { gun, tatil };
  for (let d = new Date(`${bas}T12:00:00`); d <= new Date(`${bit}T12:00:00`); d.setDate(d.getDate() + 1)) {
    const hg = d.getDay();
    if (hg === 0 || (duzen === 5 && hg === 6)) continue;
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const t = tatiller[iso];
    if (t) tatil.push(t.ad);
    gun += 1 - (t ? t.gun : 0);
  }
  return { gun, tatil };
}

async function izinKaydet(govde) {
  try {
    await api("/api/izin-hareket", govde);
    toast(govde.islem === "CIKAR" ? `${govde.ad} listeden çıkarıldı.` : "İzin bakiyesi güncellendi.");
    P.izinForm = null;
    await panoYukle();
    $("#p-kisiler")?.scrollIntoView({ block: "start" });
  } catch (e) { toast(e.hata || "Kaydedilemedi.", true); }
}

function kisiOlaylari() {
  const ara = $("#p-ara");
  if (!ara) return;
  $("#p-sira").value = P.sira;
  const yenile = () => {
    const odak = document.activeElement?.id, k = ara.selectionStart;
    $("#p-kisiler").innerHTML = kisiTablosu(); kisiOlaylari();
    if (odak === "p-ara") { $("#p-ara").focus(); $("#p-ara").setSelectionRange(k, k); }
  };
  ara.oninput = () => { P.ara = ara.value; yenile(); };
  $("#p-eksi").onchange = (e) => { P.eksi = e.target.checked; yenile(); };
  $("#p-sira").onchange = (e) => { P.sira = e.target.value; yenile(); };
  $("#p-kisiler").onclick = async (e) => {
    const b = e.target.closest("[data-izin]"), g = e.target.closest("[data-geri]"), o = e.target.closest("[data-oto]");
    if (o) {
      P.otoAcik = true;
      const soru = o.dataset.oto === "TUT" ? `${o.dataset.ad} izin listesinde kalsın mı?` : `${o.dataset.ad} izin listesine eklenmesin mi?`;
      if (confirm(soru)) izinKaydet({ islem: o.dataset.oto, ad: o.dataset.ad, tarih: D.bugun, departman: P.dep });
      return;
    }
    if (g) {
      const r = (P.veri.izin_hareket_kayitlari || []).find((x) => String(x.no) === g.dataset.geri);
      if (!r || !confirm(`${r["Ad Soyad"]} için ${r["Tarih"]} tarihli ${r["İşlem"]} kaydı geri alınsın mı?`)) return;
      try { await api("/api/izin-hareket-sil", { no: r.no, satir: r.satir }); toast("Değişiklik geri alındı."); await panoYukle(); }
      catch (err) { toast(err.hata || "Geri alınamadı.", true); }
      return;
    }
    if (!b) return;
    const islem = b.dataset.izin, ad = b.dataset.ad;
    if (islem === "CIKAR") {
      if (confirm(`${ad} mavi yaka izin listesinden çıkarılsın mı? (Excel dosyası değişmez; geri alınabilir.)`))
        izinKaydet({ islem, ad, departman: P.dep, tarih: D.bugun });
      return;
    }
    P.izinForm = { islem, ad, dep: b.dataset.dep };
    yenile();
    $("#p-izin-form")?.scrollIntoView({ block: "nearest" });
  };
  const form = $("#p-izin-f");
  if (form) {
    const hesap = $("#p-gun-hesap");
    if (hesap) {  // izin tarih aralığından düşülecek günü hesapla (İK: 5 gün / 6 gün kuralı + resmi tatiller)
      const dz = +hesap.dataset.duzen, metin = hesap.textContent;
      const guncelle = () => {
        const b = form.izin_bas.value, s = form.izin_bit.value;
        if (b && s && s < b) form.izin_bit.value = b;
        const r = izinGunuHesapla(form.izin_bas.value, form.izin_bit.value, dz, P.veri.tatiller || {});
        form.gun.value = r.gun;
        const bt = P.veri.izin_bakiye_tarihi ? tarihOku(P.veri.izin_bakiye_tarihi) : "";
        hesap.textContent = `${metin}${r.tatil.length ? ` Aradaki resmi tatil: ${r.tatil.join(", ")}.` : ""} → ${sayiTr(r.gun)} gün`
          + (bt && form.izin_bas.value < bt ? ` ⚠ Başlangıç izin Excel'inin tarihinden (${isoTr(bt)}) önce: Excel'e zaten yansımış sayılır ve bakiyeden DÜŞÜLMEZ.` : "");
      };
      form.izin_bas.onchange = form.izin_bit.onchange = guncelle;
      guncelle();
    }
    form.onsubmit = (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form));
      if (P.izinForm.islem === "KULLANIM") {
        const dz = +$("#p-gun-hesap").dataset.duzen;
        v.tarih = v.izin_bas;
        v.aciklama = `${isoTr(v.izin_bas)}–${isoTr(v.izin_bit)} (haftada ${dz} gün)${v.aciklama ? ` · ${v.aciklama}` : ""}`;
        delete v.izin_bas; delete v.izin_bit;
      }
      izinKaydet({ ...v, islem: P.izinForm.islem, ad: v.ad || P.izinForm.ad, departman: v.departman || P.dep });
    };
    $("#p-izin-iptal").onclick = () => { P.izinForm = null; yenile(); };
  }
}

// ------------------------------------------------------------------ DOSYALAR
// Kaynak Excel'lerin tek yerden yüklenmesi: uygulama dosyayı doğrular ve doğru klasöre koyar.
const F = { tarih: null };

async function dosyalarSayfasi() {
  F.tarih ??= D.bugun;
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Dosyalar</div><h1>Kaynak Dosyalar</h1>
      <p>Narsoft'tan ve İK'dan alınan Excel'leri buraya sürükleyin. Uygulama dosyayı kontrol eder ve doğru klasöre kendisi koyar;
      eski dosya silinmez, <b>eski</b> klasörüne taşınır.</p></div>
      <label class="alan">Kontrol tarihi<input type="date" id="f-tarih" value="${F.tarih}"></label></div>
    <div class="dosya-kartlar" id="f-liste">${'<div class="iskelet" style="height:150px"></div>'.repeat(6)}</div>
    <section class="kart yedek-kart" id="f-yedek"></section>`;
  $("#f-tarih").onchange = (e) => { F.tarih = e.target.value || D.bugun; dosyalariYukle(); };
  dosyalariYukle();
  yedekleriYukle();
}

// ---- Yedekler: 'eski' klasörlerindeki dosyalar (değiştirilen kaynak dosyalar, üzerine yazılan raporlar, ayarlar ve SGK yedekleri)
const YEDEK_SURE_ADI = { 30: "1 aydan eski", 90: "3 aydan eski", 180: "6 aydan eski", tumu: "Tümü" };
const boyutMetni = (b) => !b ? "0 KB" : b >= 1048576 ? `${(b / 1048576).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} MB`
  : `${Math.max(1, Math.round(b / 1024)).toLocaleString("tr-TR")} KB`;
async function yedekleriYukle() {
  try { yedekleriCiz(await api("/api/yedekler")); }
  catch (e) { if ($("#f-yedek")) $("#f-yedek").innerHTML = `<div class="kart-ic"><div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div></div>`; }
}
function yedekleriCiz(y) {
  const k = $("#f-yedek");
  if (!k) return;
  const t = y.toplam;
  k.innerHTML = `<div class="kart-baslik"><h2>Eski dosyalar ve yedekler</h2></div>
    <div class="kart-ic yedek-ic">
      <p class="yedek-ozet">${t.adet ? `<b>${t.adet.toLocaleString("tr-TR")} dosya · ${boyutMetni(t.bayt)}</b> · en eski ${esc(t.en_eski)}` : "<b>Henüz yedek yok.</b>"}</p>
      <p class="aciklama">Değiştirilen dosyalar ve üzerine yazılan raporlar silinmez, <b>eski</b> klasörlerinde saklanır.
        Uygulamanın kendi yedekleri ${y.saklama_gun >= 365 ? `${Math.round(y.saklama_gun / 365)} yıl` : `${y.saklama_gun} gün`} sonra kendiliğinden temizlenir. İsterseniz buradan siz de boşaltabilirsiniz;
        kullanılan güncel dosyalara ve raporlara dokunulmaz.</p>
      <div class="yedek-eylem"><label class="alan">Silinecekler<select id="y-sure">
        ${Object.entries(YEDEK_SURE_ADI).map(([d, ad]) => `<option value="${d}">${ad} (${y.secenekler[d].adet} dosya)</option>`).join("")}</select></label>
        <button class="btn btn-tehlike" id="y-sil" ${t.adet ? "" : "disabled"}>Eski verileri sil</button></div>
    </div>`;
  $("#y-sil").onclick = async () => {
    const sure = $("#y-sure").value;
    let s;
    try { s = (await api("/api/yedekler")).secenekler[sure]; } catch (e) { return toast(e.hata || "Yedekler okunamadı.", true); }  // onaydan önce güncel sayı
    if (!s.adet) return toast(`${YEDEK_SURE_ADI[sure]} yedek yok.`);
    if (!(await onayla("Eski veriler silinsin mi?",
      `${sure === "tumu" ? "Bütün" : YEDEK_SURE_ADI[sure]} ${s.adet} yedek dosyası (${boyutMetni(s.bayt)}) kalıcı olarak silinecek. Kullanılan güncel dosyalar ve raporlar silinmez. Bu işlem geri alınamaz.`,
      "Kalıcı olarak sil", true))) return;
    try {
      const r = await api("/api/yedek-bosalt", { sure });
      toast(`${r.adet} dosya silindi (${boyutMetni(r.bayt)}).`);
      if (r.acik.length) toast(`${r.acik.length} dosya açık olduğu için silinemedi.`, true);
      yedekleriCiz(r);
    } catch (e) { toast(e.hata || "Silinemedi.", true); }
  };
}

async function dosyalariYukle() {
  try { dosyalariCiz(await api(`/api/dosyalar?gun=${F.tarih}`)); }
  catch (e) { $("#f-liste").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; }
}

const DOSYA_SIRASI = { narsoft: "Her gün", plan: "Her hafta", perlist: "Değiştikçe", mevsimlik: "Değiştikçe", izin: "Ayda bir / istendikçe", ik: "Değiştikçe",
  sgk: "Bir kez (sonra uygulamadan düzenlenir)", duzen: "Değiştikçe" };
function dosyalariCiz(liste) {
  if (!$("#f-liste")) return;
  $("#f-liste").innerHTML = liste.map((d) => `
    <label class="dosya-kart ${d.ad ? "var" : "yok"}" data-tur="${d.tur}" data-ad="${esc(d.ad || "")}" data-tek="${d.tek ? 1 : ""}">
      <input type="file" accept=".xls,.xlsx,.xlsm" hidden>
      <div class="dk-ust"><div class="dosya-ikon">${IKON.excel}</div><div><b>${esc(d.etiket)}</b><span class="siklik">${DOSYA_SIRASI[d.tur]}</span></div>
        <span class="dk-durum">${d.ad ? `${IKON.tamam}Hazır` : `${IKON.uyari}Eksik`}</span></div>
      <p class="aciklama">${esc(d.aciklama)}</p>
      ${d.ad ? `<div class="dk-dosya"><b>${esc(d.ad)}</b><span>${esc(d.klasor)} · ${esc(d.tarih)}${d.ozet ? ` · ${esc(d.ozet)}` : ""}</span>
          <button type="button" class="btn btn-sade dk-kaldir" data-kaldir-tur="${d.tur}" title="Bu dosyayı karttan kaldır (silinmez, eski klasörüne taşınır)">${IKON.cop}Kaldır</button></div>`
        : `<div class="dk-dosya hata"><span>${esc(d.hata || "Dosya bulunamadı.")}</span></div>`}
      <div class="dk-birak">${IKON.indir}<span>${d.ad ? "Yenisini" : "Dosyayı"} sürükleyip bırakın veya tıklayıp seçin</span></div>
    </label>`).join("");
  document.querySelectorAll("[data-kaldir-tur]").forEach((b) => (b.onclick = async (e) => {
    e.preventDefault(); e.stopPropagation();  // kart bir <label>: tıklama dosya seçiciyi açmasın
    const kart = b.closest(".dosya-kart");
    if (!(await onayla("Dosya karttan kaldırılsın mı?", `"${kart.dataset.ad}" silinmeyecek; aynı klasördeki "eski" klasörüne taşınacak ve uygulama artık bu dosyayı kullanmayacak. Gerekirse yenisini yükleyebilir ya da eski klasöründen geri alabilirsiniz.`, "Kaldır", true))) return;
    try {
      const y = await api("/api/dosya-kaldir", { tur: b.dataset.kaldirTur, gun: F.tarih });
      toast(`${y.kaldirilan} kaldırıldı, 'eski' klasörüne taşındı.`);
      dosyalariCiz(y.dosyalar);
      yedekleriYukle();
      adlariYukle();
    } catch (h) { toast(h.hata || "Kaldırılamadı.", true); }
  }));
  document.querySelectorAll(".dosya-kart").forEach((kart) => {
    const input = kart.querySelector("input");
    input.onchange = () => { if (input.files[0]) dosyaGonder(kart, input.files[0]); input.value = ""; };
    kart.ondragover = (e) => { e.preventDefault(); kart.classList.add("surukle"); };
    kart.ondragleave = () => kart.classList.remove("surukle");
    kart.ondrop = (e) => { e.preventDefault(); kart.classList.remove("surukle"); if (e.dataTransfer.files[0]) dosyaGonder(kart, e.dataTransfer.files[0]); };
  });
}

async function dosyaGonder(kart, dosya) {
  if (dosya.size > 25 * 1024 * 1024) return toast("Dosya çok büyük (25 MB üstü).", true);
  const { tur, ad, tek } = kart.dataset;
  if (ad && (tek || ad === dosya.name) &&
      !(await onayla("Mevcut dosya değiştirilsin mi?", `Şu an kullanılan "${ad}" dosyası silinmeyecek, aynı klasördeki "eski" klasörüne taşınacak ve yerine "${dosya.name}" kullanılacak.`, "Yükle"))) return;
  kart.classList.add("yukleniyor");
  try {
    const tampon = new Uint8Array(await dosya.arrayBuffer());
    let ikili = "";
    for (let i = 0; i < tampon.length; i += 0x8000) ikili += String.fromCharCode(...tampon.subarray(i, i + 0x8000));
    const y = await api("/api/dosya-yukle", { tur, ad: dosya.name, icerik: btoa(ikili), gun: F.tarih, degisme: dosya.lastModified });
    toast(`${y.ad} → ${y.klasor} klasörüne kaydedildi (${y.ozet}).${y.tasinan.length ? " Eski dosya 'eski' klasörüne taşındı." : ""}`);
    if (y.uyari) toast(y.uyari, true);
    dosyalariCiz(y.dosyalar);
    yedekleriYukle();
    adlariYukle();
  } catch (e) {
    kart.classList.remove("yukleniyor");
    const dogru = e.oneri_tur && document.querySelector(`.dosya-kart[data-tur="${e.oneri_tur}"]`);
    if (dogru && await onayla(`Bu dosya ${e.oneri_etiket}`, `"${dosya.name}" yanlış karta bırakılmış. ${e.oneri_etiket} olarak yüklensin mi?`, "Evet, yükle"))
      return dosyaGonder(dogru, dosya);
    toast(e.hata || "Dosya yüklenemedi.", true);
  }
}


// ------------------------------------------------------------------ EXCEL'DEN YAPIŞTIR
// Excel'de satırlar seçilip Ctrl+C, burada Ctrl+V. Her satır önce denetlenir (kişi listede mi, tarih doğru mu, mükerrer mi);
// hatalı satırlar kırmızı gösterilir ve kaydedilmez, doğru / uyarılı olanlar tek tıkla kaydedilir.
function yapistirAyristir(metin) {
  return String(metin || "").replace(/\r/g, "").split("\n").map((s) => s.split("\t").map((h) => h.trim()))
    .filter((s) => s.some((h) => h));
}

// "24.11.2026", "24.11.2026 00:00:00", "2026-11-24", "24/11/2026", "24.11.26", Excel seri no (46350) -> "2026-11-24"
function tarihOku(v) {
  v = String(v ?? "").trim();
  if (!v) return "";
  let m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(v);
  if (m) return `${m[1]}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}`;
  m = /^(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})/.exec(v);
  if (m) { const y = m[3].length === 2 ? `20${m[3]}` : m[3]; return `${y}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`; }
  if (/^\d{5}(\.\d+)?$/.test(v)) {
    const d = new Date(Date.UTC(1899, 11, 30) + Math.floor(+v) * 86400000);
    return d.toISOString().slice(0, 10);
  }
  return "?";
}
// "11/05/2026" gibi gün ve ay ikisi de 12'den küçük, eğik çizgili tarih: gün/ay mı ay/gün mü belli değil
const tarihBelirsiz = (v) => { const m = /^(\d{1,2})\/(\d{1,2})\/\d{2,4}/.exec(String(v ?? "").trim()); return !!m && +m[1] <= 12 && +m[2] <= 12 && m[1] !== m[2]; };
const gecerliTarih = (iso) => /^\d{4}-\d{2}-\d{2}$/.test(iso) && !isNaN(new Date(`${iso}T12:00:00`)) && new Date(`${iso}T12:00:00`).toISOString().slice(0, 10) === iso;
const sayiOku = (v) => { const s = String(v ?? "").trim().replace(",", "."); return s === "" ? null : (isNaN(+s) ? NaN : +s); };

function benzerlik(a, b) {  // 0..1, Levenshtein tabanlı
  a = trNorm(a); b = trNorm(b);
  if (!a || !b) return 0;
  if (a === b) return 1;
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
    d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return 1 - d[a.length][b.length] / Math.max(a.length, b.length);
}
// Ad listede birebir yoksa en benzer adı önerir (>= 0,85): {ad, tam} ya da null
function adEsle(ad, liste) {
  const n = trNorm(ad);
  const tam = liste.find((x) => trNorm(x) === n);
  if (tam) return { ad: tam, tam: true };
  let en = null, oran = 0;
  for (const x of liste) { const o = benzerlik(ad, x); if (o > oran) { oran = o; en = x; } }
  return oran >= 0.85 ? { ad: en, tam: false } : null;
}

// Sütunları başlık satırından (varsa) ya da varsayılan sıradan eşler -> {satirlar: [{anahtar: değer}], baslikVar}
function sutunEsle(satirlar, sutunlar) {
  if (!satirlar.length) return { satirlar: [], baslikVar: false };
  const ilk = satirlar[0].map(trNorm);
  // Önce birebir başlık (4), sonra takma ad birebir (3), sonra başlık sütun adını içeriyor (2), en son uzun takma adı
  // içeriyor (1). "Tarih" gibi kısa takma adlar gevşek eşleşmez: "İşe Giriş Tarihi" çıkış tarihi sanılmaz.
  const puan = (h, s) => {
    if (!h) return 0;
    const ad = trNorm(s.ad), tk = (s.takma || []).map(trNorm);
    if (h === ad) return 4;
    if (tk.includes(h)) return 3;
    if (ad.length >= 4 && h.includes(ad)) return 2;
    return tk.some((t) => t.length >= 6 && h.includes(t)) ? 1 : 0;
  };
  const ciftler = [];
  sutunlar.forEach((s, si) => ilk.forEach((h, hi) => { const p = puan(h, s); if (p) ciftler.push([p, si, hi]); }));
  ciftler.sort((a, b) => b[0] - a[0] || a[2] - b[2]);
  const eslesen = Array(sutunlar.length).fill(-1), kullanilan = new Set();
  for (const [, si, hi] of ciftler) if (eslesen[si] < 0 && !kullanilan.has(hi)) { eslesen[si] = hi; kullanilan.add(hi); }
  const baslikVar = eslesen.filter((i) => i >= 0).length >= Math.min(2, sutunlar.filter((s) => s.zorunlu).length || 1);
  const sira = baslikVar ? eslesen : sutunlar.map((_, i) => i);
  return { baslikVar, satirlar: (baslikVar ? satirlar.slice(1) : satirlar).map((s) => Object.fromEntries(sutunlar.map((c, i) => [c.anahtar, sira[i] >= 0 ? (s[sira[i]] ?? "") : ""]))) };
}

// Genel panel. ayar: {baslik, aciklama, sutunlar: [{anahtar, ad, takma, zorunlu}], kontrol(satır, i, tümü) -> {hata, uyari, kayit, ozet}, kaydet(kayıtlar) -> Promise}
function yapistirPaneli(kap, ayar) {
  let son = [];
  kap.innerHTML = `<section class="pkart yapistir"><header><div><h2>${esc(ayar.baslik)}</h2><p>${ayar.aciklama}</p></div>
      <div class="lejant"><button class="mini-btn" id="y-kapat">${IKON.carpi}Kapat</button></div></header>
    <div style="padding:0 22px 18px">
      <p class="kart-not" style="padding:0 0 8px">Sütun sırası: <b>${ayar.sutunlar.map((s) => esc(s.ad) + (s.zorunlu ? "" : " (isteğe bağlı)")).join(" · ")}</b>. Başlık satırını da kopyalarsanız sütunlar adından tanınır.</p>
      <textarea id="y-metin" class="yapistir-alan" placeholder="Excel'de satırları seçin, Ctrl+C ile kopyalayın, buraya tıklayıp Ctrl+V ile yapıştırın."></textarea>
      <div id="y-onizleme"></div></div></section>`;
  const ciz = () => {
    const { satirlar, baslikVar } = sutunEsle(yapistirAyristir($("#y-metin").value), ayar.sutunlar);
    son = satirlar.map((s, i) => ({ s, ...ayar.kontrol(s, i, satirlar) }));
    const dogru = son.filter((x) => !x.hata);
    const hatali = son.length - dogru.length, uyarili = dogru.filter((x) => x.uyari).length;
    $("#y-onizleme").innerHTML = !son.length ? "" : `
      <div class="yapistir-ozet"><span><b>${son.length}</b> satır${baslikVar ? " (başlık satırı tanındı)" : ""}</span>
        <span class="iyi"><b>${dogru.length - uyarili}</b> doğru</span><span class="uyar"><b>${uyarili}</b> uyarılı</span><span class="kotu"><b>${hatali}</b> hatalı (kaydedilmez)</span>
        <button class="btn btn-ana" id="y-kaydet" ${dogru.length ? "" : "disabled"}>${IKON.tamam}${dogru.length} satırı kaydet</button></div>
      <div class="izin-detay">${tablo(["#", ...ayar.sutunlar.map((s) => s.ad), "Kontrol"], son.map((x, i) => `<tr class="${x.hata ? "y-hata" : x.uyari ? "y-uyari" : ""}">
        <td class="sayi">${i + 1}</td>${ayar.sutunlar.map((c) => `<td>${esc(x.s[c.anahtar])}</td>`).join("")}
        <td class="aciklama">${x.hata ? `✗ ${esc(x.hata)}` : x.uyari ? `⚠ ${esc(x.uyari)}` : "✓"}${x.ozet ? `<br><small>${esc(x.ozet)}</small>` : ""}</td></tr>`), "")}</div>`;
    const btn = $("#y-kaydet");
    if (btn) btn.onclick = async () => {
      btn.disabled = true;
      try { await ayar.kaydet(son.filter((x) => !x.hata).map((x) => x.kayit)); kap.innerHTML = ""; }
      catch (e) {
        btn.disabled = false;
        const satirHata = (e.hatalar || []).map((h) => `${h.sira + 1}. kayıt: ${h.hata}`).join(" · ");
        toast(`${e.hata || "Kaydedilemedi."}${satirHata ? ` ${satirHata}` : ""}`, true);
      }
    };
  };
  $("#y-metin").oninput = ciz;
  $("#y-kapat").onclick = () => { kap.innerHTML = ""; };
  $("#y-metin").focus();
}

// İzin kullanımları (İK Panosu > Mavi Yaka Yıllık İzin)
function izinYapistir() {
  const v = P.veri, kap = $("#p-yapistir");
  const adlar = v.izin_kisiler.map((k) => k.ad), bt = v.izin_bakiye_tarihi ? tarihOku(v.izin_bakiye_tarihi) : "";
  const mevcut = new Set((v.izin_hareket_kayitlari || []).filter((r) => r["İşlem"] === "KULLANIM").map((r) => `${trNorm(r["Ad Soyad"])}|${tarihOku(r["Tarih"])}`));
  yapistirPaneli(kap, {
    baslik: "Excel'den izin kullanımı yapıştır",
    aciklama: "Her satır bir izin. Düşülecek gün kişinin çalışma düzenine (5 / 6 gün) ve resmi tatillere göre hesaplanır.",
    sutunlar: [{ anahtar: "ad", ad: "Ad Soyad", takma: ["Adı Soyadı", "Personel"], zorunlu: true },
      { anahtar: "bas", ad: "Başlangıç", takma: ["İzin Başlangıç", "Başlangıç Tarihi", "Baş"], zorunlu: true },
      { anahtar: "bit", ad: "Bitiş", takma: ["İzin Bitiş", "Bitiş Tarihi", "Dönüş"] },
      { anahtar: "gun", ad: "Gün", takma: ["Gün Sayısı", "İzin Günü", "Süre"] },
      { anahtar: "aciklama", ad: "Açıklama", takma: ["Not"] }],
    kontrol: (s, i, hepsi) => {
      const es = adEsle(s.ad, adlar);
      if (!es) return { hata: "Mavi yaka izin listesinde bulunamadı" };
      // Yanlış kişiden düşülmesin: yazım birebir tutmuyorsa kaydedilmez, öneri gösterilir
      if (!es.tam) return { hata: `Listede bu yazımla yok. "${es.ad}" mı? Excel'de adı düzeltip yeniden yapıştırın` };
      const k = v.izin_kisiler.find((x) => x.ad === es.ad);
      const bas = tarihOku(s.bas), bit = tarihOku(s.bit) || bas;
      if (!gecerliTarih(bas)) return { hata: "Başlangıç tarihi okunamadı" };
      if (!gecerliTarih(bit)) return { hata: "Bitiş tarihi okunamadı" };
      if (bit < bas) return { hata: "Bitiş başlangıçtan önce" };
      if (bt && bas < bt) return { hata: `Excel bakiye tarihinden (${isoTr(bt)}) önce: Excel'e zaten yansımış sayılır, düşülmez` };
      if (mevcut.has(`${trNorm(es.ad)}|${bas}`)) return { hata: "Bu kişi için bu tarihte izin kullanımı zaten girilmiş" };
      const hesap = izinGunuHesapla(bas, bit, k.duzen || 6, v.tatiller || {}), verilen = sayiOku(s.gun);
      if (Number.isNaN(verilen)) return { hata: "Gün sayı değil" };
      const gun = verilen ?? hesap.gun;
      if (!(gun > 0)) return { hata: "Düşülecek gün 0 (hafta sonu / resmi tatil)" };
      const uyarilar = [];
      if (tarihBelirsiz(s.bas) || tarihBelirsiz(s.bit)) uyarilar.push("Tarih gün/ay olarak okundu, Excel'dekiyle aynı mı kontrol edin");
      if (verilen != null && verilen !== hesap.gun) uyarilar.push(`Excel'de ${sayiTr(verilen)} gün, hesap ${sayiTr(hesap.gun)} gün: Excel'deki kullanılır`);
      if (hepsi.findIndex((x) => trNorm(x.ad) === trNorm(s.ad) && tarihOku(x.bas) === bas) !== i) uyarilar.push("Yapıştırılan listede tekrar ediyor");
      if (bt && bas === bt) uyarilar.push("Excel ile aynı gün: Excel'de zaten varsa sonra 'Excel'de var' deyin");
      return { uyari: uyarilar.join(" · "), ozet: `${sayiTr(gun)} gün düşülecek (haftada ${k.duzen || 6} gün çalışıyor)`,
        kayit: { islem: "KULLANIM", ad: es.ad, departman: k.departman, tarih: bas, gun: String(gun),
          aciklama: `${isoTr(bas)}–${isoTr(bit)} (haftada ${k.duzen || 6} gün)${s.aciklama ? ` · ${s.aciklama}` : ""} · Excel'den yapıştırıldı` } };
    },
    kaydet: async (kayitlar) => { const y = await api("/api/izin-hareket-toplu", { kayitlar }); toast(`${y.eklenen} izin kullanımı kaydedildi.`); await panoYukle(); },
  });
}

// İşten çıkışlar
function cikisYapistir() {
  const kap = $("#c-yapistir"), nedenler = CK.veri.nedenler;
  const mevcut = new Map(CK.veri.kayitlar.map((k) => [trNorm(k["Ad Soyad"]), tarihOku(k["Çıkış Tarihi"])]));
  yapistirPaneli(kap, {
    baslik: "Excel'den çıkış yapıştır",
    aciklama: "Her satır bir çıkış. Çıkış tarihi son çalışma günüdür; departman boşsa personel listesinden bulunur.",
    sutunlar: [{ anahtar: "ad", ad: "Ad Soyad", takma: ["Adı Soyadı", "Ad-Soyad", "Personel"], zorunlu: true },
      { anahtar: "tarih", ad: "Çıkış Tarihi", takma: ["Çıkış", "İşten Çıkış Tarihi", "Son Çalışma Günü"], zorunlu: true },
      { anahtar: "neden", ad: "Neden", takma: ["Çıkış Nedeni", "Açıklama Kodu"] },
      { anahtar: "departman", ad: "Departman", takma: ["Bölüm"] },
      { anahtar: "aciklama", ad: "Açıklama", takma: ["Not"] }],
    kontrol: (s, i, hepsi) => {
      if (!s.ad) return { hata: "Ad Soyad boş" };
      const tarih = tarihOku(s.tarih);
      if (!gecerliTarih(tarih)) return { hata: "Çıkış tarihi okunamadı" };
      const uyarilar = [];
      const es = adEsle(s.ad, D.adlar || []);
      // Yanlış kişi çıkış yapmış sayılmasın: benzer ama farklı yazım kaydedilmez, öneri gösterilir
      if (es && !es.tam) return { hata: `Personel listelerinde bu yazımla yok. "${es.ad}" mı? Excel'de adı düzeltip yeniden yapıştırın` };
      const ad = es ? es.ad : s.ad;
      if (!es) uyarilar.push("Personel listelerinde bulunamadı (yazımı kontrol edin)");
      if (tarihBelirsiz(s.tarih)) uyarilar.push("Tarih gün/ay olarak okundu, Excel'dekiyle aynı mı kontrol edin");
      let neden = nedenler.find((n) => trNorm(n) === trNorm(s.neden)) || nedenler.find((n) => s.neden && trNorm(n).includes(trNorm(s.neden)));
      if (!neden) { neden = s.neden ? "Diğer" : "Belirtilmemiş"; if (s.neden) uyarilar.push(`Neden "Diğer" yapıldı (${s.neden})`); }
      if (mevcut.has(trNorm(ad))) uyarilar.push(`Zaten çıkış kaydı var (${isoTr(mevcut.get(trNorm(ad)))}), güncellenecek`);
      if (hepsi.findIndex((x) => trNorm(x.ad) === trNorm(s.ad)) !== i) uyarilar.push("Yapıştırılan listede tekrar ediyor (sonuncusu geçerli olur)");
      return { uyari: uyarilar.join(" · "), ozet: `Son çalışma günü ${isoTr(tarih)} · ${neden}`,
        kayit: { ad, tarih, neden: neden === "Belirtilmemiş" ? "" : neden, departman: s.departman, aciklama: s.aciklama } };
    },
    kaydet: async (kayitlar) => { CK.veri = await api("/api/cikis-toplu", { kayitlar }); toast(`${kayitlar.length} çıkış kaydedildi.`); cikisCiz(); },
  });
}

// SGK raporları (İK'nın SGK Excel'iyle aynı sütun sırası)
const VAKA_ESLE = (v) => { const n = trNorm(v); if (!n) return "";
  if (n.includes("KAZA")) return "IS KAZASI"; if (n.includes("ANALIK") || n.includes("DOGUM")) return "ANALIK";
  if (n.includes("MESLEK")) return "MESLEK HASTALIGI"; if (n.includes("HASTALIK") || n.includes("ISTIRAHAT")) return "HASTALIK"; return "?"; };
function sgkYapistir() {
  const kap = $("#s-yapistir");
  const mevcut = new Set(SG.veri.kayitlar.map((k) => `${trNorm(k.ad)}|${k.bas}|${k.vaka}`));
  yapistirPaneli(kap, {
    baslik: "Excel'den SGK raporu yapıştır",
    aciklama: "SGK rapor Excel'indeki satırları aynı sütun sırasıyla kopyalayın. Kayıtlar listenin sonuna eklenir (önce yedek alınır).",
    sutunlar: [{ anahtar: "tc", ad: "Tc Kimlik No", takma: ["TC", "Kimlik"] }, { anahtar: "sicil", ad: "Canias Sicil", takma: ["Sicil"] },
      { anahtar: "ad", ad: "Ad Soyad", takma: ["Adı Soyadı"], zorunlu: true }, { anahtar: "vaka", ad: "Vaka", zorunlu: true },
      { anahtar: "bas", ad: "Poliklinik Tarihi", takma: ["Poliklinik", "Başlangıç"], zorunlu: true },
      { anahtar: "bit", ad: "İşbaşı/Kontrol Tarihi", takma: ["İşbaşı", "Isbasi", "Kontrol"] },
      { anahtar: "durum", ad: "Aktif/Pasif", takma: ["Durum"] }, { anahtar: "bolum", ad: "Bölüm", takma: ["Departman"] },
      { anahtar: "kadro", ad: "Kadro" }],
    kontrol: (s, i, hepsi) => {
      if (!s.ad) return { hata: "Ad Soyad boş" };
      const vaka = VAKA_ESLE(s.vaka);
      if (!vaka) return { hata: "Vaka boş" };
      if (vaka === "?") return { hata: `Vaka tanınmadı (${s.vaka}): Hastalık, İş Kazası, Analık ya da Meslek Hastalığı olmalı` };
      const bas = tarihOku(s.bas), bit = tarihOku(s.bit);
      if (!gecerliTarih(bas)) return { hata: "Poliklinik tarihi okunamadı" };
      if (s.bit && !gecerliTarih(bit)) return { hata: "İşbaşı tarihi okunamadı" };
      if (bit && bit < bas) return { hata: "İşbaşı başlangıçtan önce" };
      const tc = String(s.tc || "").replace(/\D/g, "");
      if (s.tc && tc.length !== 11) return { hata: "TC kimlik no 11 hane değil" };
      if (mevcut.has(`${trNorm(s.ad)}|${bas}|${vaka}`)) return { hata: "Bu rapor listede zaten var" };
      const uyarilar = [];
      if (hepsi.findIndex((x) => trNorm(x.ad) === trNorm(s.ad) && tarihOku(x.bas) === bas) !== i) uyarilar.push("Yapıştırılan listede tekrar ediyor");
      if (D.adlar?.length && !adEsle(s.ad, D.adlar)?.tam) uyarilar.push("Güncel personel listelerinde bu yazımla yok (eski personel olabilir)");
      if (tarihBelirsiz(s.bas) || tarihBelirsiz(s.bit)) uyarilar.push("Tarih gün/ay olarak okundu, Excel'dekiyle aynı mı kontrol edin");
      const gun = bit ? Math.round((new Date(`${bit}T12:00`) - new Date(`${bas}T12:00`)) / 86400000) : null;
      return { uyari: uyarilar.join(" · "), ozet: `${VAKA_AD[vaka]}${gun != null ? ` · ${gun} gün` : ""}`,
        kayit: { tc, sicil: s.sicil, ad: s.ad, vaka, bas, bit, durum: trNorm(s.durum).startsWith("P") ? "PASİF" : "AKTİF", bolum: s.bolum, kadro: s.kadro } };
    },
    kaydet: async (kayitlar) => { SG.veri = await api("/api/sgk-toplu", { kayitlar }); toast(`${kayitlar.length} rapor eklendi.`); sgkCiz(); },
  });
}

// Günün Notları: yapıştırılan satırlar not tablosuna dolar, kontrol edilip mevcut "Notları kaydet" ile kaydedilir
function notYapistir(metin) {
  const { satirlar } = sutunEsle(yapistirAyristir(metin), [
    { anahtar: "ad", ad: "Ad Soyad", takma: ["Adı Soyadı", "Personel"], zorunlu: true }, { anahtar: "tur", ad: "Ne oldu", takma: ["Durum", "Tür"], zorunlu: true },
    { anahtar: "deger", ad: "Değer", takma: ["İzin Türü", "Vardiya", "Saat"] }, { anahtar: "bit", ad: "Bitiş", takma: ["Bitiş Tarihi", "Son Gün"] },
    { anahtar: "aciklama", ad: "Açıklama", takma: ["Not"] }]);
  const turBul = (t) => { const n = trNorm(t);
    return n.includes("VARDIYA") ? "VARDIYA" : n.includes("KART") || n.includes("ICERIDE") || n.includes("MEVCUT") ? "MEVCUT"
      : n.includes("AYRIL") || n.includes("CIKIS") ? "AYRILDI" : n.includes("IZIN") || n.includes("RAPOR") ? "IZIN" : ""; };
  const notlar = satirlar.map((s) => {
    const tur = turBul(s.tur) || turBul(s.deger);
    let deger = s.deger;
    if (tur === "IZIN") deger = D.meta.izin_kategorileri.find((k) => trNorm(k) === trNorm(s.deger) || (s.deger && trNorm(k).includes(trNorm(s.deger))))
      || D.meta.izin_kategorileri.find((k) => trNorm(s.tur).includes(trNorm(k.split(" ")[0]))) || "";
    const bit = tarihOku(s.bit), es = adEsle(s.ad, D.adlar || []);
    // Yalnızca birebir eşleşen ad listedeki yazımla değiştirilir; benzer ad olduğu gibi kalır ve tablo onu
    // "personel listelerinde bulunamayan isim" olarak uyarır (yanlış kişiye not düşülmesin)
    return { ...bosNot(), ad: es?.tam ? es.ad : s.ad, tur, deger, aciklama: s.aciklama,
      sure: VARSAYILAN_SURE[tur] ? (gecerliTarih(bit) ? "aralik" : VARSAYILAN_SURE[tur]) : "bugun", bas: gecerliTarih(bit) ? D.tarih : "", bit: gecerliTarih(bit) ? bit : "" };
  });
  if (!notlar.length) return toast("Yapıştırılan metinde satır bulunamadı.", true);
  const k = D.kirli;
  k.satirlar = [...k.satirlar.filter(doluNot), ...notlar]; k.hatalar = [];
  notGirisCiz(); kaydetCubugu();
  const eksik = notlar.filter((n) => !n.tur || (n.tur === "IZIN" && !n.deger)).length;
  toast(`${notlar.length} not tabloya eklendi${eksik ? `; ${eksik} satırda "Ne oldu" / izin türü seçilmeli` : ""}. Kontrol edip "Notları kaydet"e basın.`);
}

// ------------------------------------------------------------------ İŞTEN ÇIKIŞLAR
// Çıkış tarihi = son çalışma günü; ertesi günden itibaren kişi sayılara, devamsızlığa ve izin listesine girmez.
const AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const CK = { veri: null, yil: String(new Date().getFullYear()), ara: "" };
const trYil = (t) => (/(\d{4})$/.exec(t || "") || [])[1] || "";
const trAy = (t) => +((/^\d{1,2}\.(\d{1,2})\./.exec(t || "") || [])[1] || 0);

async function cikisSayfasi() {
  if (!D.adlar?.length) adlariYukle();
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Personel</div><h1>İşten Çıkışlar</h1>
      <p>Çıkış tarihi <b>son çalışma günüdür</b>. Ertesi günden itibaren kişi personel sayılarına, devamsızlığa ve mavi yaka izin listesine
      girmez; personel listesinin güncellenmesini beklemeye gerek yoktur.</p></div></div>
    <section class="pkart"><header><div><h2>Çıkış gir</h2><p>Departman boş bırakılırsa personel listesinden bulunur</p></div></header>
      <form class="izin-form" id="c-form" style="margin:0 22px 18px">
        <label class="alan">Ad Soyad<input name="ad" list="adlar" required autocomplete="off"></label>
        <label class="alan">Çıkış tarihi (son çalışma günü)<input type="date" name="tarih" value="${D.bugun}" required></label>
        <label class="alan">Neden<select name="neden" id="c-neden"></select></label>
        <label class="alan">Departman<input name="departman" placeholder="Otomatik"></label>
        <label class="alan genis">Açıklama<input name="aciklama" placeholder="İsteğe bağlı"></label>
        <div class="izin-form-dugme"><button class="btn btn-ana" type="submit">Kaydet</button></div></form></section>
    <p style="margin:-6px 0 14px"><button class="btn btn-ikincil" id="c-yapistir-ac">${IKON.excel}Excel'den çıkış yapıştır</button></p>
    <div id="c-yapistir"></div>
    <div id="c-icerik"><div class="iskelet" style="height:200px"></div></div>`;
  $("#c-yapistir-ac").onclick = () => (CK.veri ? cikisYapistir() : toast("Liste yükleniyor, birkaç saniye sonra tekrar deneyin.", true));
  $("#c-form").onsubmit = async (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target));
    try { CK.veri = await api("/api/cikis", v); toast(`${v.ad} için çıkış kaydedildi.`); e.target.reset(); e.target.tarih.value = D.bugun;
      CK.yil = trYil(CK.veri.kayitlar.at(-1)?.["Çıkış Tarihi"]) || CK.yil; cikisCiz(); }
    catch (err) { toast(err.hata || "Kaydedilemedi.", true); }
  };
  try { CK.veri = await api("/api/cikislar"); } catch (e) { $("#c-icerik").innerHTML = `<div class="uyari hata">${IKON.uyari}<div>${esc(e.hata)}</div></div>`; return; }
  $("#c-neden").innerHTML = CK.veri.nedenler.map((n) => `<option>${esc(n)}</option>`).join("");
  cikisCiz();
}

function cikisCiz() {
  const kap = $("#c-icerik");
  if (!kap || !CK.veri) return;
  P.grafikler.forEach((g) => g.dispose()); P.grafikler = [];
  const hepsi = CK.veri.kayitlar;
  const yillar = [...new Set([String(new Date().getFullYear()), ...hepsi.map((k) => trYil(k["Çıkış Tarihi"]))].filter(Boolean))].sort().reverse();
  const q = trNorm(CK.ara);
  const l = hepsi.filter((k) => (CK.yil === "tum" || trYil(k["Çıkış Tarihi"]) === CK.yil) && (!q || trNorm(`${k["Ad Soyad"]} ${k["Departman"]} ${k["Neden"]}`).includes(q)))
    .sort((a, b) => trTarihSira(b["Çıkış Tarihi"]) - trTarihSira(a["Çıkış Tarihi"]));
  const neden = {}; l.forEach((k) => (neden[k["Neden"] || "Belirtilmemiş"] = (neden[k["Neden"] || "Belirtilmemiş"] || 0) + 1));
  kap.innerHTML = `
    <section class="pkart"><header><div><h2>Çıkışlar</h2><p>${l.length} kişi${CK.yil === "tum" ? "" : ` · ${CK.yil}`}</p></div>
      <div class="gecis" id="c-yil">${yillar.map((y) => `<button data-y="${y}" class="${CK.yil === y ? "aktif" : ""}">${y}</button>`).join("")}<button data-y="tum" class="${CK.yil === "tum" ? "aktif" : ""}">Tümü</button></div></header>
      <div class="cip-liste kucuk" style="padding:0 22px 6px">${Object.entries(neden).sort((a, b) => b[1] - a[1]).map(([n, s]) => `<span class="dep-cip">${esc(n)} <b>${s}</b></span>`).join("")}</div>
      ${l.length && CK.yil !== "tum" ? `<div class="grafik" id="g-cikis" style="height:200px"></div>` : ""}
      <div style="padding:0 22px"><div class="arama">${IKON.ara}<input id="c-ara" placeholder="İsim, departman veya neden ara" value="${esc(CK.ara)}"></div></div>
      <div class="izin-detay">${tablo(["Ad Soyad", "Departman", "Çıkış tarihi", "Neden", "Açıklama", ""], l.map((k) => `<tr><td><b>${esc(k["Ad Soyad"])}</b></td>
        <td>${esc(k["Departman"])}</td><td class="sayi">${esc(k["Çıkış Tarihi"])}</td><td>${esc(k["Neden"])}</td><td class="aciklama">${esc(k["Açıklama"])}</td>
        <td class="islemler"><button class="mini-btn tehlike" data-sil="${k.no}">Geri al</button></td></tr>`), "Bu dönemde çıkış kaydı yok.")}</div></section>`;
  $("#c-yil").onclick = (e) => { const b = e.target.closest("[data-y]"); if (b) { CK.yil = b.dataset.y; cikisCiz(); } };
  const ara = $("#c-ara"); ara.oninput = () => { const k = ara.selectionStart; CK.ara = ara.value; cikisCiz(); const y = $("#c-ara"); y.focus(); y.setSelectionRange(k, k); };
  kap.querySelectorAll("[data-sil]").forEach((b) => (b.onclick = async () => {
    const k = hepsi.find((x) => String(x.no) === b.dataset.sil);
    if (!confirm(`${k["Ad Soyad"]} için girilen çıkış kaydı silinsin mi? Kişi yeniden personel sayılarına girer.`)) return;
    try { CK.veri = await api("/api/cikis-sil", { no: k.no, satir: k.satir }); toast("Çıkış kaydı geri alındı."); cikisCiz(); }
    catch (err) { toast(err.hata || "Silinemedi.", true); }
  }));
  if ($("#g-cikis")) {
    const say = Array(12).fill(0); l.forEach((k) => { const a = trAy(k["Çıkış Tarihi"]); if (a) say[a - 1]++; });
    grafikKur("g-cikis", { grid: { left: 8, right: 12, top: 18, bottom: 4, containLabel: true }, tooltip: { trigger: "axis" },
      xAxis: eksen({ type: "category", data: AYLAR }), yAxis: eksen({ type: "value", minInterval: 1 }),
      series: [{ name: "Çıkış", type: "bar", barMaxWidth: 30, data: say, itemStyle: { color: RENK.devamsiz, borderRadius: [4, 4, 0, 0] },
        label: { show: true, position: "top", formatter: (p) => p.value || "" } }] });
  }
}
const trTarihSira = (t) => { const m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})/.exec(t || ""); return m ? +m[3] * 10000 + +m[2] * 100 + +m[1] : 0; };

// ------------------------------------------------------------------ SGK RAPORLARI
const SG = { veri: null, yil: "tum", ara: "", vaka: "", durum: "", bolum: "", form: null, limit: 100 };
const VAKA_RENK = { HASTALIK: "#2E86C1", "IS KAZASI": "#C0392B", ANALIK: "#8E44AD", "MESLEK HASTALIGI": "#D68910" };
const VAKA_AD = { HASTALIK: "Hastalık", "IS KAZASI": "İş Kazası", ANALIK: "Analık", "MESLEK HASTALIGI": "Meslek Hastalığı" };
const isoTr = (t) => (t ? t.split("-").reverse().join(".") : "");

async function sgkSayfasi() {
  if (!D.adlar?.length) adlariYukle();
  $("#sayfa").innerHTML = `
    <div class="baslik"><div><div class="ust-etiket">Personel</div><h1>SGK Raporları</h1>
      <p>Sağlık raporları listesi: yıl bazında özet, arama, yeni kayıt, düzeltme ve silme. Değişiklikler uygulamadaki kopyaya yazılır,
      her kayıttan önce yedek alınır; İK'nın kendi Excel'i değişmez.</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn btn-ikincil" id="s-yapistir-ac">${IKON.excel}Excel'den yapıştır</button>
        <button class="btn btn-ana" id="s-yeni">+ Yeni rapor</button></div></div>
    <div id="s-yapistir"></div>
    <div id="s-icerik"><div class="iskelet" style="height:240px"></div></div>`;
  $("#s-yapistir-ac").onclick = () => (SG.veri ? sgkYapistir() : toast("SGK listesi yüklenmedi ya da henüz açılmadı.", true));
  $("#s-yeni").onclick = () => { SG.form = { durum: "AKTİF", vaka: "HASTALIK" }; sgkCiz(); $("#s-form")?.scrollIntoView({ block: "center" }); };
  try { SG.veri = await api("/api/sgk"); }
  catch (e) {
    $("#s-icerik").innerHTML = `<div class="uyari ${e.dosya_yok ? "dikkat" : "hata"}">${IKON.uyari}<div>${esc(e.hata)}<br><a href="#dosyalar">Dosyalar sayfasına git →</a></div></div>`;
    return;
  }
  sgkCiz();
}

function sgkFormu(f, bolumler, kadrolar) {
  const yeni = !f.satir;
  return `<section class="pkart" id="s-form"><header><div><h2>${yeni ? "Yeni rapor" : `${esc(f.ad)}: raporu düzelt`}</h2>
      <p>${yeni ? "Yeni satır listenin sonuna eklenir" : "TC kimlik no gizlidir; değiştirmek için yeni numarayı yazın, boş bırakırsanız aynen kalır"}</p></div></header>
    <form class="izin-form" style="margin:0 22px 18px" id="s-f">
      <label class="alan">Ad Soyad<input name="ad" list="adlar" value="${esc(f.ad || "")}" required autocomplete="off"></label>
      <label class="alan">TC kimlik no<input name="tc" inputmode="numeric" maxlength="11" placeholder="${yeni ? "11 hane" : esc(f.tc || "")}"></label>
      <label class="alan">Sicil<input name="sicil" value="${esc(f.sicil || "")}"></label>
      <label class="alan">Vaka<select name="vaka">${SG.veri.vakalar.map((v) => `<option value="${v}" ${f.vaka === v ? "selected" : ""}>${VAKA_AD[v] || v}</option>`).join("")}</select></label>
      <label class="alan">Poliklinik (başlangıç)<input type="date" name="bas" value="${esc(f.bas || "")}" required></label>
      <label class="alan">İşbaşı / kontrol<input type="date" name="bit" value="${esc(f.bit || "")}"></label>
      <label class="alan">Durum<select name="durum"><option ${f.durum !== "PASİF" ? "selected" : ""}>AKTİF</option><option ${f.durum === "PASİF" ? "selected" : ""}>PASİF</option></select></label>
      <label class="alan">Bölüm<input name="bolum" list="s-bolumler" value="${esc(f.bolum || "")}"></label>
      <label class="alan">Kadro<input name="kadro" list="s-kadrolar" value="${esc(f.kadro || "")}"></label>
      <datalist id="s-bolumler">${bolumler.map((b) => `<option value="${esc(b)}">`).join("")}</datalist>
      <datalist id="s-kadrolar">${kadrolar.map((b) => `<option value="${esc(b)}">`).join("")}</datalist>
      <div class="izin-form-dugme"><button class="btn btn-ana" type="submit">Kaydet</button><button class="btn btn-ikincil" type="button" id="s-iptal">Vazgeç</button></div>
    </form></section>`;
}

// Süzülmüş SGK listesini Excel'in doğrudan açtığı dosya olarak indirir (TC gizli haliyle)
function sgkAktar(liste) {
  if (!liste.length) return toast("Aktarılacak kayıt yok.", true);
  const hucre = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const basliklar = ["Ad Soyad", "Sicil", "TC (gizli)", "Bölüm", "Kadro", "Vaka", "Poliklinik Tarihi", "İşbaşı/Kontrol Tarihi", "Gün", "Aktif/Pasif"];
  const satirlar = liste.map((k) => [k.ad, k.sicil, k.tc, k.bolum, k.kadro, VAKA_AD[k.vaka] || k.vaka, isoTr(k.bas), isoTr(k.bit), k.gun ?? "", k.durum]);
  const metin = "﻿" + [basliklar, ...satirlar].map((s) => s.map(hucre).join(";")).join("\r\n");
  const parca = [SG.yil === "tum" ? "tum-yillar" : SG.yil, SG.durum && trNorm(SG.durum).toLowerCase(), SG.vaka && trNorm(SG.vaka).toLowerCase().replace(/ /g, "-")].filter(Boolean).join("-");
  const [y, a, g] = D.bugun.split("-");
  const url = URL.createObjectURL(new Blob([metin], { type: "text/csv;charset=utf-8" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `${a}-${g}-${y}-sgk-raporlari-${parca}.csv` });
  document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  toast(`${liste.length} kayıt Excel'e aktarıldı.`);
}

function sgkCiz() {
  const kap = $("#s-icerik");
  if (!kap || !SG.veri) return;
  P.grafikler.forEach((g) => g.dispose()); P.grafikler = [];
  const hepsi = SG.veri.kayitlar;
  const yillar = [...new Set(hepsi.map((k) => (k.bas || "").slice(0, 4)).filter(Boolean))].sort().reverse();
  const bolumler = [...new Set(hepsi.map((k) => k.bolum).filter(Boolean))].sort((a, b) => a.localeCompare(b, "tr"));
  const kadrolar = [...new Set(hepsi.map((k) => k.kadro).filter(Boolean))].sort((a, b) => a.localeCompare(b, "tr"));
  const yilda = hepsi.filter((k) => SG.yil === "tum" || (k.bas || "").startsWith(SG.yil));
  const q = trNorm(SG.ara);
  const l = yilda.filter((k) => (!SG.vaka || k.vaka === SG.vaka) && (!SG.durum || k.durum === SG.durum) && (!SG.bolum || k.bolum === SG.bolum)
    && (!q || trNorm(`${k.ad} ${k.sicil} ${k.bolum}`).includes(q))).sort((a, b) => (b.bas || "").localeCompare(a.bas || ""));
  const topGun = yilda.reduce((t, k) => t + (k.gun || 0), 0), kisi = new Set(yilda.map((k) => trNorm(k.ad))).size;
  const vakaSay = (v) => yilda.filter((k) => k.vaka === v).length;
  const bugun = D.bugun, suren = hepsi.filter((k) => k.bas && k.bas <= bugun && (!k.bit || k.bit > bugun));
  // en çok raporlu kişiler
  const kisiler = {};
  yilda.forEach((k) => { const a = trNorm(k.ad); const x = (kisiler[a] ??= { ad: k.ad, bolum: k.bolum, adet: 0, gun: 0 }); x.adet++; x.gun += k.gun || 0; });
  const enCok = Object.values(kisiler).sort((a, b) => b.gun - a.gun || b.adet - a.adet).slice(0, 10);
  const kutu = (sinif, etiket, deger, alt) => `<div class="pkpi ${sinif}"><div class="pkpi-ust"><span>${etiket}</span></div><div class="pkpi-deger">${deger}</div><div class="pkpi-alt">${alt}</div></div>`;
  kap.innerHTML = `
    <div class="gecis" id="s-yil" style="margin-bottom:14px">${yillar.map((y) => `<button data-y="${y}" class="${SG.yil === y ? "aktif" : ""}">${y}</button>`).join("")}<button data-y="tum" class="${SG.yil === "tum" ? "aktif" : ""}">Tümü</button></div>
    <div class="pkpiler">
      ${kutu("koyu", "Rapor sayısı", sayiTr(yilda.length), SG.yil === "tum" ? `${yillar.at(-1) || ""}–${yillar[0] || ""}` : `${SG.yil} yılı`)}
      ${kutu("", "Raporlu kişi", sayiTr(kisi), `Kişi başı ${kisi ? sayiTr(yilda.length / kisi) : 0} rapor`)}
      ${kutu("mor", "Toplam rapor günü", sayiTr(topGun), `Rapor başı ortalama ${yilda.length ? sayiTr(topGun / yilda.length) : 0} gün`)}
      ${kutu("kirmizi", "İş kazası", vakaSay("IS KAZASI"), `${yilda.length ? Math.round((vakaSay("IS KAZASI") / yilda.length) * 100) : 0}% · hastalık ${vakaSay("HASTALIK")}`)}
      ${kutu("", "Analık", vakaSay("ANALIK"), "Doğum raporu")}
      ${kutu("acik", "Bugün raporlu", suren.length, suren.slice(0, 3).map((k) => esc(k.ad)).join(", ") || "Kimse yok")}
    </div>
    ${SG.form ? sgkFormu(SG.form, bolumler, kadrolar) : ""}
    <div class="pizgara bir-bir">
      <section class="pkart"><header><div><h2>Aylara göre rapor sayısı</h2><p>${SG.yil === "tum" ? "Tüm yıllar, ay ay" : `${SG.yil} yılı`} · vaka türüne göre</p></div></header>
        <div class="grafik" id="g-sgk-ay" style="height:260px"></div></section>
      <section class="pkart"><header><div><h2>Bölümlere göre rapor günü</h2><p>Bir bölüme tıklayınca liste o bölüme süzülür</p></div></header>
        <div class="grafik" id="g-sgk-bolum" style="height:260px"></div></section>
    </div>
    <section class="pkart"><header><div><h2>En çok raporlu personel</h2><p>${SG.yil === "tum" ? "Tüm yıllar" : SG.yil} · toplam rapor gününe göre</p></div></header>
      <div class="izin-detay">${tablo(["Ad Soyad", "Bölüm", "Rapor", "Toplam gün"], enCok.map((x) => `<tr><td><b>${esc(x.ad)}</b></td><td>${esc(x.bolum)}</td><td class="sayi">${x.adet}</td>
        <td class="sayi"><span class="bakiye-rozet ${x.gun >= 30 ? "eksi" : ""}">${x.gun} gün</span></td></tr>`), "Kayıt yok.")}</div></section>
    <section class="pkart" id="s-liste"><header><div><h2>Rapor listesi</h2><p>${l.length} kayıt${l.length > SG.limit ? ` · ilk ${SG.limit} gösteriliyor` : ""} · kaynak: ${esc(SG.veri.dosya)}</p></div>
      <div class="lejant">${l.length > SG.limit ? `<button class="mini-btn" id="s-tumu">Tümünü göster (${l.length})</button>` : ""}
        <button class="mini-btn" id="s-aktar" title="Şu anki süzgeçteki kayıtları Excel'e aktarır">${IKON.excel}Excel'e aktar (${l.length})</button></div></header>
      <div class="liste-arac"><div class="liste-suz">
        <div class="arama">${IKON.ara}<input id="s-ara" placeholder="İsim, sicil veya bölüm ara" value="${esc(SG.ara)}"></div>
        <select id="s-vaka"><option value="">Tüm vakalar</option>${SG.veri.vakalar.map((v) => `<option value="${v}" ${SG.vaka === v ? "selected" : ""}>${VAKA_AD[v] || v}</option>`).join("")}</select>
        <select id="s-durum"><option value="">Aktif + pasif</option><option ${SG.durum === "AKTİF" ? "selected" : ""}>AKTİF</option><option ${SG.durum === "PASİF" ? "selected" : ""}>PASİF</option></select>
        <select id="s-bolum"><option value="">Tüm bölümler</option>${bolumler.map((b) => `<option ${SG.bolum === b ? "selected" : ""}>${esc(b)}</option>`).join("")}</select>
      </div></div>
      <div class="izin-detay">${tablo(["Ad Soyad", "Sicil", "TC", "Bölüm", "Kadro", "Vaka", "Başlangıç", "İşbaşı", "Gün", "Durum", ""], l.slice(0, SG.limit).map((k) => `<tr>
        <td><b>${esc(k.ad)}</b></td><td class="sayi">${esc(k.sicil)}</td><td class="sayi">${esc(k.tc)}</td><td>${esc(k.bolum)}</td><td>${esc(k.kadro)}</td>
        <td><span class="rozet" style="background:${VAKA_RENK[k.vaka] || "#7F8C8D"}1F;color:${VAKA_RENK[k.vaka] || "#555"}">${esc(VAKA_AD[k.vaka] || k.vaka)}</span></td>
        <td class="sayi">${isoTr(k.bas)}</td><td class="sayi">${isoTr(k.bit)}</td><td class="sayi">${k.gun ?? "-"}</td><td>${esc(k.durum)}</td>
        <td class="islemler"><button class="mini-btn" data-duz="${k.satir}">Düzelt</button><button class="mini-btn tehlike" data-sil="${k.satir}">Sil</button></td></tr>`), "Bu süzgeçle kayıt yok.")}</div>
      ${l.length > SG.limit ? `<p style="text-align:center;padding-bottom:16px"><button class="btn btn-ikincil" id="s-daha">${l.length - SG.limit} kayıt daha var · tümünü göster</button></p>` : ""}
    </section>`;

  $("#s-yil").onclick = (e) => { const b = e.target.closest("[data-y]"); if (b) { SG.yil = b.dataset.y; SG.limit = 100; sgkCiz(); } };
  const ara = $("#s-ara"); ara.oninput = () => { const k = ara.selectionStart; SG.ara = ara.value; SG.limit = 100; sgkCiz(); const y = $("#s-ara"); y.focus(); y.setSelectionRange(k, k); };
  $("#s-vaka").onchange = (e) => { SG.vaka = e.target.value; sgkCiz(); };
  $("#s-durum").onchange = (e) => { SG.durum = e.target.value; sgkCiz(); };
  $("#s-bolum").onchange = (e) => { SG.bolum = e.target.value; sgkCiz(); };
  const tumu = () => { SG.limit = Infinity; sgkCiz(); };
  $("#s-daha")?.addEventListener("click", tumu);
  $("#s-tumu")?.addEventListener("click", tumu);
  $("#s-aktar").onclick = () => sgkAktar(l);
  kap.querySelectorAll("[data-duz]").forEach((b) => (b.onclick = () => {
    SG.form = { ...hepsi.find((k) => String(k.satir) === b.dataset.duz) }; sgkCiz(); $("#s-form")?.scrollIntoView({ block: "center" }); }));
  kap.querySelectorAll("[data-sil]").forEach((b) => (b.onclick = async () => {
    const k = hepsi.find((x) => String(x.satir) === b.dataset.sil);
    if (!confirm(`${k.ad} · ${isoTr(k.bas)} tarihli ${VAKA_AD[k.vaka] || k.vaka} raporu silinsin mi? (Önce yedek alınır.)`)) return;
    try { SG.veri = await api("/api/sgk-sil", { satir: k.satir, imza: k.imza }); toast("Rapor silindi."); sgkCiz(); }
    catch (err) { toast(err.hata || "Silinemedi.", true); }
  }));
  const f = $("#s-f");
  if (f) {
    $("#s-iptal").onclick = () => { SG.form = null; sgkCiz(); };
    f.onsubmit = async (e) => {
      e.preventDefault();
      const kayit = Object.fromEntries(new FormData(f));
      try {
        SG.veri = await api("/api/sgk-kaydet", { kayit, satir: SG.form.satir || null, imza: SG.form.imza || null });
        toast(SG.form.satir ? "Rapor güncellendi." : "Yeni rapor eklendi.");
        SG.yil = (kayit.bas || "").slice(0, 4) || SG.yil; SG.form = null; sgkCiz();
      } catch (err) { toast(err.hata || "Kaydedilemedi.", true); }
    };
  }
  // grafikler
  const vakalar = SG.veri.vakalar.filter((v) => yilda.some((k) => k.vaka === v));
  const aylar = SG.yil === "tum" ? [...new Set(yilda.map((k) => (k.bas || "").slice(0, 7)).filter(Boolean))].sort() : AYLAR.map((_, i) => `${SG.yil}-${String(i + 1).padStart(2, "0")}`);
  const ayEtiket = (a) => `${AYLAR[+a.slice(5, 7) - 1]}${SG.yil === "tum" ? ` ${a.slice(2, 4)}` : ""}`;
  grafikKur("g-sgk-ay", { legend: { bottom: 0, icon: "roundRect", itemWidth: 10, itemHeight: 10, textStyle: { color: RENK.soluk, fontSize: 12 } },
    grid: { left: 8, right: 12, top: 14, bottom: 30, containLabel: true }, tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: eksen({ type: "category", data: aylar.map(ayEtiket) }), yAxis: eksen({ type: "value", minInterval: 1 }),
    series: vakalar.map((v) => ({ name: VAKA_AD[v] || v, type: "bar", stack: "v", barMaxWidth: 26, itemStyle: { color: VAKA_RENK[v] || "#7F8C8D" },
      data: aylar.map((a) => yilda.filter((k) => k.vaka === v && (k.bas || "").startsWith(a)).length) })) });
  const bolumGun = {};
  yilda.forEach((k) => (bolumGun[k.bolum || "Belirsiz"] = (bolumGun[k.bolum || "Belirsiz"] || 0) + (k.gun || 0)));
  const bs = Object.entries(bolumGun).sort((a, b) => b[1] - a[1]).slice(0, 12);
  grafikKur("g-sgk-bolum", { grid: { left: 8, right: 40, top: 6, bottom: 6, containLabel: true }, tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: eksen({ type: "value", splitLine: { show: false }, axisLabel: { show: false } }),
    yAxis: eksen({ type: "category", inverse: true, data: bs.map((x) => x[0]), axisLabel: { color: RENK.murekkep, fontSize: 12 } }),
    series: [{ name: "Rapor günü", type: "bar", barMaxWidth: 16, data: bs.map((x) => x[1]), itemStyle: { color: RENK.izinli, borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: "right", color: RENK.murekkep, fontWeight: 700 } }] },
    (p) => { SG.bolum = SG.bolum === p.name ? "" : p.name; sgkCiz(); $("#s-liste")?.scrollIntoView({ block: "start" }); });
}

function ayGrafigi(v) {
  const g = v.aylik.gunluk;
  grafikKur("g-ay", {
    grid: { left: 8, right: 16, top: 22, bottom: 6, containLabel: true },
    tooltip: { trigger: "axis", formatter: (p) => { const x = g[p[0].dataIndex];
      return `<b>${x.gun}</b><br>Devamsız: <b>${x.devamsiz}</b> (%${String(x.oran).replace(".", ",")})<br>İzinli: ${x.izinli}<br>Gelen: ${x.mevcut}`; } },
    xAxis: eksen({ type: "category", data: g.map((x) => x.gun) }),
    yAxis: eksen({ type: "value", axisLabel: { formatter: "%{value}", color: RENK.soluk, fontSize: 12 } }),
    series: [{ type: "bar", barMaxWidth: 34, data: g.map((x) => x.oran), itemStyle: { color: RENK.devamsiz, borderRadius: [5, 5, 0, 0] },
      label: { show: g.length <= 16, position: "top", fontWeight: 700, color: RENK.murekkep, formatter: (p) => `%${String(p.value).replace(".", ",")}` } }],
  });
}

async function belgeOlustur(gun, saat, btn, uzerineYaz = false) {
  if (btn) btn.disabled = true;
  toast("Rapor belgesi hazırlanıyor, birkaç saniye sürebilir…");
  try {
    const y = await api("/api/rapor-belgesi", { gun, saat, uzerine_yaz: uzerineYaz });
    toast(`${y.ad} oluşturuldu ve açıldı.`);
  } catch (e) {
    if (e.kod === 409) {
      if (btn) btn.disabled = false;
      if (await onayla("Bu tarihli belge zaten var", `${trTarih(gun)} tarihli rapor belgesi daha önce oluşturulmuş. Güncel verilerle yeniden oluşturulsun mu?`, "Yeniden oluştur"))
        return belgeOlustur(gun, saat, btn, true);
    } else toast(e.hata || "Belge oluşturulamadı.", true);
  }
  if (btn) btn.disabled = false;
}
