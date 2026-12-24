// ============================================================
//  TAB EKRANI: kayan tab, gitar sapi, editor
//  (index.html'deki api, $, G, O, NOTA_EN, fmtZaman, hizAyarla... kullanir)
// ============================================================
const T = {
  sid: null, doc: null, notaDurum: null, notaSurum: null, parcalar: [],
  duzenle: false, secili: new Set(), pxsn: 150, izgara: 2,
  geri: [], ileri: [], kayitZ: null, sonId: 1,
  konum: 0, konumZaman: 0, caliyor: false, hiz: 1, dongu: { acik: false, a: 0, b: 0 }, uzunluk: 0,
  perdeGiris: "", perdeZaman: 0, sonPerde: 0, surukle: null, elKonum: null,
  tabSes: false, gitarsiz: false, sonDurumSorgu: 0, akorlar: [], akorZaman: 0,
  ton: 0, tonBilgi: null, tonDurum: null, tur: null,
  puan: null, puanTur: null, sonuc: new Map(), grupSonuc: new Map(), sorunKirli: false,
};
const SONUC_RENK = { tam: "#4cc38a", erken: "#e8c547", gec: "#e8c547", yanlis: "#e5534b", kacti: "#e5534b" };
// Otomatik notalarda "emin degil" siniri (motor/hakem.py'deki zayif_esigi ile ayni)
function zayifEsigi(notalar) {
  if (!notalar.length) return 0;
  const g = notalar.map(n => n.guven ?? 1).sort((a, b) => a - b);
  return Math.min(0.45, g[Math.floor(0.4 * g.length)]);
}
const midiYazi = (m) => `${NOTA_TR[m % 12]} (${midiAd(m)})`;
const TB = { ust: 40, satir: 26, sol: 36, oynatici: 0.22 };
const IZGARA_AD = { 1: "1/4 (vuruş)", 2: "1/8", 3: "1/8 üçleme", 4: "1/16", 0: "Serbest" };

function tabKur() {
  [50, 75, 100].forEach(h => {
    const b = document.createElement("button"); b.className = "btn kucuk-btn"; b.textContent = "%" + h; b.dataset.hiz = h;
    b.onclick = () => hizAyarla(h, true); $("tb-hizlar").appendChild(b); $("tb-hizlar").append(" ");
  });
  $("tb-oynat").onclick = () => api.calar_oynat(null);
  $("tb-basa").onclick = basaDon;
  $("tb-a").onclick = () => donguNokta("a");
  $("tb-b").onclick = () => donguNokta("b");
  $("tb-dongu").onclick = () => donguAyarla({ acik: !T.dongu.acik });
  $("tb-gitarsiz").onclick = () => { T.gitarsiz = !T.gitarsiz; api.calar_ayarla({ parcalar: { guitar: { sessiz: T.gitarsiz, solo: false } } }, true); tabDugmeler(); };
  $("tb-atla").onclick = () => api.nota_atla();
  const tonAyarla = (t) => { t = Math.max(-7, Math.min(7, t)); if (t !== T.ton) { T.ton = t; api.calar_ayarla({ ton: t }, true); } };
  T.tonAyarla = tonAyarla;
  $("tb-ton-eksi").onclick = () => tonAyarla(T.ton - 1); $("tb-ton-arti").onclick = () => tonAyarla(T.ton + 1); $("tb-ton").onclick = () => tonAyarla(0);
  $("tb-pdf").onclick = pdfKaydet;
  document.querySelectorAll("#tb-teknik [data-tk]").forEach(b => b.onclick = () => teknikDegis(b.dataset.tk));
  $("tb-tabses").onclick = () => { T.tabSes = !T.tabSes; api.calar_ayarla({ parcalar: { tab: { sessiz: !T.tabSes } } }, true); tabDugmeler(); };
  $("tb-zoom").oninput = () => { T.pxsn = +$("tb-zoom").value; };
  $("tb-duzenle").onclick = () => { T.duzenle = !T.duzenle; T.secili.clear(); tabDugmeler(); };
  const iz = $("tb-izgara");
  Object.entries(IZGARA_AD).forEach(([k, ad]) => iz.add(new Option(ad, k)));
  iz.value = T.izgara; iz.onchange = () => { T.izgara = +iz.value; };
  $("tb-geri").onclick = geriAl;
  $("tb-ileri").onclick = ileriAl;
  $("tb-ab-sil").onclick = abSil;
  $("tb-hizala").onclick = hizala;
  $("tb-yerlesim").onclick = yerlesimHesapla;
  $("tb-oto").onclick = otoyaDon;
  $("tb-yari").onclick = () => tempoDegis(0.5);
  $("tb-cift").onclick = () => tempoDegis(2);
  $("tb-olcubas").onclick = olcuBasiAyarla;
  $("tb-olcu").onchange = () => degistir(() => { T.doc.olcu = +$("tb-olcu").value; });
  $("tb-akort").onchange = akortDegis;
  $("tb-cikar").onclick = yenidenCikar;
  $("tb-bos-olustur").onclick = bosTabOlustur;
  $("tb-ice").onclick = iceDosyaSec;
  $("tb-hiza-oto").onclick = () => hizaIste({ oto: true });
  $("tb-hiza-simdi").onclick = () => hizaIste({ ilk_nota: simdikiKonum() });
  document.querySelectorAll("#tb-hiza [data-kaydir]").forEach(b => b.onclick = () => hizaIste({ kaydir: +b.dataset.kaydir }));
  document.querySelectorAll("#tb-hiza [data-oran]").forEach(b => b.onclick = () => hizaIste({ oran: (T.doc.ice.oran || 1) * +b.dataset.oran }));
  $("tb-puan").onclick = () => api.puan_ayarla({ acik: !(T.puan && T.puan.acik) });
  $("tb-mod").onchange = () => api.puan_ayarla({ mod: $("tb-mod").value });
  $("tb-zorluk").onchange = () => api.puan_ayarla({ zorluk: $("tb-zorluk").value });
  $("tb-harita").addEventListener("mousedown", (e) => { const r = $("tb-harita").getBoundingClientRect();
    git((e.clientX - r.left) / r.width * (T.uzunluk || 0)); });
  const cv = $("tb-tab");
  cv.addEventListener("mousedown", tabFareBas);
  window.addEventListener("mousemove", tabFareOynat);
  window.addEventListener("mouseup", tabFareBirak);
  cv.addEventListener("wheel", tabTeker, { passive: false });
  document.addEventListener("keydown", tabKlavye);
  dokunmaKopru(cv); dokunmaKopru($("o-dalga"));
  requestAnimationFrame(tabKare);
}

// Dokunmatik ekran: parmak hareketlerini fare olaylarina cevirir
function dokunmaKopru(cv) {
  const gonder = (hedef, tur, e) => { const d = e.changedTouches[0];
    hedef.dispatchEvent(new MouseEvent(tur, { clientX: d.clientX, clientY: d.clientY, bubbles: true, cancelable: true })); };
  cv.style.touchAction = "none";
  cv.addEventListener("touchstart", (e) => { e.preventDefault(); gonder(cv, "mousedown", e); }, { passive: false });
  cv.addEventListener("touchmove", (e) => { e.preventDefault(); gonder(window, "mousemove", e); }, { passive: false });
  cv.addEventListener("touchend", (e) => { e.preventDefault(); gonder(window, "mouseup", e); }, { passive: false });
}

