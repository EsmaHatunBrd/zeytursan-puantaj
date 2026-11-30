"use strict";
// Power BI "Departman (Grup) Aktif Çalışan Kişi Sayıları" ekranının aynısı. İK Panosu (uygulama.js) ve
// PDF rapor belgesi (belge.js) aynı ayarı kullanır; ikisinde de esc() tanımlıdır.
const PBI = { kadrolu: "#2582F8", sezonluk: "#2A0099", baslik: "#E8636B", yazi: "#252423", soluk: "#605E5C", toplam: "#4F4F4F" };

// İK'nın Power BI ekran görüntüsünden ölçülen yerleşim (470 x 286 piksel, 6 grup):
// çubuklar x=162'de başlar, 21 px kalın, satır aralığı 27,6 px, ilk satır y=100; en uzun çubuk 261 px;
// pasta merkezi (369,5; 183,5) yarıçap 29,5; toplam sayı sağ altta. k: büyütme oranı.
const PBI_G = 470, PBI_SATIR = 27.6;
const pbiYukseklik = (n) => Math.round(286 + Math.max(0, n - 6) * PBI_SATIR);

function pbiSecenek(v, k = 1) {
  const font = '"Segoe UI", "Segoe UI Variable Text", Arial, sans-serif';
  const n = v.kadro.length, Y = pbiYukseklik(n), enCok = Math.max(1, ...v.kadro.map((x) => x.kadrolu + x.mevsimlik));
  const seri = (ad, alan, renk) => ({ name: ad, type: "bar", stack: "t", barWidth: 21 * k, data: v.kadro.map((x) => x[alan]),
    itemStyle: { color: renk }, emphasis: { focus: "series" },
    label: { show: true, color: "#fff", fontWeight: 400, fontSize: 12.5 * k, fontFamily: font, formatter: (p) => (p.value >= 4 ? p.value : "") } });
  const pastaY = 183.5 + (Y - 286) / 2;
  return {
    textStyle: { fontFamily: font },
    tooltip: { trigger: "item", formatter: (p) => p.seriesType === "pie"
      ? `${p.marker}${p.name}: <b>${p.value}</b> (%${Math.round(p.percent)})`
      : `<b>${esc(p.name)}</b><br>${p.marker}${p.seriesName}: <b>${p.value}</b>` },
    graphic: [
      { type: "rect", left: 1.5 * k, top: 1.5 * k, z: -1, silent: true,
        shape: { width: (PBI_G - 6) * k, height: (Y - 6) * k, r: 20 * k },
        style: { fill: "#fff", stroke: "#989898", lineWidth: 2.2 * k, shadowBlur: 4 * k, shadowColor: "rgba(0,0,0,.22)", shadowOffsetX: 2 * k, shadowOffsetY: 2.5 * k } },
      { type: "text", left: 17 * k, top: 17 * k, silent: true,
        style: { text: "Departman (Grup) Aktif Çalışan Kişi Sayıları", fill: PBI.baslik, font: `400 ${18 * k}px ${font}` } },
      { type: "text", silent: true,  // ölçülen yer: ortası x=378, üstü y=Y-43 (pastanın altında)
        style: { x: 377 * k, y: (Y - 13) * k, text: String(v.toplam), fill: PBI.toplam, textAlign: "center", textVerticalAlign: "bottom",
                 font: `bold ${40 * k}px Georgia, "Times New Roman", serif` } },
    ],
    legend: { left: 13 * k, top: 50 * k, icon: "circle", itemWidth: 9.5 * k, itemHeight: 9.5 * k, itemGap: 2 * k,
      textStyle: { color: PBI.yazi, fontSize: 11.5 * k, padding: [0, 0, 0, -3 * k] },
      data: ["Aktif Personel - Kadrolu", "Aktif Personel - Sezonluk"] },
    grid: { left: 162 * k, top: (100 - PBI_SATIR / 2) * k, width: 261 * k, height: PBI_SATIR * n * k, containLabel: false },
    xAxis: { type: "value", show: false, min: 0, max: enCok },
    yAxis: { type: "category", data: v.kadro.map((x) => x.grup), inverse: true, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: PBI.yazi, fontSize: 12 * k, margin: 11 * k } },
    series: [seri("Aktif Personel - Kadrolu", "kadrolu", PBI.kadrolu), seri("Aktif Personel - Sezonluk", "mevsimlik", PBI.sezonluk),
      { type: "bar", stack: "t", data: v.kadro.map(() => 0), itemStyle: { color: "transparent" }, silent: true, tooltip: { show: false },
        label: { show: true, position: "right", color: PBI.soluk, fontSize: 12.5 * k, distance: 9 * k,
          formatter: (p) => v.kadro[p.dataIndex].kadrolu + v.kadro[p.dataIndex].mevsimlik } },
      { type: "pie", center: [369.5 * k, pastaY * k], radius: [0, 29.5 * k], startAngle: 90, clockwise: true,
        label: { show: true, position: "outside", formatter: "{c}", color: "#3B3B3B", fontSize: 15.5 * k, fontWeight: 700 },
        labelLine: { show: true, length: 6 * k, length2: 12 * k, lineStyle: { color: "#7F7F7F", width: 1 * k } },
        // Power BI'daki gibi: kadrolu sağda (saat yönünde tepeden başlar), sezonluk solda
        data: [{ name: "Aktif Personel - Kadrolu", value: v.kadrolu, itemStyle: { color: PBI.kadrolu } },
               { name: "Aktif Personel - Sezonluk", value: v.mevsimlik, itemStyle: { color: PBI.sezonluk } }] }],
  };
}

