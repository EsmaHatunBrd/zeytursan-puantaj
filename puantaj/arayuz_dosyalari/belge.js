"use strict";
// Yazdırılabilir rapor belgesi (A4). Sunucu bu sayfayı yerel Edge ile PDF'e çevirir; tarayıcıda açılırsa Ctrl+P ile de yazdırılabilir.
// İçerik akarak dolar (zorla sayfa sonu yok); kutular bölünmez, 14 satırdan uzun listeler sayfa sonunda bölünebilir.
const R = { kadrolu: "#3F7A1F", mevsimlik: "#7FB23A", iceride: "#3F7A1F", cikti: "#B5C4A8", henuz: "#2E86C1",
  devamsiz: "#C0392B", izinli: "#8E44AD", murekkep: "#1A331C", soluk: "#5B6B5B", cizgi: "#E3E9DC" };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sayi = (n) => Number(n).toLocaleString("tr-TR", { maximumFractionDigits: 1 });
const q = new URLSearchParams(location.search);
const UZUN = 14;  // bundan uzun tablolu kutular sayfa sonunda bölünebilir

function grafik(id, secenek) {
  const g = echarts.init(document.getElementById(id), null, { renderer: "svg" });
  g.setOption({ animation: false, textStyle: { fontFamily: "Segoe UI", color: R.murekkep }, ...secenek });
}
const eksen = (ek = {}) => ({ axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: R.cizgi } },
  axisLabel: { color: R.soluk, fontSize: 9.5 }, ...ek });
const tablo = (basliklar, satirlar, bos) => satirlar.length
  ? `<table><thead><tr>${basliklar.map((b) => `<th class="${b.endsWith("#") ? "s" : ""}">${b.replace("#", "")}</th>`).join("")}</tr></thead><tbody>${satirlar.join("")}</tbody></table>`
  : `<div class="bos">${bos}</div>`;
const kutu = (satirSayisi, icerik, stil = "") => `<div class="kutu${satirSayisi > UZUN ? " uzun" : ""}"${stil ? ` style="${stil}"` : ""}>${icerik}</div>`;
const bant = (v) => `<div class="bant"><img src="logo-koyu-zemin.png" alt="Zeytursan"><div>
  <h1>Günlük Puantaj ve İK Raporu</h1><div class="alt">${esc(v.gun)} ${esc(v.gun_adi)} · saat ${esc(v.saat)} itibarıyla</div></div></div>`;

function vardiyaOzeti(v) {
  const s = {};
  for (const k of v.kisiler || []) {
    if (k.tur === "stajyer") continue;
    const d = (s[k.vardiya || "Vardiya bilgisi yok"] ??= { toplam: 0, gelen: 0, henuz: 0, devamsiz: 0, izin: 0 });
    d.toplam += 1;
    if (k.tur === "iceride" || k.tur === "mevcut") d.gelen += 1;
    else if (d[k.tur] !== undefined) d[k.tur] += 1;
  }
  const sira = (a) => { const m = /^(\d{2}):(\d{2})/.exec(a); return m ? +m[1] * 60 + +m[2] : 9999; };
  return Object.entries(s).sort((a, b) => sira(a[0]) - sira(b[0]));
}