// ---------------- puanlama ----------------
function puanDurum(p, d) {
  T.puan = p;
  if (p.tur !== T.puanTur) { T.puanTur = p.tur; T.sonuc.clear(); T.grupSonuc.clear(); T.sorunKirli = true; $("tb-geri-bildirim").textContent = ""; }
  for (const r of p.yeni || []) {
    if (r.tur !== p.tur) continue;
    T.grupSonuc.set(r.g, r); r.idler.forEach(id => T.sonuc.set(id, r.tip)); T.sorunKirli = true;
    const gb = $("tb-geri-bildirim"), bek = r.beklenen.length > 1 ? midiYazi(Math.min(...r.beklenen)) + " akoru" : midiYazi(r.beklenen[0]);
    const ms = r.hata_ms === null || r.hata_ms === undefined ? "" : ` (${r.hata_ms > 0 ? "+" : ""}${r.hata_ms} ms)`;
    gb.style.color = SONUC_RENK[r.tip];
    gb.textContent = r.tip === "tam" ? "✓ Doğru" + ms : r.tip === "erken" ? "Doğru ama erken" + ms : r.tip === "gec" ? "Doğru ama geç" + ms
      : r.tip === "yanlis" ? `✗ Yanlış: ${r.duyulan !== null && r.duyulan !== undefined ? midiYazi(r.duyulan) + " duydum" : "net duyamadım"}, ${bek} bekliyordum`
      : `✗ Çalınmadı: ${bek}`;
  }
  if (p.bekliyor) {
    const g = T.doc && siradakiGrup();
    const gb = $("tb-geri-bildirim"); gb.style.color = "#6fb3e0";
    gb.textContent = "Bekliyorum" + (g ? ": " + g : "") + (p.mesaj && p.mesaj.duyulan !== null ? `  (duyduğum: ${midiYazi(p.mesaj.duyulan)})` : "");
  }
  $("tb-atla").classList.toggle("gizli", !p.bekliyor);
  const kal = p.acik && p.mod === "akis" && d && d.calisiyor && d.kalibre && d.kalibre !== "tamam";
  $("tb-kalibre").classList.toggle("gizli", !kal);
  if (kal) $("tb-kalibre-metin").textContent = d.kalibre === "eski" ? "Ses kartı ayarı değişti: erken/geç ölçümü için kalibrasyonu tekrarla."
    : "Gecikme kalibrasyonu yapılmadı: erken/geç ölçümü kayık olabilir.";
  $("tb-puan").classList.toggle("secili", p.acik);
  $("tb-puan").textContent = p.acik ? "Puanlama AÇIK" : "Puanlama";
  if (document.activeElement !== $("tb-mod")) $("tb-mod").value = p.mod;
  if (document.activeElement !== $("tb-zorluk")) $("tb-zorluk").value = p.zorluk;
  $("tb-skor").textContent = p.acik && p.toplam ? "%" + Math.round(100 * p.isabet / p.toplam) : "–";
  $("tb-skor-alt").textContent = !p.acik ? "Puanlama kapalı" : p.toplam ? `${p.isabet} / ${p.toplam} nota · seri ${p.seri}` : "Çalmaya başla";
  const sy = p.sayac;
  $("tb-dokum").textContent = p.acik && sy && p.toplam ? `tam ${sy.tam} · erken ${sy.erken} · geç ${sy.gec} · yanlış ${sy.yanlis} · boş ${sy.kacti}` : "";
  const pr = d && d.perde, vurdu = d && d.vurus_once_ms !== null && d.vurus_once_ms !== undefined && d.vurus_once_ms < 160;
  $("tb-duydum").innerHTML = p.acik ? `Duyduğum: <b>${pr && pr.var ? pr.tr + " (" + pr.tam + ")" : "–"}</b> ${vurdu ? '<span style="color:var(--accent)">● vuruş</span>' : ""}`
    + (p.turlar && p.turlar.length ? ` &nbsp;•&nbsp; Önceki turlar: ${p.turlar.map(x => "%" + x).join(" → ")}` : "")
    + (p.acik && !p.grup_sayisi && p.grup_sayisi !== undefined ? ' <span class="orta">Tabda nota yok.</span>' : "") : "&nbsp;";
  if (T.sorunKirli) { T.sorunKirli = false; sorunYaz(); }
}
function siradakiGrup() {
  const pos = simdikiKonum(), N = T.doc.notalar, i = ilkGorunen(N, pos - 0.05);
  if (i >= N.length) return "";
  const ayni = N.filter(n => Math.abs(n.t - N[i].t) < 0.035);
  return ayni.length > 1 ? midiYazi(Math.min(...ayni.map(n => n.midi)) + T.ton) + " akoru" : `${midiYazi(N[i].midi + T.ton)}, ${N[i].tel}. tel ${N[i].perde}. perde`;
}
function sorunYaz() {
  const k = $("tb-sorun"), d = T.doc;
  if (!d || !T.puan || !T.puan.acik || !T.grupSonuc.size) { k.innerHTML = ""; return; }
  const v = d.vuruslar, olcu = d.olcu || 4, bas = d.olcu_bas || 0, sayac = new Map();
  for (const r of T.grupSonuc.values()) if (r.tip === "yanlis" || r.tip === "kacti") {
    const m = Math.floor((ilkSayi(v, r.t + 0.02) - 1 - bas) / olcu); sayac.set(m, (sayac.get(m) || 0) + 1);
  }
  const ilk = [...sayac.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3);
  k.innerHTML = ilk.length ? "En çok zorlandığın yerler: " + ilk.map(([m, n]) =>
    `<button class="btn kucuk-btn" onclick="olcuDongu(${m})">Ölçü ${m + 1}: ${n} hata → döngüye al</button>`).join(" ") : "Bu turda hata yok ";
}
function olcuDongu(m) {
  const d = T.doc, v = d.vuruslar, olcu = d.olcu || 4, bas = d.olcu_bas || 0;
  const a = v[Math.max(0, bas + m * olcu)], b = v[Math.min(v.length - 1, bas + (m + 1) * olcu)];
  donguAyarla({ acik: true, a: Math.max(0, a - 0.05), b }); git(Math.max(0, a - 0.05));
}
function haritaCiz() {
  const cv = $("tb-harita"), x = hazirla(cv), w = cv.clientWidth, h = cv.clientHeight, d = T.doc, L = T.uzunluk || 1;
  if (!d) return;
  if (T.dongu.b > T.dongu.a) { x.fillStyle = "rgba(242,163,58,.18)"; x.fillRect(T.dongu.a / L * w, 0, (T.dongu.b - T.dongu.a) / L * w, h); }
  x.fillStyle = "#4a4034"; for (const n of d.notalar) x.fillRect(n.t / L * w, h / 2 - 3, 1, 6);
  for (const r of T.grupSonuc.values()) { x.fillStyle = SONUC_RENK[r.tip]; const iyi = r.tip === "tam";
    x.fillRect(r.t / L * w - 1, iyi ? h / 2 - 5 : 2, 2, iyi ? 10 : h - 4); }
  x.fillStyle = "#fff"; x.fillRect(simdikiKonum() / L * w - 1, 0, 2, h);
}

// ---------------- durum / yukleme ----------------
function tabDurum(c, sesAcik = true, sesHata = null) {
  T.sesAcik = sesAcik;
  $("tb-ses-uyari").style.display = sesAcik ? "none" : "block";
  $("tb-ses-hata").textContent = sesHata || "";
  T.konum = c.konum; T.konumZaman = performance.now(); T.caliyor = c.caliyor; T.hiz = c.hiz; T.dongu = c.dongu; T.uzunluk = c.uzunluk;
  const var_ = !!c.sarki_id && c.hazir;
  $("tb-bos").classList.toggle("gizli", var_);
  $("tb-icerik").classList.toggle("gizli", !var_);
  $("tb-arac").classList.toggle("gizli", !var_ || T.tur === "alistirma");
  if (!var_) {
    kaydiBosalt(); T.sid = null; T.doc = null;
    $("tb-bos-baslik").textContent = c.yukleniyor ? "Şarkı yükleniyor..." : c.hata ? "Şarkı açılamadı" : "Henüz açık şarkı yok";
    $("tb-bos-metin").textContent = c.yukleniyor ? "Parçalar belleğe alınıyor, birkaç saniye sürer." : c.hata ? c.hata
      : "Şarkılar ekranından hazır bir şarkıyı aç; tab ve parçalar burada görünür.";
    return;
  }
  if (c.sarki_id !== T.sid) { kaydiBosalt(); T.sid = c.sarki_id; T.doc = null; T.secili.clear(); T.geri = []; T.ileri = []; tabYukle(); }
  const ad = (O.liste || []).find(x => x.id === c.sarki_id)?.ad;
  const ayir = (ad || "").split(" - ");
  $("tb-sanatci").textContent = ayir.length > 1 ? ayir[0] : "";
  const bas = ad ? (ayir.length > 1 ? ayir.slice(1).join(" - ") : ad) : "Şarkı", bk = $("tb-baslik");
  if (bk.textContent !== bas) { bk.textContent = bas;        // uzun adlar ekrani doldurmasin
    bk.style.fontSize = bas.length <= 14 ? "" : bas.length <= 26 ? "36px" : bas.length <= 48 ? "28px" : "22px"; }
  T.ton = c.ton || 0;
  $("tb-ton").textContent = "Ton " + (T.ton > 0 ? "+" : "") + T.ton; $("tb-ton").classList.toggle("secili", !!T.ton);
  $("tb-meta").textContent = (T.doc && T.doc.bpm ? Math.round(T.doc.bpm * c.hiz) + " BPM · " : "") + "hız %" + Math.round(c.hiz * 100) + (c.dongu.acik ? " · döngü" : "");
  $("tb-oynat").textContent = c.caliyor ? "❚❚ Duraklat" : "▶ Oynat";
  $("tb-zaman").textContent = `${fmtZaman(c.konum, true)} / ${fmtZaman(c.uzunluk)}`;
  const h = Math.round(c.hiz * 100);
  document.querySelectorAll("#tb-hizlar button").forEach(b => b.classList.toggle("secili", +b.dataset.hiz === h));
  $("tb-dongu").classList.toggle("secili", c.dongu.acik);
  $("tb-dongu").textContent = c.dongu.acik ? "⟳ Döngü açık" : "⟳ Döngü";
  const dg = c.dongu, araVar = dg.b > dg.a;
  $("tb-a").textContent = araVar || dg.a > 0 ? "A " + fmtZaman(dg.a) : "A"; $("tb-b").textContent = araVar ? "B " + fmtZaman(dg.b) : "B";
  // Nota cikarma suruyorsa ara ara durumu sor
  const simdi = performance.now();
  if ((["bekliyor", "cikariliyor"].includes(T.notaDurum) || T.tonDurum === "bekliyor") && simdi - T.sonDurumSorgu > 1500) { T.sonDurumSorgu = simdi; tabYukle(true); }
}

