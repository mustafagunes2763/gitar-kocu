"""Calma modu hakemi: tabdaki notalarla calinanlari karsilastirir.

Iki mod:
  akis    : sarki akar; her nota icin "tam / erken / gec / yanlis / calinmadi" karari.
  bekleme : sarki, dogru nota calinana kadar o notanin basinda bekler.

Girdiler (Analizci is parcacigindan):
  konum(pos, caliyor, hiz)   sarkinin su anki konumu (gecikme duzeltilmis)
  vurus(pos)                 gitarda yeni bir pena vurusu algilandi
  kare(pos, midi, db, spektrum_al)   ~10 ms'de bir perde olcumu
"""
import math
import threading
from collections import deque

import numpy as np

TOLERANS = {"kolay": 0.15, "normal": 0.10, "siki": 0.06}     # saniye (gercek zaman)
GRUP_SN = 0.035
SES_KAPISI_DB = -50.0
ZAYIF_GUVEN = 0.45           # otomatik cikarilan notada bundan dusuk guven = "emin degil"
ZAYIF_EN_COK = 0.4           # notalarin en fazla bu kadari "emin degil" sayilir


def zayif_esigi(notalar):
    """Bu guvenin altindaki notalar 'emin degil' sayilir. Model bir sarkida genel olarak dusuk guven
    verdiyse hepsini elemek yerine yalnizca en dusuklerini ele. (tab.js'teki zayifEsigi ile ayni)"""
    g = sorted(float(n.get("guven", 1.0) if n.get("guven") is not None else 1.0) for n in notalar)
    return min(ZAYIF_GUVEN, g[int(ZAYIF_EN_COK * len(g))]) if g else 0.0


# ---------------------------------------------------------------------
#  Gitar girisinde pena vurusu (onset) algilama
# ---------------------------------------------------------------------
class VurusAlgilayici:
    """Temiz gitar sinyalinde ani seviye ya da tiz icerik artisini yakalar."""

    def __init__(self, sr, adim=128):
        self.sr, self.adim = sr, adim
        n = max(4, int(0.045 * sr / adim))
        self._gecmis = deque(maxlen=n)
        self._gecmis_tiz = deque(maxlen=n)
        self._artik = np.zeros(0, np.float32)
        self._onceki = 0.0
        self._son = -10 ** 12
        self.kapi_db = -48.0

    def besle(self, x, ornek_no):
        """x: yeni blok, ornek_no: ilk orneginin sirasi. Donus: vurus ornek siralari."""
        veri = np.concatenate([self._artik, np.asarray(x, np.float32)])
        bas = ornek_no - len(self._artik)
        a = self.adim
        n = len(veri) // a
        bulunan = []
        for k in range(n):
            p = veri[k * a:(k + 1) * a]
            e = 10 * math.log10(float(np.mean(p * p)) + 1e-12)
            d = np.diff(p, prepend=self._onceki)
            self._onceki = float(p[-1])
            tiz = 10 * math.log10(float(np.mean(d * d)) + 1e-12)
            if len(self._gecmis) == self._gecmis.maxlen:
                s = bas + k * a
                yukseldi = e - min(self._gecmis) > 9.0 or tiz - min(self._gecmis_tiz) > 14.0
                if e > self.kapi_db and yukseldi and s - self._son > 0.07 * self.sr:
                    bulunan.append(s)
                    self._son = s
            self._gecmis.append(e)
            self._gecmis_tiz.append(tiz)
        self._artik = veri[n * a:]
        return bulunan


# ---------------------------------------------------------------------
#  Akor dogrulama: beklenen notalar spektrumda var mi?
# ---------------------------------------------------------------------
def _harmonikler_var(S, bin_hz, midi, ref):
    f0 = 440.0 * 2 ** ((midi - 69) / 12)
    var = []
    for h in (1, 2, 3):
        b = f0 * h / bin_hz
        lo, hi = int(b * 0.97), int(math.ceil(b * 1.03)) + 1
        if hi >= len(S):
            var.append(False)
            continue
        tepe = float(S[lo:hi].max())
        # Gercek bir harmonik, cevresindeki tabandan belirgin yuksektir; pena darbesinin
        # genis bantli gurultusu ise her yerde ayni seviyededir.
        taban = float(np.median(S[int(b * 0.8):int(b * 1.2) + 2]))
        var.append(tepe >= 0.12 * ref and tepe >= 4.0 * taban)
    return var