async function basla() {
  let v;
  try {
    const y = await fetch(`/api/pano?gun=${q.get("gun") || ""}${q.get("saat") ? `&saat=${q.get("saat")}` : ""}`);
    v = await y.json();
    if (!y.ok) throw v;
  } catch (e) { document.getElementById("belge").innerHTML = `<div id="hata">${esc(e.hata || "Veri alınamadı.")}</div>`; return; }
  document.title = `Puantaj Rapor Belgesi ${v.gun}`;
  const kalan = v.izin_departman.reduce((t, d) => t + d.kalan, 0), eksi = v.izin_departman.reduce((t, d) => t + d.eksi, 0);
  const dusulen = v.izin_departman.reduce((t, d) => t + d.kullanilan, 0);
  const oran = (n) => (v.toplam ? `%${Math.round((n / v.toplam) * 100)}` : "");
  const durumSira = v.kadro.map((g) => g.grup).filter((g) => v.grup_durum[g]);
  const a = v.aylik;
  const vo = vardiyaOzeti(v);
  const PBI_K = 1.12;  // Power BI görselinin PDF'teki büyütmesi (470 px -> ~526 px); 1. sayfaya devamsızlar da sığsın

  const onceki = (v.kesin_gunler || []).slice(0, 1).map((g) => {
    const tatil = g.tatil.reduce((t, x) => t + x.sayi, 0);
    return kutu(Math.max(g.devamsiz_izinli.length, g.eksik_kart.length), `<h2>Önceki Gün: ${esc(g.gun)} ${esc(g.gun_adi)} (Kesinleşmiş)</h2>
      <div class="aciklama">Hafta tatili: ${tatil ? `${tatil} kişi (${g.tatil.map((t) => `${esc(t.departman)} ${t.sayi}`).join(", ")})` : "yok"} · devamsızlık sayılmaz</div>
      <div class="izgara bir-bir" style="margin:0">
        <div><div class="aciklama"><b>Devamsız / İzinli (${g.devamsiz_izinli.length})</b></div>
          ${tablo(["Ad Soyad", "Departman", "Durum"], g.devamsiz_izinli.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="kisa ${k.durum === "DEVAMSIZ" ? "eksi" : ""}">${esc(String(k.durum).replace(" Raporu)", ")"))}</td></tr>`), "Devamsız ya da izinli yok.")}</div>
        <div><div class="aciklama"><b>Olası Eksik Kart (${g.eksik_kart.length})</b> · gece vardiyası nedeniyle hatalı olabilir</div>
          ${tablo(["Ad Soyad", "Departman", "Giriş#", "Çıkış#"], g.eksik_kart.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="s">${esc(k.giris)}</td><td class="s">${esc(k.cikis)}</td></tr>`), "Eksik kart yok.")}</div>
      </div>`, "margin-bottom:10px");
  }).join("");

  const haftaSonu = (v.hafta_sonu || []).length || v.hafta_sonu_uyari ? kutu(Math.max(0, ...(v.hafta_sonu || []).map((g) => g.kisiler.length)), `<h2>Hafta Sonu Mesaisi</h2>
      ${v.hafta_sonu_uyari ? `<div class="aciklama eksi">${esc(v.hafta_sonu_uyari)}</div>` : ""}
      <div class="izgara bir-bir" style="margin:0">${(v.hafta_sonu || []).map((g) => `<div><div class="aciklama"><b>${esc(g.gun)} ${esc(g.gun_adi)}</b> · ${g.kisiler.length} kişi${g.plan ? ` · planlı ${g.plan.planli.length}, planlı olup gelmeyen ${g.plan.planli.filter((x) => !x.geldi).length}` : ""}</div>
        ${g.plan && g.plan.planli.some((x) => !x.geldi) ? `<div class="aciklama"><b>Planlı olup gelmeyen:</b> ${g.plan.planli.filter((x) => !x.geldi).map((x) => `${esc(x.ad)} (${esc(x.departman)})`).join(", ")}</div>` : ""}
        ${g.plan && g.plan.plansiz.length ? `<div class="aciklama"><b>Plan dışı gelen:</b> ${g.plan.plansiz.map(esc).join(", ")}</div>` : ""}
        ${tablo(["Ad Soyad", "Departman", "Giriş#", "Çıkış#"], g.kisiler.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="s">${esc(k.giris)}</td><td class="s">${esc(k.cikis)}</td></tr>`), "Kimse gelmedi.")}</div>`).join("")}</div>`, "margin-bottom:10px") : "";

  const izinBasliklar = dusulen ? ["Departman", "Kişi#", "Sonradan düşülen#", "Kalan gün#", "Eksi#"] : ["Departman", "Kişi#", "Kalan gün#", "Eksi#"];
  const izinSatir = (d) => `<tr><td>${esc(d.departman)}</td><td class="s">${d.kisi}</td>${dusulen ? `<td class="s">${sayi(d.kullanilan)}</td>` : ""}<td class="s"><b>${sayi(d.kalan)}</b></td><td class="s ${d.eksi ? "eksi" : ""}">${d.eksi || "-"}</td></tr>`;

  document.getElementById("belge").innerHTML = `
    ${bant(v)}
    <div class="kpiler">
      <div class="kpi koyu"><span>Aktif çalışan</span><b>${v.toplam}</b><small>Kadrolu ${v.kadrolu} · Mevsimlik ${v.mevsimlik}</small></div>
      <div class="kpi"><span>Bugün içeride</span><b>${v.iceride}</b><small>Toplamın ${oran(v.iceride)}'i</small></div>
      <div class="kpi kirmizi"><span>Devamsız</span><b>${v.devamsiz}</b><small>${v.henuz ? `${v.henuz} kişinin vardiyası başlamadı` : "Kart okutmayanlar dahil"}</small></div>
      <div class="kpi mor"><span>İzinli / raporlu</span><b>${v.izinli}</b><small>Bugün</small></div>
      <div class="kpi"><span>Kalan yıllık izin</span><b>${v.izin_kisiler.length ? sayi(kalan) : "–"}</b><small>${v.izin_kisiler.length ? `${eksi} kişi eksi bakiyede` : "İzin raporu yok"}</small></div>
    </div>
    <div class="kutu pbi" style="margin-bottom:10px"><div id="g-kadro" style="width:${Math.round(PBI_G * PBI_K)}px;height:${Math.round(pbiYukseklik(v.kadro.length) * PBI_K)}px"></div></div>
    <div class="izgara bir-bir">
      <div class="kutu"><h2>Bugünün Durumu (Gruplara Göre)</h2>
        <div id="g-durum" style="width:330px;height:${durumSira.length * 27 + 46}px"></div></div>
      <div class="kutu"><h2>Bu Ayın Devamsızlık Oranı</h2><div class="aciklama">${a.rapor_gunu} rapor günü · ortalama %${String(a.oran).replace(".", ",")}</div>
        <div id="g-ay" style="width:330px;height:${durumSira.length * 27 + 30}px"></div></div>
    </div>
    <div class="izgara bir-bir">
      ${kutu(v.devamsizlar.length, `<h2>Devamsız Personel (${v.devamsizlar.length})</h2>
        ${tablo(["Ad Soyad", "Departman", "Vardiya"], v.devamsizlar.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td>${esc(k.vardiya)}</td></tr>`), "Devamsız personel yok.")}`)}
      ${kutu(v.gec_girenler.length, `<h2>Geç Giriş (${v.gec_esik} dk ve üzeri) (${v.gec_girenler.length})</h2>
        ${tablo(["Ad Soyad", "Departman", "Giriş#", "Gecikme#", "Açıklama"], v.gec_girenler.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="s">${esc(k.giris)}</td><td class="s">${k.gecikme} dk</td><td>${esc(k.aciklama && k.aciklama !== "-" ? k.aciklama : "")}</td></tr>`), "Geç giriş yok.")}`)}
    </div>
    ${kutu(vo.length, `<h2>Vardiya Özeti</h2>
      ${tablo(["Vardiya", "Planlı#", "Gelen#", "Vardiyası başlamadı#", "Devamsız#", "İzinli / raporlu#"], vo.map(([ad, s]) =>
        `<tr><td><b>${esc(ad)}</b></td><td class="s">${s.toplam}</td><td class="s">${s.gelen}</td><td class="s">${s.henuz}</td><td class="s ${s.devamsiz ? "eksi" : ""}">${s.devamsiz}</td><td class="s">${s.izin}</td></tr>`), "Vardiya bilgisi yok.")}`, "margin-bottom:10px")}
    ${onceki}
    ${haftaSonu}
    <div class="izgara bir-bir">
      <div>
        ${kutu(v.takip.length, `<h2>İK Takip Listesi (${v.takip.length})</h2><div class="aciklama">Üretilmiş günlük raporlardan çıkarılan hatırlatma listesidir, hukuki değerlendirme değildir.</div>
          ${tablo(["Ad Soyad", "Departman", "Durum", "Ayrıntı"], v.takip.map((t) => `<tr><td><b>${esc(t.ad)}</b></td><td>${esc(t.departman)}</td>
            <td class="seviye${t.seviye}">${esc(t.baslik)}</td><td>${esc(t.ayrinti)}</td></tr>`), "Takip gerektiren durum yok.")}`, "margin-bottom:10px")}
        ${kutu(a.en_cok_devamsiz.length, `<h2>Bu Ay Devamsız Olanlar (${a.en_cok_devamsiz.length})</h2>
          ${tablo(["Ad Soyad", "Departman", "Gün#", "Tarihler"], a.en_cok_devamsiz.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="s">${k.gun}</td><td>${esc(k.tarihler.join(", "))}</td></tr>`), "Bu ay devamsızlık yok.")}`)}
      </div>
      ${kutu(a.departmanlar.length, `<h2>Departman Bazında Devamsızlık (Bu Ay)</h2><div class="aciklama">Kişi-gün üzerinden; vardiyası başlamamış olanlar sayılmaz</div>
        ${tablo(["Departman", "Kişi-gün#", "Devamsız#", "İzinli#", "Oran#"], a.departmanlar.map((d) =>
          `<tr><td>${esc(d.departman)}</td><td class="s">${d.gun}</td><td class="s">${d.devamsiz}</td><td class="s">${d.izinli}</td><td class="s ${d.oran >= 10 ? "eksi" : ""}">%${String(d.oran).replace(".", ",")}</td></tr>`), "Bu ay rapor yok.")}`)}
    </div>
    <div class="izgara bir-bir">
      ${kutu(v.izinliler.length, `<h2>Raporlu / İzinli Personel (${v.izinliler.length})</h2>
        ${tablo(["Ad Soyad", "Departman", "Durum"], v.izinliler.map((k) => `<tr><td><b>${esc(k.ad)}</b></td><td>${esc(k.departman)}</td><td class="kisa">${esc(String(k.izin).replace(" Raporu)", ")"))}</td></tr>`), "İzinli personel yok.")}`)}
      ${kutu(v.izin_departman.length, `<h2>Mavi Yaka Yıllık İzin Bakiyeleri</h2><div class="aciklama">${v.izin_kaynagi ? `Kaynak: ${esc(v.izin_kaynagi)}${v.izin_bakiye_tarihi ? ` (${esc(v.izin_bakiye_tarihi)} itibarıyla; sonraki kullanım ve hakedişler işlenmiştir)` : ""}` : "Yıllık izin raporu yüklenmedi"}</div>
        ${tablo(izinBasliklar, v.izin_departman.map(izinSatir)
          .concat(v.izin_departman.length ? [`<tr><td><b>TOPLAM</b></td><td class="s"><b>${v.izin_kisiler.length}</b></td>${dusulen ? `<td class="s"><b>${sayi(dusulen)}</b></td>` : ""}<td class="s"><b>${sayi(kalan)}</b></td><td class="s eksi">${eksi}</td></tr>`] : []), "İzin bakiyesi verisi yok.")}`)}
    </div>
    <div class="dip"><span>Zeytursan Günlük Puantaj · veriler yerel bilgisayarda işlenmiştir</span><span>Oluşturma: ${new Date().toLocaleString("tr-TR")}</span></div>`;

  // Departman (Grup) tablosu: İK Panosu ile aynı Power BI görünümü (pbi_grafik.js)
  grafik("g-kadro", pbiSecenek(v, PBI_K));
  const seri = (ad, alan, renk, yazi, kumeler, veri) => ({ name: ad, type: "bar", stack: "t", barWidth: 16, data: veri,
    itemStyle: { color: renk, borderColor: "#fff", borderWidth: 1.5 },
    label: { show: true, color: yazi, fontSize: 9, fontWeight: 700, formatter: (p) => (p.value >= kumeler ? p.value : "") } });
  const durumlar = [["İçeride", "iceride", R.iceride, "#fff"], ["Çıkış yaptı", "cikti", R.cikti, R.murekkep], ["Vardiyası başlamadı", "henuz", R.henuz, "#fff"],
    ["Devamsız", "devamsiz", R.devamsiz, "#fff"], ["İzinli / raporlu", "izinli", R.izinli, "#fff"]].filter(([, al]) => durumSira.some((g) => v.grup_durum[g][al]));
  grafik("g-durum", { legend: { bottom: 0, icon: "roundRect", itemWidth: 8, itemHeight: 8, itemGap: 6, textStyle: { fontSize: 8.5, color: R.soluk } },
    grid: { left: 4, right: 8, top: 2, bottom: 30, containLabel: true },
    xAxis: eksen({ type: "value", splitLine: { show: false }, axisLabel: { show: false } }),
    yAxis: eksen({ type: "category", inverse: true, data: durumSira, axisLabel: { color: R.murekkep, fontSize: 9.5, fontWeight: 600 } }),
    series: durumlar.map(([ad, al, renk, yazi]) => seri(ad, al, renk, yazi, 5, durumSira.map((g) => v.grup_durum[g][al]))) });
  grafik("g-ay", { grid: { left: 4, right: 8, top: 16, bottom: 4, containLabel: true },
    xAxis: eksen({ type: "category", data: a.gunluk.map((g) => g.gun) }), yAxis: eksen({ type: "value", axisLabel: { formatter: "%{value}", color: R.soluk, fontSize: 9 } }),
    series: [{ type: "bar", barMaxWidth: 26, data: a.gunluk.map((g) => g.oran), itemStyle: { color: R.devamsiz, borderRadius: [3, 3, 0, 0] },
      label: { show: a.gunluk.length <= 16, position: "top", fontSize: 9, fontWeight: 700, color: R.murekkep, formatter: (p) => `%${String(p.value).replace(".", ",")}` } }] });
  document.body.dataset.hazir = "1";
}
basla();