async function tabYukle(sadeceDurum) {
  const sid = T.sid; if (!sid) return;
  const r = await api.nota_al(sid);
  if (!r.ok || sid !== T.sid) return;
  const onceki = T.notaDurum;
  T.notaDurum = r.nota_durum; T.parcalar = r.parcalar || []; T.tur = r.tur || null; T.tonBilgi = r.ton || null; T.tonDurum = r.ton_durum || null;
  if (!sadeceDurum || (onceki !== r.nota_durum && r.nota_durum === "hazir") || r.nota_surum !== T.notaSurum) {
    T.doc = r.nota; T.notaSurum = r.nota_surum; T.secili.clear(); T.geri = []; T.ileri = [];
    if (T.doc) { T.sonId = T.doc.notalar.reduce((m, n) => Math.max(m, n.id || 0), 0) + 1; notalariSirala(); }
    tabAraclariDoldur();
  }
  tabBilgiYaz(r);
}

function tabBilgiYaz(r) {
  const k = $("tb-durum"), d = T.doc;
  let m = "", uyari = false;
  if (T.notaDurum === "bekliyor" || T.notaDurum === "cikariliyor") { m = `<span class="dinliyor">♪ Notalar çıkarılıyor... Bitince burada görünecek.</span>`; }
  else if (T.notaDurum === "hata") { m = `Nota çıkarma hata verdi: ${escapeHtml(r?.nota_hata || "")}. Aşağıdan tekrar deneyebilir ya da boş tab açıp elle girebilirsin.`; uyari = true; }
  else if (!d) { m = (T.notaDurum === "yarim" ? "Nota çıkarma yarım kaldı." : "Bu şarkı için henüz nota yok.") + " Aşağıdan \"Notaları yeniden çıkar\"a bas ya da boş tab açıp elle gir."; }
  else {
    const motor = d.motor === "alistirma" ? "Alıştırma" : d.motor === "basic_pitch" ? "Basic Pitch" : d.motor === "kendi" ? "Yedek algılayıcı"
      : d.motor === "ice" && d.ice ? `İçe aktarıldı: ${escapeHtml(d.ice.dosya)} (${escapeHtml(d.ice.parca || "")})` : "Elle";
    m = d.motor === "alistirma" ? `Alıştırma • hedef <b>${Math.round(d.bpm)}</b> BPM • bir turu %90 ve üstü çalınca hız kendiliğinden artar`
      : `<b>${d.notalar.length}</b> nota • <b>${(+d.bpm).toFixed(1)}</b> BPM • ${motor}`;
    const esik = zayifEsigi(d.notalar), zayif = d.notalar.filter(n => (n.guven ?? 1) < esik).length;
    if (zayif) m += ` • ${zayif} tanesinden emin değil (puana katılmaz)`;
    if (d.uyarilar && d.uyarilar.length) { m += "<br>" + d.uyarilar.map(escapeHtml).join("<br>"); uyari = true; }
  }
  k.innerHTML = m; k.parentElement.classList.toggle("uyari", uyari);
  tonBilgiYaz();
  $("tb-bos-olustur").classList.toggle("gizli", !!d);
  $("tb-hiza").classList.toggle("gizli", !(d && d.ice));
  if (d && d.ice) {
    const g = d.ice.guven, b = $("tb-hiza-bilgi");
    b.className = "kucuk " + (g === null || g === undefined ? "" : g >= 0.5 ? "iyi" : "orta");
    b.textContent = g === null || g === undefined ? "Elle ayarlandı."
      : g >= 0.5 ? `Otomatik hizalandı (güven %${Math.round(g * 100)}). "Tab sesi"ni açıp kontrol et.`
      : `Otomatik hizalama emin değil (güven %${Math.round(g * 100)}). Gitarın ilk notasına gelip "İlk nota = şu an"a bas.`;
  }
}

// Sarkinin tonu, akort tahmini ve gitari yeniden akort etmeden calma onerisi
function tonBilgiYaz() {
  const k = $("tb-ton-bilgi"), b = T.tonBilgi, d = T.doc; k.innerHTML = "";
  if (!d || T.tur === "alistirma") return;
  const ekle = (html) => { const s = document.createElement("span"); s.innerHTML = html; k.append(s, " "); };
  const dugme = (yazi, fn, baslik) => { const x = document.createElement("button"); x.className = "btn kucuk-btn"; x.style.margin = "6px 0 0 4px"; x.textContent = yazi; if (baslik) x.title = baslik; x.onclick = fn; k.append(x); };
  if (!b) {
    if (T.tonDurum === "bekliyor") return ekle('<span class="dinliyor kucuk">Ton ve akort bulunuyor...</span>');
    if (T.tonDurum === "hata") ekle('<span class="kucuk orta">Ton bulunamadı.</span>');
    return dugme("Şarkının tonunu ve akordunu bul", () => { api.ton_bul(T.sid); T.tonDurum = "bekliyor"; tonBilgiYaz(); });
  }
  const a = b.anahtar, ak = b.akort, p = [];
  if (a) p.push(`Ton: <b>${escapeHtml(a.ad)}</b>${a.guven < 0.35 ? " (emin değil)" : ""}`);
  if (ak) p.push(`Akort tahmini: <b>${escapeHtml(G.akortlar[ak.akort] || ak.akort)}</b>${ak.guven < 0.55 ? " (emin değil)" : ""}`);
  if (Math.abs(b.cent) >= 15 && b.cent_guven >= 0.25) p.push(`Kayıt ${Math.abs(Math.round(b.cent))} cent ${b.cent > 0 ? "tiz" : "pes"}: Akort ekranında La'yı <b>${Math.round(440 * Math.pow(2, b.cent / 1200))} Hz</b> yaparsan birebir uyar`);
  ekle(`<span class="kucuk">${p.join(" • ")}</span>`);
  if (!ak) return;
  if (ak.akort !== d.akort && G.akortlar[ak.akort] && d.motor !== "ice") dugme("Tabı bu akorda çevir", () => { $("tb-akort").value = ak.akort; akortDegis(); });
  if (ak.kaydir && T.ton !== ak.kaydir) dugme(`Ton +${ak.kaydir} yap, gitarım ${ak.akort.startsWith("drop") ? "Drop D" : "standart"} kalsın`, () => { T.tonAyarla(ak.kaydir); setTimeout(tonBilgiYaz, 200); },
    "Şarkı tizleşir, sen aynı perdelere basarsın; gitarını yeniden akort etmen gerekmez.");
}
async function pdfKaydet() {
  kaydiBosalt(); const b = $("tb-pdf"), g = T.dongu; b.disabled = true;
  await new Promise(r => setTimeout(r, 150));
  const r = await api.tab_pdf_kaydet(T.sid, g.acik ? g.a : null, g.acik ? g.b : null); b.disabled = false;
  alertYaz(!r.ok ? r.hata : r.yol ? "Kaydedildi: " + r.ad : "");
}
// Teknikler: h cekic, p cekme, s kaydir, b bend (yarim ses), v vibrato, m palm mute, r armonik
function teknikDegis(kod) {
  const secili = T.duzenle ? seciliNotalar() : [];
  if (!secili.length) return alertYaz('Önce "Düzenle"yi aç ve bir nota seç.');
  const ilk = (secili[0].tk || {})[kod], yeni = kod === "b" ? (!ilk ? 2 : ilk === 2 ? 1 : 0) : ilk ? 0 : 1;
  degistir(() => secili.forEach(n => { const tk = { ...(n.tk || {}) }; if (yeni) tk[kod] = yeni; else delete tk[kod];
    if (yeni && kod === "h") delete tk.p; if (yeni && kod === "p") delete tk.h;
    if (Object.keys(tk).length) n.tk = tk; else delete n.tk; }));
}
function teknikCiz(x, n, px, py, onceki, renk) {
  const tk = n.tk || {}; x.strokeStyle = x.fillStyle = renk; x.lineWidth = 1.4; x.font = "bold 10px Segoe UI, sans-serif";
  if (onceki && (tk.h || tk.p)) { const o = onceki.px, orta = (o + px) / 2; x.beginPath(); x.moveTo(o + 4, py - 11); x.quadraticCurveTo(orta, py - 19, px - 4, py - 11); x.stroke(); x.fillText(tk.h ? "H" : "P", orta, py - 17); }
  if (onceki && onceki.n.tk && onceki.n.tk.s) { const yon = n.perde > onceki.n.perde ? 1 : -1; x.beginPath(); x.moveTo(onceki.px + 12, py + 6 * yon); x.lineTo(px - 12, py - 6 * yon); x.stroke(); }
  if (tk.b) { const ty = py - 20; x.beginPath(); x.moveTo(px + 11, py - 2); x.quadraticCurveTo(px + 17, py - 4, px + 17, ty); x.stroke(); x.beginPath(); x.moveTo(px + 13.5, ty + 5); x.lineTo(px + 17, ty); x.lineTo(px + 20.5, ty + 5); x.stroke();
    x.textAlign = "left"; x.fillText({ 1: "½", 2: "tam", 3: "1½", 0.5: "¼" }[tk.b] || tk.b / 2, px + 22, ty + 4); x.textAlign = "center"; }
  if (tk.v) { x.beginPath(); for (let k = 0; k <= 20; k++) { const vx = px + 12 + k * 1.3, vy = py - 11 + Math.sin(k * 0.95) * 2.2; k ? x.lineTo(vx, vy) : x.moveTo(vx, vy); } x.stroke(); }
  if (tk.m) x.fillText("M", px, TB.ust + 6 * TB.satir + 6);
}