def akor_dogrula(S, bin_hz, midiler, zorluk, kok=None):
    """S: genlik spektrumu. Akorun kok notasi (ve zorluga gore digerleri) caliniyor mu?"""
    lo, hi = int(70 / bin_hz), int(1600 / bin_hz)
    ref = float(S[lo:hi].max())
    if ref <= 1e-6:
        return False
    kok = min(midiler) if kok is None else kok
    k = _harmonikler_var(S, bin_hz, kok, ref)
    kok_var = (k[0] and (k[1] or k[2])) or (zorluk != "siki" and k[1] and k[2])
    if zorluk == "kolay":
        return kok_var or any(_harmonikler_var(S, bin_hz, m, ref)[0] for m in midiler)
    if zorluk == "normal":
        return kok_var
    diger = [m for m in midiler if m != kok]
    sayi = sum(1 for m in diger if any(_harmonikler_var(S, bin_hz, m, ref)[:2]))
    return kok_var and sayi >= math.ceil(len(diger) / 2)


def _kabul_edilen(n):
    """Teknikli notada hangi perdeler dogru sayilir? (bend yukselirken, armonik ust seste duyulur)"""
    m, tk = int(n["midi"]), n.get("tk") or {}
    kabul = {m}
    if tk.get("b"):
        kabul |= set(range(m, m + int(math.ceil(float(tk["b"]))) + 1))
    if tk.get("v"):
        kabul |= {m, m + 1} if tk.get("b") else {m}
    if tk.get("r"):
        p = n.get("perde")
        kabul |= {m + 12, m - (p or 0) + {12: 12, 7: 19, 19: 19, 5: 24, 24: 24, 4: 28, 9: 28}.get(p, 12)}
    return kabul