// ---------------- hazir tab ice aktarma ----------------
async function iceDosyaSec() {
  if (!T.sid) return;
  const kutu = $("tb-ice-parcalar"), r = await api.tab_dosya_sec();
  if (!r.ok) { kutu.classList.remove("gizli"); kutu.classList.add("uyari"); kutu.textContent = r.hata; return; }
  if (!r.yol) return;
  kutu.classList.remove("gizli", "uyari");
  kutu.innerHTML = `<b>${escapeHtml(r.dosya)}</b>${r.ad ? " • " + escapeHtml(r.ad) : ""}${r.bpm ? " • " + Math.round(r.bpm) + " BPM" : ""}<br>Hangi parçayı çalacaksın?<br>`
    + r.parcalar.map(p => p.uygun
      ? `<button class="btn kucuk-btn" style="margin:4px 4px 0 0" data-parca="${p.no}">${escapeHtml(p.ad)} (${p.nota_sayisi} nota${p.tabli ? "" : ", tabsız"})</button>`
      : `<span class="kucuk" style="margin-right:10px">${escapeHtml(p.ad)}: ${escapeHtml(p.neden || "uygun değil")}</span>`).join("")
    + ` <button class="btn kucuk-btn" style="margin-top:4px" data-parca="-1">Vazgeç</button>`
    + (T.doc && T.doc.notalar.length ? `<div class="kucuk" style="margin-top:6px">Şu anki tab değişir; "Geri al" ile ya da "Otomatik haline dön" ile geri dönebilirsin.</div>` : "");
  kutu.querySelectorAll("[data-parca]").forEach(b => b.onclick = async () => {
    if (+b.dataset.parca < 0) { kutu.classList.add("gizli"); return; }
    b.textContent = "Aktarılıyor..."; kutu.querySelectorAll("button").forEach(x => { x.disabled = true; });
    const s = await api.tab_ice_aktar(T.sid, r.yol, +b.dataset.parca);
    if (!s.ok) { kutu.classList.add("uyari"); kutu.textContent = s.hata; return; }
    kutu.classList.add("gizli");
    belgeDegistir(s.nota);
  });
}
function belgeDegistir(yeni) {
  if (!T.doc) { T.doc = yeni; T.notaDurum = "hazir"; T.geri = []; T.ileri = []; }
  else degistir(() => { GORUNTU_ALAN.forEach(k => { if (yeni[k] === undefined) delete T.doc[k]; else T.doc[k] = yeni[k]; }); });
  T.secili.clear(); T.sonId = T.doc.notalar.reduce((m, n) => Math.max(m, n.id || 0), 0) + 1;
  notalariSirala(); tabAraclariDoldur(); tabBilgiYaz();
}
async function hizaIste(secenek) {
  if (!T.doc || !T.doc.ice) return;
  const r = await api.tab_hizala(T.sid, JSON.parse(JSON.stringify(T.doc)), secenek);
  if (r.ok) belgeDegistir(r.nota); else alertYaz(r.hata);
}

function tabAraclariDoldur() {
  const d = T.doc;
  const ak = $("tb-akort"); ak.innerHTML = "";
  Object.entries(G.akortlar).forEach(([k, ad]) => ak.add(new Option(ad, k)));
  if (d && d.akort && !G.akortlar[d.akort]) ak.add(new Option("Özel (tabdan): " + (d.teller || []).map(m => NOTA_EN[m % 12]).join(" "), d.akort));
  ak.value = d?.akort || "standart";
  const os = $("tb-olcu"), ov = String(d?.olcu || 4);
  if (![...os.options].some(o => o.value === ov)) os.add(new Option(ov + " vuruş", ov));      // ice aktarilan tabdan
  os.value = ov;
  const ka = $("tb-kaynak"); ka.innerHTML = "";
  const TR = { guitar: "Gitar", bass: "Bas", vocals: "Vokal", piano: "Piyano", other: "Diğer", drums: "Davul", tamami: "Şarkının tamamı" };
  T.parcalar.filter(p => p !== "drums").forEach(p => ka.add(new Option(TR[p] || p, p)));
  ka.value = d?.kaynak && T.parcalar.includes(d.kaynak) ? d.kaynak : (T.parcalar.includes("guitar") ? "guitar" : T.parcalar[0]);
  $("tb-hassas").value = d?.hassasiyet || "orta";
  tabDugmeler();
}

function tabDugmeler() {
  $("tb-duzenle").classList.toggle("secili", T.duzenle);
  $("tb-duzenle").textContent = T.duzenle ? "Düzenleme AÇIK" : "Düzenle";
  $("tb-gitarsiz").classList.toggle("secili", T.gitarsiz);
  $("tb-tabses").classList.toggle("secili", T.tabSes);
  $("tb-gitarsiz").classList.toggle("gizli", !T.parcalar.includes("guitar"));
  $("tb-geri").disabled = !T.geri.length; $("tb-ileri").disabled = !T.ileri.length;
  $("tb-tab").style.cursor = T.duzenle ? "crosshair" : "grab";
  $("tb-bpm").textContent = T.doc ? (+T.doc.bpm).toFixed(1) : "–";
}

// ---------------- belge islemleri ----------------
const teller = () => (T.doc && T.doc.teller) || [40, 45, 50, 55, 59, 64];
const acikTel = (tel) => teller()[6 - tel];
function notalariSirala() { T.doc.notalar.sort((a, b) => a.t - b.t || a.midi - b.midi); }
const GORUNTU_ALAN = ["notalar", "vuruslar", "bpm", "olcu", "olcu_bas", "akort", "teller", "ice", "motor", "uyarilar"];
function goruntu() { const d = T.doc, g = {}; GORUNTU_ALAN.forEach(k => { g[k] = d[k] === undefined ? null : d[k]; }); return JSON.stringify(g); }
function geriYukle(s) { const g = JSON.parse(s); GORUNTU_ALAN.forEach(k => { if (g[k] === null) delete T.doc[k]; else T.doc[k] = g[k]; }); tabAraclariDoldur(); }
function degistir(fn, anlik) {
  if (!T.doc) return;
  T.geri.push(anlik || goruntu()); if (T.geri.length > 200) T.geri.shift();
  T.ileri = [];
  fn(); notalariSirala(); kaydet(); tabDugmeler(); tabBilgiYaz();
}
function geriAl() { if (!T.geri.length) return; T.ileri.push(goruntu()); geriYukle(T.geri.pop()); T.secili.clear(); kaydet(); tabDugmeler(); tabBilgiYaz(); }
function ileriAl() { if (!T.ileri.length) return; T.geri.push(goruntu()); geriYukle(T.ileri.pop()); T.secili.clear(); kaydet(); tabDugmeler(); tabBilgiYaz(); }
function kaydet() {
  if (!T.sid || !T.doc) return;
  if (T.bekleyen && T.bekleyen.sid !== T.sid) kaydiBosalt();
  clearTimeout(T.kayitZ);
  T.bekleyen = { sid: T.sid, doc: T.doc };
  T.kayitZ = setTimeout(kaydiBosalt, 400);
}
function kaydiBosalt() {            // bekleyen kaydi hemen yaz (ornek: baska sarkiya gecerken kaybolmasin)
  clearTimeout(T.kayitZ); const b = T.bekleyen; T.bekleyen = null;
  if (b) sirayla("nota." + b.sid, () => api.nota_kaydet(b.sid, b.doc));
}
function seciliNotalar() { return T.doc ? T.doc.notalar.filter(n => T.secili.has(n.id)) : []; }

// Izgaraya (vurus alt bolumlerine) yapistirma
function vurusAralik(t) {
  const v = T.doc.vuruslar; if (!v || v.length < 2) return [0, 0.5];
  let lo = 0, hi = v.length - 1;
  if (t <= v[0]) return [v[0] - (v[1] - v[0]), v[0]];
  if (t >= v[hi]) return [v[hi], v[hi] + (v[hi] - v[hi - 1])];
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (v[m] <= t) lo = m; else hi = m; }
  return [v[lo], v[hi]];
}
function yapistir(t, izgara) {
  const g = izgara === undefined ? T.izgara : izgara;
  if (!g) return Math.max(0, t);
  const [a, b] = vurusAralik(t);
  return Math.max(0, a + Math.round((t - a) / (b - a) * g) / g * (b - a));
}
function izgaraAdimi(t) { const [a, b] = vurusAralik(t); return (b - a) / (T.izgara || 4); }

function abSil() {
  const d = T.dongu; if (!(d.b > d.a)) { alertYaz("Önce A-B döngü bölgesi seç."); return; }
  degistir(() => { T.doc.notalar = T.doc.notalar.filter(n => n.t < d.a || n.t >= d.b); T.secili.clear(); });
}
function hizala() {
  const hedef = T.secili.size ? seciliNotalar() : T.doc.notalar;
  degistir(() => hedef.forEach(n => { n.t = +yapistir(n.t, T.izgara || 4).toFixed(4); delete n.v; delete n.vs; }));
}
async function yerlesimHesapla() {
  const r = await api.nota_tel_ata(JSON.parse(JSON.stringify(T.doc)));
  if (r.ok) degistir(() => { T.doc.notalar = r.nota.notalar; T.doc.teller = r.nota.teller; });
}
function akortDegis() {
  const anlik = goruntu();
  T.doc.akort = $("tb-akort").value;
  T.doc.notalar.forEach(n => { delete n.sabit; });
  api.nota_tel_ata(JSON.parse(JSON.stringify(T.doc))).then(r => {
    if (r.ok) degistir(() => { T.doc.notalar = r.nota.notalar; T.doc.teller = r.nota.teller; }, anlik);
  });
}
function otoyaDon() {
  const b = $("tb-oto");
  if (b.dataset.onay !== "1") { b.dataset.onay = "1"; b.textContent = "Emin misin? Düzenlemeler silinir"; setTimeout(() => { b.dataset.onay = ""; b.textContent = "Otomatik haline dön"; }, 3000); return; }
  b.dataset.onay = ""; b.textContent = "Otomatik haline dön";
  api.nota_sifirla(T.sid).then(r => { if (r.ok) belgeDegistir(r.nota); else alertYaz(r.hata); });
}
function tempoDegis(carpan) {
  degistir(() => {
    const d = T.doc, v = d.vuruslar;
    if (carpan === 2) {
      const y = []; for (let i = 0; i < v.length - 1; i++) { y.push(v[i], +((v[i] + v[i + 1]) / 2).toFixed(4)); } y.push(v[v.length - 1]);
      d.vuruslar = y; d.olcu_bas = (d.olcu_bas || 0) * 2; d.bpm = d.bpm * 2;
      if (d.ice) { d.ice.ilk *= 2; d.ice.oran *= 2; }
    } else {
      const par = (d.olcu_bas || 0) % 2;
      d.vuruslar = v.filter((_, i) => i % 2 === par); d.olcu_bas = ((d.olcu_bas || 0) - par) / 2; d.bpm = d.bpm / 2;
      if (d.ice) { d.ice.ilk = (d.ice.ilk - par) / 2; d.ice.oran /= 2; }
    }
  });
}
function olcuBasiAyarla() {
  const v = T.doc.vuruslar, p = simdikiKonum(); let en = 0;
  v.forEach((t, i) => { if (Math.abs(t - p) < Math.abs(v[en] - p)) en = i; });
  degistir(() => { T.doc.olcu_bas = en % (T.doc.olcu || 4); });
}
function yenidenCikar() {
  const b = $("tb-cikar");
  if (T.doc && T.doc.notalar.length && b.dataset.onay !== "1") { b.dataset.onay = "1"; b.textContent = "Emin misin? Mevcut tab değişir"; setTimeout(() => { b.dataset.onay = ""; b.textContent = "Notaları yeniden çıkar"; }, 3000); return; }
  b.dataset.onay = ""; b.textContent = "Notaları yeniden çıkar";
  api.nota_cikar(T.sid, { kaynak: $("tb-kaynak").value, hassasiyet: $("tb-hassas").value, akort: $("tb-akort").value })
    .then(() => { T.notaDurum = "bekliyor"; tabBilgiYaz(); });
}
function bosTabOlustur() {
  const bpm = 120, v = []; for (let t = 0; t < (T.uzunluk || 60) + 1; t += 60 / bpm) v.push(+t.toFixed(4));
  T.doc = { surum: 1, akort: "standart", teller: [40, 45, 50, 55, 59, 64], bpm, vuruslar: v, olcu: 4, olcu_bas: 0, motor: "elle", notalar: [], uyarilar: [] };
  T.notaDurum = "hazir"; T.duzenle = true; kaydet(); tabAraclariDoldur(); tabBilgiYaz();
}
function alertYaz(m) { const k = $("tb-mesaj"); k.textContent = m; clearTimeout(k._z); k._z = setTimeout(() => { k.textContent = ""; }, 4000); }

// ---------------- zaman / koordinat ----------------
function simdikiKonum() {
  if (T.elKonum !== null) return T.elKonum;
  if (!T.caliyor || T.sesAcik === false) return T.konum;   // ses kapaliysa konum ilerlemez, tahmin etme
  let p = T.konum + (performance.now() - T.konumZaman) / 1000 * T.hiz;
  const d = T.dongu;
  if (d.acik && d.b > d.a && p >= d.b) p = d.a + (p - d.b) % (d.b - d.a);
  return Math.min(p, T.uzunluk || p);
}
function tabGeo() {
  const cv = $("tb-tab"), w = cv.clientWidth, h = cv.clientHeight, x0 = TB.sol + (w - TB.sol) * TB.oynatici, pos = simdikiKonum();
  return { cv, w, h, x0, pos, X: (t) => x0 + (t - pos) * T.pxsn, Tt: (x) => pos + (x - x0) / T.pxsn,
           Y: (tel) => TB.ust + (tel - 1) * TB.satir + TB.satir / 2 };
}
function hazirla(cv) {
  const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const x = cv.getContext("2d"); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h); return x;
}
function ilkGorunen(notalar, t) { let lo = 0, hi = notalar.length; while (lo < hi) { const m = (lo + hi) >> 1; if (notalar[m].t < t) lo = m + 1; else hi = m; } return lo; }