# ---------------------------------------------------------------------
#  Hakem
# ---------------------------------------------------------------------
class Hakem:
    def __init__(self, durak_ayarla=None):
        self._kilit = threading.RLock()
        self.durak_ayarla = durak_ayarla or (lambda t: None)   # bekleme modunda sarkiyi durduracagi an
        self.acik = False
        self.mod = "akis"
        self.zorluk = "normal"
        self.ton = 0                 # sarki kac yarim ses kaydirilarak caliniyor (beklenen notalar da kayar)
        self.gecikme = 0.03          # sn: ses karti gidis-donus + algilama gecikmesi
        self._t = np.zeros(0)
        self._emin_sayisi = 0        # puana giren (uygulamanin emin oldugu) grup sayisi
        self._gruplar = []           # [{"t","midiler","kok","idler"}]
        self.etiket = None           # hangi sarki (gecmis kaydi icin)
        self._biten = []             # biten turlarin ozetleri (uygulama alip kaydeder)
        self._caliyordu = False
        self._sifirla_tur(0.0, ilk=True)
        self.tur = 0
        self.turlar = []
        self._yeni = []
        self.mesaj = None

    # ---------- ayar / hedef ----------
    def ayarla(self, acik=None, mod=None, zorluk=None, gecikme_ms=None):
        with self._kilit:
            if gecikme_ms is not None:
                self.gecikme = float(np.clip(gecikme_ms, -50, 500)) / 1000.0
            if mod is None and zorluk is None and acik is None:
                return
            self._yeni_tur(self._son_pos)          # ayar degismeden once o ana kadarki turu kapat
            if mod in ("akis", "bekleme"):
                self.mod = mod
            if zorluk in TOLERANS:
                self.zorluk = zorluk
            if acik is not None:
                self.acik = bool(acik)
            self._sifirla_tur(self._son_pos)

    def bitir(self):
        """Suren turu kapatip ozetini cikarir (sarki degisirken / uygulama kapanirken)."""
        with self._kilit:
            self._yeni_tur(self._son_pos)

    def bitenleri_al(self):
        with self._kilit:
            b, self._biten = self._biten, []
            return b

    def hedef_yukle(self, notalar, etiket=None):
        with self._kilit:
            self._yeni_tur(self._son_pos)          # eski sarkinin turunu eski etiketle kapat
            self.etiket = etiket
            sirali = sorted((n for n in notalar if n.get("midi") is not None), key=lambda n: (n["t"], n["midi"]))
            esik = zayif_esigi(sirali)
            kaydirilan = {}                        # tel -> bu telde bir onceki nota sonrakine kaydirildi mi
            gruplar = []
            for n in sirali:
                tk = n.get("tk") or {}
                legato = bool(tk.get("h") or tk.get("p") or kaydirilan.get(n.get("tel")))
                kaydirilan[n.get("tel")] = bool(tk.get("s"))
                emin = (1.0 if n.get("guven") is None else float(n["guven"])) >= esik
                if gruplar and n["t"] - gruplar[-1]["t"] < GRUP_SN:
                    gruplar[-1]["midiler"].append(int(n["midi"]))
                    gruplar[-1]["idler"].append(n.get("id"))
                    gruplar[-1]["emin"] |= emin
                    gruplar[-1]["kabul"] |= _kabul_edilen(n)
                    gruplar[-1]["legato"] &= legato
                    if emin:
                        gruplar[-1]["eminler"].append(int(n["midi"]))
                else:
                    gruplar.append({"t": float(n["t"]), "midiler": [int(n["midi"])], "idler": [n.get("id")], "emin": emin,
                                    "eminler": [int(n["midi"])] if emin else [],
                                    "kabul": _kabul_edilen(n), "legato": legato})
            for g in gruplar:
                g["kok"] = min(g["eminler"] or g["midiler"])     # kok notayi emin olunanlardan sec
                g["siniflar"] = {m % 12 for m in g["midiler"]}
            self._gruplar = gruplar
            self._emin_sayisi = sum(1 for g in gruplar if g["emin"])
            self._t = np.array([g["t"] for g in gruplar])
            self._sifirla_tur(self._son_pos)

    # ---------- tur (gecis) yonetimi ----------
    def _sifirla_tur(self, pos, ilk=False):
        n = len(self._gruplar)
        self._durum = [None] * n            # None | "tam" | "erken" | "gec" | "yanlis" | "kacti"
        self._i = int(np.searchsorted(self._t, pos - 0.02)) if n else 0
        self._kareler = deque(maxlen=400)   # (pos, midi | None, akor_grubu, akor_ok)
        self._vuruslar = deque(maxlen=64)   # [pos, kullanildi]
        self.toplam = self.isabet = self.seri = self.en_seri = 0
        self.sayac = {"tam": 0, "erken": 0, "gec": 0, "yanlis": 0, "kacti": 0}
        self._tur_bas = pos
        self._son_pos = pos
        self._son_isabet_vurus = -1e9
        self._hiz = 1.0
        self._uyan_sayac = 0
        self.bekliyor = False
        if not ilk:
            self._durak_guncelle()

    def _yeni_tur(self, pos, kaydet=True):
        if kaydet and self.acik and self.mod == "akis":
            # Turun sonunda karari verilmemis notalari kapat (ozet eksik kalmasin)
            k = self._i
            while k < len(self._gruplar) and self._gruplar[k]["t"] <= self._son_pos - 0.05:
                if self._durum[k] is None and not self._dene(k):
                    self._kapat(k)
                k += 1
        if kaydet and self.toplam >= 3:
            yuzde = round(100.0 * self.isabet / self.toplam)
            self.turlar.append(yuzde)
            self.turlar = self.turlar[-8:]
            self._biten.append({
                "etiket": self.etiket, "yuzde": yuzde, "toplam": self.toplam, "isabet": self.isabet,
                "sayac": dict(self.sayac), "en_seri": self.en_seri, "mod": self.mod, "zorluk": self.zorluk,
                "hiz": round(self._hiz, 3), "a": round(self._tur_bas, 2), "b": round(self._son_pos, 2),
                "grup_sayisi": self._emin_sayisi,
                # hangi anlarda dogru / hatali: zorlanilan olculeri bulmak icin
                "olcum": [(g["t"], d in ("tam", "erken", "gec")) for g, d in zip(self._gruplar, self._durum)
                          if d in ("tam", "erken", "gec", "yanlis", "kacti") and g["emin"]]})
        self.tur += 1
        self._sifirla_tur(pos)

    def atla(self):
        """Bekleme modunda siradaki notayi calmadan gec (tabdaki nota yanlis olabilir)."""
        with self._kilit:
            if self.acik and self.mod == "bekleme" and self._i < len(self._gruplar):
                self._durum[self._i] = "atlandi"
                self._i += 1
                self._uyan_sayac = 0
                self.mesaj = None
                self._durak_guncelle()

    def _durak_guncelle(self):
        # Emin olunmayan notada sarkiyi bekletme: yanlis cikarilmis notada takilip kalinmasin
        while self.mod == "bekleme" and self._i < len(self._gruplar) and not self._gruplar[self._i]["emin"]:
            self._durum[self._i] = "atlandi"
            self._i += 1
        if self.acik and self.mod == "bekleme" and self._i < len(self._gruplar):
            self.durak_ayarla(self._gruplar[self._i]["t"])
        else:
            self.durak_ayarla(None)

    # ---------- eslestirme ----------
    def _eslesir(self, g, midi):
        if midi is None:
            return False
        if len(g["midiler"]) == 1:
            kabul = g["kabul"]
            return midi in kabul or (self.zorluk == "kolay" and midi % 12 in {m % 12 for m in kabul})
        if self.zorluk == "siki":
            return midi % 12 == g["kok"] % 12
        return midi % 12 in g["siniflar"]

    def _vurus_sonrasi(self, gi, vpos):
        """Bir vurustan sonraki karelerde hedef grup duyuluyor mu? Donus: (eslesti, baskin_midi)"""
        g = self._gruplar[gi]
        h = self._hiz
        uyan, midiler = 0, []
        for pos, midi, akor_g, akor_ok in self._kareler:
            if vpos + 0.02 * h <= pos <= vpos + 0.22 * h:
                if midi is not None:
                    midiler.append(midi)
                if self._eslesir(g, midi) or (akor_g == gi and akor_ok and pos >= vpos + 0.06 * h):
                    uyan += 1
        baskin = max(set(midiler), key=midiler.count) if midiler else None
        return uyan >= 2, baskin

    def _dene(self, gi):
        """Akis modunda: gi grubu icin uygun bir vurus var mi? Varsa sonucu yazar."""
        g = self._gruplar[gi]
        tau = TOLERANS[self.zorluk] * self._hiz
        adaylar = [v for v in self._vuruslar if not v[1] and abs(v[0] - g["t"]) <= tau]
        for v in sorted(adaylar, key=lambda v: abs(v[0] - g["t"])):
            ok, _ = self._vurus_sonrasi(gi, v[0])
            if ok:
                v[1] = True
                hata = (v[0] - g["t"]) / self._hiz
                yari = TOLERANS[self.zorluk] * 0.5
                tip = "tam" if abs(hata) <= max(yari, 0.035) else ("erken" if hata < 0 else "gec")
                self._sonuc(gi, tip, hata_ms=round(hata * 1000))
                return True
        if self.zorluk == "kolay" or g["legato"]:
            # Kolay'da ya da pena vurulmayan notada (cekic, cekme, kaydirma): dogru nota duyulduysa say
            uyan = sum(1 for pos, midi, ag, aok in self._kareler
                       if abs(pos - g["t"]) <= tau and (self._eslesir(g, midi) or (ag == gi and aok)))
            if uyan >= 3:
                self._sonuc(gi, "tam", hata_ms=None)
                return True
        return False

    def _kapat(self, gi):
        """Suresi dolan grubu 'yanlis' ya da 'calinmadi' olarak kapatir."""
        g = self._gruplar[gi]
        tau = TOLERANS[self.zorluk] * self._hiz
        adaylar = [v for v in self._vuruslar if not v[1] and abs(v[0] - g["t"]) <= tau]
        if adaylar:
            v = min(adaylar, key=lambda v: abs(v[0] - g["t"]))
            _, baskin = self._vurus_sonrasi(gi, v[0])
            v[1] = True
            self._sonuc(gi, "yanlis", duyulan=baskin, hata_ms=round((v[0] - g["t"]) / self._hiz * 1000))
        else:
            self._sonuc(gi, "kacti")

    def _sonuc(self, gi, tip, hata_ms=None, duyulan=None):
        g = self._gruplar[gi]
        self._durum[gi] = tip
        if not g["emin"]:
            # Uygulama bu notadan emin degil: puana katma. Dogru calindiysa yine de yesil goster.
            if tip in ("tam", "erken", "gec"):
                self._yeni.append({"g": gi, "t": g["t"], "idler": g["idler"], "tip": "tam", "hata_ms": hata_ms,
                                   "duyulan": None, "beklenen": [m + self.ton for m in g["midiler"]], "tur": self.tur, "puansiz": True})
            return
        self.toplam += 1
        self.sayac[tip] += 1
        if tip in ("tam", "erken", "gec"):
            self.isabet += 1
            self.seri += 1
            self.en_seri = max(self.en_seri, self.seri)
        else:
            self.seri = 0
        self._yeni.append({"g": gi, "t": g["t"], "idler": g["idler"], "tip": tip, "hata_ms": hata_ms,
                           "duyulan": None if duyulan is None else duyulan + self.ton,
                           "beklenen": [m + self.ton for m in g["midiler"]], "tur": self.tur})

    # ---------- Analizci'den gelen girdiler ----------
    def konum(self, pos, caliyor, hiz, beklemede=False):
        with self._kilit:
            self.bekliyor = bool(beklemede)
            if not self.acik or not self._gruplar:
                self._son_pos = pos
                return
            self._hiz = hiz
            fark = pos - self._son_pos
            if fark < -0.3 or fark > 1.5:               # basa sarma / dongu / atlama
                self._yeni_tur(pos)
            self._son_pos = pos
            # Sarki son notadan sonra durduysa (bitti) turu kapat
            akiyor = caliyor or beklemede
            if self._caliyordu and not akiyor and pos >= self._t[-1]:
                self._yeni_tur(pos)
            self._caliyordu = akiyor
            if self.mod == "bekleme":
                # Kapi durdurulamadan gecildiyse (ornek: ileri sarildi) o notalari atla
                atlandi = False
                while self._i < len(self._gruplar) and not beklemede and pos > self._gruplar[self._i]["t"] + 0.6 * hiz:
                    self._sonuc(self._i, "kacti")
                    self._i += 1
                    atlandi = True
                if atlandi:
                    self._durak_guncelle()
                return
            tau = TOLERANS[self.zorluk] * hiz
            while self._i < len(self._gruplar) and self._gruplar[self._i]["t"] + tau + 0.25 * hiz < pos:
                if self._durum[self._i] is None and not self._dene(self._i):
                    self._kapat(self._i)
                self._i += 1

    def vurus(self, pos):
        with self._kilit:
            if self.acik:
                self._vuruslar.append([pos, False])

    def kare(self, pos, midi, db, spektrum_al=None):
        with self._kilit:
            if not self.acik or not self._gruplar:
                return
            sesli = db is not None and db > SES_KAPISI_DB
            if midi is not None:
                midi -= self.ton                         # icerde hep tabdaki (kaydirilmamis) nota kullanilir
            tau = TOLERANS[self.zorluk] * self._hiz
            # En yakin bekleyen akor grubu icin spektrum dogrulamasi
            akor_g, akor_ok = None, False
            if sesli and spektrum_al is not None:
                aday = None
                if self.mod == "bekleme":
                    aday = self._i if self._i < len(self._gruplar) else None
                else:
                    j = int(np.searchsorted(self._t, pos))
                    for k in (j - 1, j):
                        if 0 <= k < len(self._gruplar) and self._durum[k] is None and \
                                abs(self._t[k] - pos) <= tau + 0.3 * self._hiz and \
                                (aday is None or abs(self._t[k] - pos) < abs(self._t[aday] - pos)):
                            aday = k
                if aday is not None and len(self._gruplar[aday]["midiler"]) > 1:
                    S, bin_hz = spektrum_al()
                    akor_g, akor_ok = aday, akor_dogrula(
                        S, bin_hz, [m + self.ton for m in self._gruplar[aday]["midiler"]], self.zorluk,
                        self._gruplar[aday]["kok"] + self.ton)
            self._kareler.append((pos, midi if sesli else None, akor_g, akor_ok))

            if self.mod == "bekleme":
                self._bekleme_adimi(pos, midi if sesli else None, akor_g, akor_ok)
                return
            # Akis: penceresi acik gruplari erkenden dene (aninda geri bildirim)
            k = self._i
            while k < len(self._gruplar) and self._gruplar[k]["t"] - tau <= pos:
                if self._durum[k] is None:
                    self._dene(k)
                k += 1

    def _bekleme_adimi(self, pos, midi, akor_g, akor_ok):
        if self._i >= len(self._gruplar):
            return
        gi = self._i
        g = self._gruplar[gi]
        tau = TOLERANS["normal"] * self._hiz
        if pos < g["t"] - tau - self.gecikme * self._hiz:
            return
        uyuyor = self._eslesir(g, midi) or (akor_g == gi and akor_ok)
        # Onceki notayla ayni perde ise hala cinlayan sesi sayma: yeni bir vurus iste
        ayni = gi > 0 and self._gruplar[gi - 1]["siniflar"] == g["siniflar"] and self._durum[gi - 1] is not None
        son_vurus = self._vuruslar[-1][0] if self._vuruslar else -1e9
        taze = (not ayni) or son_vurus > self._son_isabet_vurus + 1e-6
        if uyuyor and taze:
            self._uyan_sayac += 1
            if self._uyan_sayac >= 2:
                self._uyan_sayac = 0
                self._son_isabet_vurus = son_vurus
                self._sonuc(gi, "tam")
                self.mesaj = None
                self._i += 1
                self._durak_guncelle()
        else:
            self._uyan_sayac = 0
            if self.bekliyor and midi is not None and not self._eslesir(g, midi):
                self.mesaj = {"duyulan": midi + self.ton, "beklenen": [m + self.ton for m in g["midiler"]]}

    # ---------- arayuz ----------
    def durum(self):
        with self._kilit:
            yeni, self._yeni = self._yeni, []
            return {"acik": self.acik, "mod": self.mod, "zorluk": self.zorluk, "tur": self.tur,
                    "toplam": self.toplam, "isabet": self.isabet, "seri": self.seri, "en_seri": self.en_seri,
                    "bekliyor": self.bekliyor and self.mod == "bekleme", "turlar": list(self.turlar),
                    "gecikme_ms": round(self.gecikme * 1000), "grup_sayisi": self._emin_sayisi,
                    "mesaj": self.mesaj if self.bekliyor else None, "yeni": yeni,
                    "sayac": dict(self.sayac)}