function ilkSayi(dizi, t) { let lo = 0, hi = dizi.length; while (lo < hi) { const m = (lo + hi) >> 1; if (dizi[m] < t) lo = m + 1; else hi = m; } return lo; }

// ---------------- cizim ----------------
function tabKare() {
  requestAnimationFrame(tabKare);
  if (!$("s-tab").classList.contains("secili") || !T.sid) return;
  const simdi = performance.now();
  if (simdi - T.akorZaman > 500) { T.akorZaman = simdi; akorlariHesapla(); }
  tabCiz(); sapCiz(); haritaCiz(); akorCiz();
}

function tabCiz() {
  const g = tabGeo(), x = hazirla(g.cv), d = T.doc, { w, h, pos } = g;
  x.fillStyle = "#100e0b"; x.fillRect(0, 0, w, h);
  const tMin = g.Tt(TB.sol) - 4, tMax = g.Tt(w) + 0.5;
  // dongu bolgesi
  if (T.dongu.b > T.dongu.a) {
    x.fillStyle = T.dongu.acik ? "rgba(242,163,58,.13)" : "rgba(154,161,173,.07)";
    x.fillRect(g.X(T.dongu.a), 0, (T.dongu.b - T.dongu.a) * T.pxsn, h);
    x.fillStyle = "#f2a33a"; x.fillRect(g.X(T.dongu.a), 0, 1.5, h); x.fillRect(g.X(T.dongu.b) - 1.5, 0, 1.5, h);
  } else if (T.dongu.a > 0) { x.fillStyle = "#f2a33a"; x.fillRect(g.X(T.dongu.a), 0, 1.5, h); }
  // vurus ve olcu cizgileri
  x.font = "11px Segoe UI, sans-serif"; x.textBaseline = "middle";
  if (d && d.vuruslar) {
    const v = d.vuruslar, olcu = d.olcu || 4, bas = d.olcu_bas || 0;
    for (let i = ilkSayi(v, tMin); i < v.length && v[i] <= tMax; i++) {
      const px = Math.round(g.X(v[i])) + 0.5, olcuBasi = ((i - bas) % olcu + olcu) % olcu === 0;
      x.strokeStyle = olcuBasi ? "#6e6455" : "#2c251d"; x.lineWidth = 1;
      x.beginPath(); x.moveTo(px, olcuBasi ? 14 : TB.ust); x.lineTo(px, TB.ust + 6 * TB.satir); x.stroke();
      if (olcuBasi && i >= bas) { x.fillStyle = "#b8aa90"; x.fillText(String((i - bas) / olcu + 1), px + 3, 8); }
      if (T.duzenle && T.izgara > 1 && i + 1 < v.length && (v[i + 1] - v[i]) * T.pxsn / T.izgara > 9) {
        x.strokeStyle = "#211b14";
        for (let k = 1; k < T.izgara; k++) { const sx = Math.round(g.X(v[i] + (v[i + 1] - v[i]) * k / T.izgara)) + 0.5; x.beginPath(); x.moveTo(sx, TB.ust + 4); x.lineTo(sx, TB.ust + 6 * TB.satir - 4); x.stroke(); }
      }
    }
  }
  // teller
  for (let tel = 1; tel <= 6; tel++) { x.strokeStyle = "#3a3228"; x.lineWidth = tel > 3 ? 1.6 : 1; x.beginPath(); x.moveTo(TB.sol, g.Y(tel)); x.lineTo(w, g.Y(tel)); x.stroke(); }
  // notalar
  if (d) {
    const N = d.notalar, teldeki = {}; x.textAlign = "center"; x.font = "bold 12px Segoe UI, sans-serif";
    for (let i = ilkGorunen(N, tMin); i < N.length && N[i].t <= tMax; i++) {
      const n = N[i]; if (!n.tel) continue;
      const px = g.X(n.t), py = g.Y(n.tel), aktif = pos >= n.t && pos < n.t + n.sure, secili = T.secili.has(n.id);
      const zayif = (n.guven ?? 1) < (T.zayifEsik ?? 0.45), sonuc = T.sonuc.get(n.id);
      const renk = sonuc ? SONUC_RENK[sonuc] : aktif ? "#f2a33a" : zayif ? "#8a6a2e" : n.kaynak === "elle" ? "#3f6f8f" : "#5a4d3c";
      x.fillStyle = renk; x.globalAlpha = 0.45; x.fillRect(px, py - 2, Math.max(0, n.sure * T.pxsn - 2), 4); x.globalAlpha = 1;
      const gen = n.perde > 9 ? 24 : 19;
      x.beginPath(); x.roundRect(px - gen / 2, py - 9.5, gen, 19, 5); x.fill();
      if (secili) { x.strokeStyle = "#fff"; x.lineWidth = 2; x.stroke(); }
      x.fillStyle = (aktif || sonuc) ? "#1a1205" : "#fff"; x.fillText(n.tk && n.tk.r ? `‹${n.perde}›` : String(n.perde), px, py + 0.5);
      const on = teldeki[n.tel];
      if (n.tk || (on && on.n.tk && on.n.tk.s)) { teknikCiz(x, n, px, py, on, "#e6d3ae"); x.font = "bold 12px Segoe UI, sans-serif"; }
      teldeki[n.tel] = { n, px };
    }
    x.textAlign = "left";
  }
  // akor adlari (degistiginde ya da araya mesafe girince yazilir)
  if (T.akorlar.length) {
    x.font = "bold 12px Segoe UI, sans-serif"; x.fillStyle = "#e8c547";
    let sonX = -999, sonSag = -999, sonAd = "";
    for (let i = ilkGorunen(T.akorlar, tMin); i < T.akorlar.length && T.akorlar[i].t <= tMax; i++) {
      const a = T.akorlar[i], px = g.X(a.t);
      if (!a.ad) { sonAd = ""; continue; }
      if ((a.ad === sonAd && px - sonX < 240) || px - 7 < sonSag) continue;
      x.fillText(a.ad, px - 7, 27); sonX = px; sonAd = a.ad; sonSag = px - 7 + x.measureText(a.ad).width + 8;
    }
  }
  // sol serit: tel adlari
  x.fillStyle = "#1b1611"; x.fillRect(0, 0, TB.sol, h);
  x.font = "12px Segoe UI, sans-serif"; x.fillStyle = "#b8aa90"; x.textAlign = "center";
  for (let tel = 1; tel <= 6; tel++) x.fillText(NOTA_EN[(acikTel(tel) + T.ton + 12) % 12], TB.sol / 2, g.Y(tel));
  x.textAlign = "left";
  // oynatma cizgisi
  x.fillStyle = "#fff"; x.fillRect(g.x0 - 1, 12, 2, h - 12);
}

function sapCiz() {
  const cv = $("tb-sap"), x = hazirla(cv), w = cv.clientWidth, h = cv.clientHeight, d = T.doc, pos = simdikiKonum();
  let maxPerde = 15;
  if (d) for (const n of d.notalar) if (n.perde > maxPerde - 1) maxPerde = Math.min(24, n.perde + 1);
  const sol = 46, sag = 12, ust = 16, satir = (h - ust - 22) / 5, pg = (w - sol - sag) / maxPerde;
  const PX = (perde) => perde === 0 ? sol - 16 : sol + (perde - 0.5) * pg, PY = (tel) => ust + (tel - 1) * satir;
  x.fillStyle = "#2a2018"; x.fillRect(sol, ust - 8, w - sol - sag, 5 * satir + 16);
  x.textAlign = "center"; x.textBaseline = "middle"; x.font = "11px Segoe UI, sans-serif";
  for (let p = 0; p <= maxPerde; p++) {
    x.fillStyle = p === 0 ? "#f3ead9" : "#6e6455"; x.fillRect(sol + p * pg - (p === 0 ? 2 : 1), ust - 8, p === 0 ? 4 : 2, 5 * satir + 16);
    if (p > 0) { x.fillStyle = "#b8aa90"; x.fillText(String(p), PX(p), h - 8); }
    if ([3, 5, 7, 9, 15, 17, 19, 21].includes(p)) { x.fillStyle = "#5a4d3c"; x.beginPath(); x.arc(PX(p), ust + 2.5 * satir, 5, 0, 7); x.fill(); }
    if (p === 12 || p === 24) { x.fillStyle = "#5a4d3c"; for (const s of [1.5, 3.5]) { x.beginPath(); x.arc(PX(p), ust + s * satir, 5, 0, 7); x.fill(); } }
  }
  for (let tel = 1; tel <= 6; tel++) {
    x.strokeStyle = "#b9b0a0"; x.lineWidth = 0.8 + tel * 0.35; x.beginPath(); x.moveTo(sol, PY(tel)); x.lineTo(w - sag, PY(tel)); x.stroke();
    x.fillStyle = "#b8aa90"; x.fillText(NOTA_EN[(acikTel(tel) + T.ton + 12) % 12], 10, PY(tel));
  }
  // senin o an caldigin nota (mavi halka)
  const p = G.durum && G.durum.perde, calinan = p && p.var ? p.midi - T.ton : null;      // sarki kaydirildiysa perdeler yine tabdaki gibi
  if (calinan !== null) for (let tel = 1; tel <= 6; tel++) {
    const perde = calinan - acikTel(tel);
    if (perde >= 0 && perde <= maxPerde) { x.strokeStyle = "#6fb3e0"; x.lineWidth = 2; x.beginPath(); x.arc(PX(perde), PY(tel), 11, 0, 7); x.stroke(); }
  }
  if (!d) return;
  // siradaki ve calan notalar
  const N = d.notalar, ufuk = 0.9 * T.hiz;
  x.font = "bold 11px Segoe UI, sans-serif";
  for (let i = ilkGorunen(N, pos - 6); i < N.length && N[i].t <= pos + ufuk; i++) {
    const n = N[i]; if (!n.tel || n.perde > maxPerde) continue;
    const aktif = pos >= n.t && pos < n.t + Math.max(n.sure, 0.12), px = PX(n.perde), py = PY(n.tel);
    if (aktif) {
      const dogru = calinan === n.midi;
      x.fillStyle = dogru ? "#4cc38a" : "#f2a33a"; x.beginPath(); x.arc(px, py, 10, 0, 7); x.fill();
      x.fillStyle = "#1a1205"; x.fillText(NOTA_EN[(n.midi + T.ton + 12) % 12], px, py + 0.5);
    } else if (n.t > pos) {
      const yakin = 1 - (n.t - pos) / ufuk;
      x.strokeStyle = `rgba(242,163,58,${0.25 + 0.6 * yakin})`; x.lineWidth = 2; x.beginPath(); x.arc(px, py, 10 + 8 * (1 - yakin), 0, 7); x.stroke();
    }
  }
}

// ---------------- akorlar ----------------
const AKOR_KALIP = [["5", [0, 7]], ["", [0, 4, 7]], ["m", [0, 3, 7]], ["7", [0, 4, 7, 10]], ["maj7", [0, 4, 7, 11]], ["m7", [0, 3, 7, 10]],
  ["sus2", [0, 2, 7]], ["sus4", [0, 5, 7]], ["dim", [0, 3, 6]], ["7", [0, 4, 10]], ["m7", [0, 3, 10]]];
function akorAdi(midiler) {
  const bas = Math.min(...midiler) % 12, siniflar = [...new Set(midiler.map(m => m % 12))];
  if (siniflar.length < 2) return "";
  // Cevrim (bas notasi kok olmayan) akorlari yalnizca 3+ farkli notada ara
  for (const kok of [bas, ...(siniflar.length > 2 ? siniflar.filter(s => s !== bas) : [])]) {
    const aralik = siniflar.map(s => (s - kok + 12) % 12).sort((a, b) => a - b).join(",");
    for (const [ek, kalip] of AKOR_KALIP) if (kalip.join(",") === aralik) return NOTA_EN[kok] + ek + (kok !== bas ? "/" + NOTA_EN[bas] : "");
  }
  return "";
}
function akorlariHesapla() {
  T.zayifEsik = T.doc ? zayifEsigi(T.doc.notalar) : 0.45;
  const liste = []; let grup = null;
  for (const n of (T.doc ? T.doc.notalar : [])) {
    if (grup && n.t - grup.t < 0.035) grup.notalar.push(n);
    else { if (grup && grup.notalar.length > 1) liste.push(grup); grup = { t: n.t, notalar: [n] }; }
  }
  if (grup && grup.notalar.length > 1) liste.push(grup);
  for (const a of liste) { a.ad = akorAdi(a.notalar.map(n => n.midi + T.ton + 12)); a.anahtar = a.notalar.map(n => n.tel + ":" + n.perde).sort().join(" "); }
  T.akorlar = liste;
  $("tb-akor").classList.toggle("gizli", !liste.length);
}
function akorKutusu(x, x0, y0, baslik, akor, renk) {
  const tg = 17, pg = 19, satir = 5, sol = x0 + 34, ust = y0 + 34;
  x.textAlign = "left"; x.textBaseline = "middle";
  x.font = "11px Segoe UI, sans-serif"; x.fillStyle = "#b8aa90"; x.fillText(baslik, x0, y0 + 6);
  if (!akor) { x.fillText("–", sol, ust + 30); return; }
  const basGen = x.measureText(baslik).width;
  x.font = "bold 17px Segoe UI, sans-serif"; x.fillStyle = renk; x.fillText(akor.ad || "", x0 + basGen + 14, y0 + 6);
  const basili = akor.notalar.filter(n => n.perde > 0).map(n => n.perde);
  const enDusuk = basili.length ? Math.min(...basili) : 1, taban = (basili.length && Math.max(...basili) > satir) ? enDusuk : 1;
  x.strokeStyle = "#6e6455"; x.lineWidth = 1;
  for (let i = 0; i < 6; i++) { x.beginPath(); x.moveTo(sol + i * tg, ust); x.lineTo(sol + i * tg, ust + satir * pg); x.stroke(); }
  for (let p = 0; p <= satir; p++) { x.lineWidth = (p === 0 && taban === 1) ? 4 : 1; x.strokeStyle = (p === 0 && taban === 1) ? "#f3ead9" : "#6e6455";
    x.beginPath(); x.moveTo(sol, ust + p * pg); x.lineTo(sol + 5 * tg, ust + p * pg); x.stroke(); }
  x.font = "11px Segoe UI, sans-serif"; x.fillStyle = "#b8aa90"; x.textAlign = "right";
  if (taban > 1) x.fillText(taban + ". perde", sol - 8, ust + pg / 2);
  x.textAlign = "center";
  for (let tel = 6; tel >= 1; tel--) {                   // soldan saga: kalin Mi ... ince Mi
    const px = sol + (6 - tel) * tg, n = akor.notalar.find(q => q.tel === tel);
    if (!n) { x.fillStyle = "#6e6455"; x.fillText("×", px, ust - 10); }
    else if (n.perde === 0) { x.strokeStyle = renk; x.lineWidth = 1.5; x.beginPath(); x.arc(px, ust - 10, 4.5, 0, 7); x.stroke(); }
    else { const sira = n.perde - taban; if (sira < 0 || sira >= satir) continue;
      x.fillStyle = renk; x.beginPath(); x.arc(px, ust + (sira + 0.5) * pg, 6.5, 0, 7); x.fill(); }
  }
  x.textAlign = "left"; x.fillStyle = "#b8aa90";
  x.fillText(akor.notalar.slice().sort((a, b) => b.tel - a.tel).map(n => NOTA_EN[(n.midi + T.ton + 12) % 12]).join(" "), sol + 5 * tg + 14, ust + 2.5 * pg);
}
function akorCiz() {
  const cv = $("tb-akor"); if (!T.akorlar.length || cv.classList.contains("gizli")) return;
  const x = hazirla(cv), pos = simdikiKonum(), A = T.akorlar, i = ilkGorunen(A, pos + 0.02);
  const simdi = i > 0 && pos - A[i - 1].t < 3 ? A[i - 1] : null;
  let sonra = null;
  for (let k = i; k < A.length && A[k].t - pos < 20; k++) if (!simdi || (A[k].ad || A[k].anahtar) !== (simdi.ad || simdi.anahtar)) { sonra = A[k]; break; }
  akorKutusu(x, 12, 4, "ŞİMDİ", simdi, "#f2a33a");
  akorKutusu(x, Math.max(215, cv.clientWidth / 2), 4, sonra ? `SIRADAKİ (${Math.max(0, (sonra.t - pos) / (T.hiz || 1)).toFixed(1)} sn)` : "SIRADAKİ", sonra, "#6fb3e0");
}