# ---------------------------------------------------------------------
#  Gecikme kalibrasyonu: tik seslerine eslik et, ortalama gecikmeyi olc
# ---------------------------------------------------------------------
class Kalibrasyon:
    def __init__(self, sr, adet=8, aralik=0.6):
        from .metronom import _tik
        self.sr = sr
        self.adet = adet
        tik = _tik(sr, 1400.0) * 0.7
        self._iz = np.zeros(int((1.0 + adet * aralik + 0.6) * sr))
        self._ofsetler = [int((1.0 + k * aralik) * sr) for k in range(adet)]
        for o in self._ofsetler:
            self._iz[o:o + len(tik)] += tik
        self._bas = None
        self._vuruslar = []
        self.aktif = True
        self.sonuc = None
        self.vurus_no = 0

    def uret(self, ornek_no, n):
        if self._bas is None:
            self._bas = ornek_no
        p = ornek_no - self._bas
        self.vurus_no = sum(1 for o in self._ofsetler if o <= p)
        if p >= len(self._iz):
            self._bitir()
            return np.zeros(n)
        parca = self._iz[p:p + n]
        return parca if len(parca) == n else np.concatenate([parca, np.zeros(n - len(parca))])

    def vurus(self, ornek_no):
        if self.aktif and self._bas is not None:
            self._vuruslar.append(ornek_no - self._bas)

    def _bitir(self):
        if not self.aktif:
            return
        self.aktif = False
        farklar = []
        for o in self._ofsetler:
            yakin = [v - o for v in self._vuruslar if -0.15 * self.sr < v - o < 0.35 * self.sr]
            if yakin:
                farklar.append(min(yakin, key=abs))
        if len(farklar) < 5:
            self.sonuc = {"ok": False, "mesaj": f"Yalnızca {len(farklar)} vuruş duyuldu. Her tık sesinde bir tele vur ve tekrar dene."}
            return
        f = np.array(farklar) / self.sr * 1000.0
        med = float(np.median(f))
        self.sonuc = {"ok": True, "gecikme_ms": round(med, 1), "sayi": len(farklar),
                      "dagilim_ms": round(float(np.median(np.abs(f - med))), 1)}