// ---------------- fare ----------------
function fareBilgi(e) {
  const g = tabGeo(), r = g.cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const tel = Math.round((my - TB.ust - TB.satir / 2) / TB.satir) + 1;
  let nota = null;
  if (T.doc && my >= TB.ust - 4) {
    let enIyi = 13;
    for (const n of T.doc.notalar) { if (n.tel !== tel) continue; const dx = Math.abs(g.X(n.t) - mx); if (dx < enIyi) { enIyi = dx; nota = n; } }
  }
  return { g, mx, my, t: g.Tt(mx), tel, cetvel: my < TB.ust - 4, telGecerli: tel >= 1 && tel <= 6, nota };
}
function tabFareBas(e) {
  if (!T.sid) return;
  const f = fareBilgi(e); e.preventDefault();
  if (T.duzenle && T.doc && !f.cetvel) {
    if (f.nota) {
      if (e.ctrlKey || e.shiftKey) { T.secili.has(f.nota.id) ? T.secili.delete(f.nota.id) : T.secili.add(f.nota.id); }
      else if (!T.secili.has(f.nota.id)) { T.secili.clear(); T.secili.add(f.nota.id); }
      T.perdeGiris = "";
      T.surukle = { tip: "nota", x: e.clientX, y: e.clientY, anlik: goruntu(), oynadi: false,
                    asil: seciliNotalar().map(n => ({ n, t: n.t, tel: n.tel })) };
    } else if (f.telGecerli) {
      const t = +yapistir(f.t).toFixed(4), perde = T.sonPerde;
      const n = { id: T.sonId++, t, sure: +Math.max(0.08, izgaraAdimi(t)).toFixed(4), midi: acikTel(f.tel) + perde, tel: f.tel, perde, guven: 1, kaynak: "elle", sabit: true };
      degistir(() => { T.doc.notalar.push(n); });
      T.secili.clear(); T.secili.add(n.id); T.perdeGiris = "";
    }
    return;
  }
  T.surukle = { tip: "kaydir", x: e.clientX, pos0: simdikiKonum(), t: f.t, nota: f.nota, sonGit: 0 };
}
function tabFareOynat(e) {
  const s = T.surukle; if (!s) return;
  const dx = e.clientX - s.x;
  if (s.tip === "kaydir") {
    if (Math.abs(dx) < 4) return;
    T.elKonum = Math.max(0, Math.min(T.uzunluk, s.pos0 - dx / T.pxsn));
    const simdi = performance.now(); if (simdi - s.sonGit > 120) { s.sonGit = simdi; git(T.elKonum); }
  } else if (s.tip === "nota") {
    const dy = e.clientY - s.y;
    if (!s.oynadi && Math.abs(dx) < 4 && Math.abs(dy) < 8) return;
    s.oynadi = true;
    const telFark = s.asil.length === 1 ? Math.round(dy / TB.satir) : 0;
    for (const a of s.asil) {
      a.n.t = +yapistir(a.t + dx / T.pxsn).toFixed(4); delete a.n.v; delete a.n.vs;
      const yeniTel = a.tel + telFark, perde = a.n.midi - (teller()[6 - yeniTel] ?? 999);
      if (yeniTel >= 1 && yeniTel <= 6 && perde >= 0 && perde <= 24) { a.n.tel = yeniTel; a.n.perde = perde; a.n.sabit = true; }
    }
  }
}
function tabFareBirak(e) {
  const s = T.surukle; if (!s) return; T.surukle = null;
  if (s.tip === "kaydir") {
    const hedef = T.elKonum !== null ? T.elKonum : (s.nota ? s.nota.t : s.t);
    T.konum = Math.max(0, hedef); T.konumZaman = performance.now(); T.elKonum = null;
    git(Math.max(0, hedef));
  } else if (s.tip === "nota" && s.oynadi) {
    degistir(() => {}, s.anlik);
  }
}
function tabTeker(e) {
  if (!T.sid) return; e.preventDefault();
  if (e.ctrlKey) { T.pxsn = Math.max(40, Math.min(600, T.pxsn * (e.deltaY < 0 ? 1.15 : 0.87))); $("tb-zoom").value = T.pxsn; return; }
  const hedef = Math.max(0, Math.min(T.uzunluk, simdikiKonum() + (e.deltaY + e.deltaX) / T.pxsn));
  T.konum = hedef; T.konumZaman = performance.now(); git(hedef);
}

// ---------------- klavye ----------------
function tabKlavye(e) {
  if (!$("s-tab").classList.contains("secili") || !T.sid) return;
  if (!kisayolSerbest(e)) return;
  const k = e.key, secili = T.duzenle ? seciliNotalar() : [];
  if (k === " ") { e.preventDefault(); document.activeElement.blur(); api.calar_oynat(null); return; }
  if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? ileriAl() : geriAl(); return; }
  if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "y") { e.preventDefault(); ileriAl(); return; }
  if (secili.length) {
    if (/^[0-9]$/.test(k)) {
      const simdi = performance.now();
      let giris = (simdi - T.perdeZaman < 900 && T.perdeGiris.length === 1 && +(T.perdeGiris + k) <= 24) ? T.perdeGiris + k : k;
      T.perdeGiris = giris; T.perdeZaman = simdi; const perde = +giris; T.sonPerde = perde;
      degistir(() => secili.forEach(n => { n.perde = perde; n.midi = acikTel(n.tel) + perde; n.sabit = true; n.guven = 1; }));
      return;
    }
    if (k === "Delete" || k === "Backspace") { e.preventDefault(); degistir(() => { T.doc.notalar = T.doc.notalar.filter(n => !T.secili.has(n.id)); T.secili.clear(); }); return; }
    if (k === "Escape") { T.secili.clear(); return; }
    if (k === "ArrowUp" || k === "ArrowDown") {
      e.preventDefault(); const yon = k === "ArrowUp" ? -1 : 1;
      degistir(() => secili.forEach(n => { const tel = n.tel + yon, perde = n.midi - (teller()[6 - tel] ?? 999);
        if (tel >= 1 && tel <= 6 && perde >= 0 && perde <= 24) { n.tel = tel; n.perde = perde; n.sabit = true; } }));
      return;
    }
    if (k === "ArrowLeft" || k === "ArrowRight") {
      e.preventDefault(); const yon = k === "ArrowLeft" ? -1 : 1;
      degistir(() => secili.forEach(n => { const adim = izgaraAdimi(n.t); delete n.v; delete n.vs;
        if (e.shiftKey) n.sure = +Math.max(0.04, n.sure + yon * adim).toFixed(4);
        else n.t = +Math.max(0, T.izgara ? yapistir(n.t + yon * adim) : n.t + yon * 0.02).toFixed(4); }));
      return;
    }
    if (!e.ctrlKey && !e.metaKey && !e.altKey && "hpsbvmr".includes(k.toLowerCase()) && k.length === 1) { teknikDegis(k.toLowerCase()); return; }
    if (k === "+" || k === "-" || k === "=") {
      const yon = k === "-" ? -1 : 1;
      degistir(() => secili.forEach(n => { const perde = n.perde + yon; if (perde >= 0 && perde <= 24) { n.perde = perde; n.midi = acikTel(n.tel) + perde; n.sabit = true; } }));
      return;
    }
  }
  const kk = k.toLowerCase();
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (k === "ArrowLeft") git(Math.max(0, simdikiKonum() - 2));
  else if (k === "ArrowRight") git(simdikiKonum() + 2);
  else if (k === "Home") basaDon();
  else if (kk === "n") { if (T.puan && T.puan.bekliyor) api.nota_atla(); }
  else if (kk === "a") donguNokta("a");
  else if (kk === "b") donguNokta("b");
  else if (kk === "l") donguAyarla({ acik: !T.dongu.acik });
  else if (kk === "e") { T.duzenle = !T.duzenle; T.secili.clear(); tabDugmeler(); }
  else if (kk === "p") api.puan_ayarla({ acik: !(T.puan && T.puan.acik) });
}
