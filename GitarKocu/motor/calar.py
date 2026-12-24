"""Sarki oynatici: parca mikseri, ton bozmadan hiz, A-B dongusu.

Yapisi:
  - Uretici is parcacigi sesi ~120 ms onceden hazirlayip kuyruga koyar.
  - Ses karti geri cagrisi (oku) kuyruktan alir; agir is yapmaz.
  - Kuyruktaki her ornegin sarkinin hangi anina ait oldugu saklanir, boylece
    "su an kulakliktan duyulan an" ornek hassasiyetinde bilinir
    (Asama 4'te calinan notalarla eslestirmek icin gerekli).
"""
import logging
import threading
from collections import deque

import numpy as np

from .dosya import ses_oku
from .esneme import FazVokoder

log = logging.getLogger("gitarkocu")

PARCA_SIRASI = ["drums", "bass", "vocals", "guitar", "piano", "other", "tamami"]
PARCA_TR = {"drums": "Davul", "bass": "Bas", "vocals": "Vokal", "guitar": "Gitar",
            "piano": "Piyano", "other": "Diğer", "tamami": "Şarkının tamamı",
            "tab": "Tab sesi"}

ON_TAMPON_SN = 0.12
PARCA_BOYU = 512
GECIS = 256  # dongu donuslerinde tik sesini onleyen yumusak gecis (ornek)
KORU_ORNEK = 512  # ayar degisince korunan, calmak uzere olan ses
GIRIS = 48        # konum degisince ilk 1 ms: tik sesi olmasin, notanin atagi da kaybolmasin


class _Kol:
    """Vokoder kolu: birlikte islenen parcalar."""

    def __init__(self, n, hs, davul):
        self.pv = FazVokoder(n, hs)
        self.davul = davul
        self.oran = 1.0            # ton kaydirma orani
        self.onceki = None         # onceki analiz penceresinin konumu


class Calar:
    def __init__(self, sr: int = 48000):
        self.sr = sr
        self._kilit = threading.Lock()
        self._uyandir = threading.Event()
        self._dur = threading.Event()
        self._parcalar = {}          # ad -> (N, 2) float32
        self._adlar = []
        self._yollar = {}
        self.uzunluk = 0
        self.sarki_id = None
        self.yukleniyor = False
        self.yukleme_hatasi = None
        self.dalga = []
        self.parca_seviye = {}
        self.ayar = {"parcalar": {}, "hiz": 1.0, "ton": 0, "ana": 0.8,
                     "dongu": {"acik": False, "a": 0.0, "b": 0.0}}
        self.caliyor = False
        self._imlec = 0.0            # uretim imleci (sarki ornegi)
        self._nesil = 0              # her temizlemede artar
        self._kuyruk = deque()       # (ses (m,2), konumlar (m,))
        self._kuyruk_ornek = 0
        self._son_uretildi = False
        self.calan_konum = 0.0       # su an duyulan sarki ornegi
        self.eksik_blok = 0
        self.durak = None            # bekleme modu: sarki bu ana (sn) gelince durup bekler
        self.beklemede = False
        self.yuklendi = None         # sarki yuklenince cagrilir: yuklendi(sarki_id)
        self._bekleyen_parca_ayar = {}
        self._akista = False
        self._g_onceki = None
        self._yukleme_no = 0         # her yuklemede artar: gec biten eski yukleme sonucu atilir
        self._oynatma = {}           # yuklenmekte olan sarkinin kayitli ayarlari
        self._kuyruk_eki = None      # _tazele'de atilan eski sesin basi: yeni sese yumusak gecis icin
        self._giris = False          # yeni konumdan basladi: kisa yumusak giris
        self._kaynak = ({}, [], 0)   # uretici is parcaciginin kullandigi (parcalar, adlar, uzunluk)
        self._is = threading.Thread(target=self._uretici, daemon=True)
        self._is.start()

    # ================= yukleme =================
    def yukle(self, sarki_id, yollar: dict, oynatma: dict = None):
        """yollar: parca adi -> dosya yolu. Arka planda yukler."""
        with self._kilit:
            self._bosalt()                    # eski sarkinin bellegi de burada birakilir
            self._yukleme_no += 1
            no, sr = self._yukleme_no, self.sr
            self.yukleniyor = True
            self.sarki_id = sarki_id
            self._yollar = dict(yollar)
            self._oynatma = dict(oynatma or {})
        threading.Thread(target=self._yukle_is, args=(no, sarki_id, sr, dict(yollar), dict(oynatma or {})),
                         daemon=True).start()

    def _bosalt(self):
        """(kilit icinde cagir)"""
        self.caliyor = False
        self.beklemede = False
        self._temizle()
        self._parcalar, self._adlar, self._yollar = {}, [], {}
        self.uzunluk, self.dalga, self.parca_seviye = 0, [], {}
        self._imlec = self.calan_konum = 0.0
        self._g_onceki = None
        self.yukleme_hatasi = None

    def kapat_sarki(self):
        """Acik sarkiyi birakir (ornek: sarki silindi)."""
        with self._kilit:
            self._yukleme_no += 1
            self._bosalt()
            self.yukleniyor = False
            self.sarki_id = None

    def _yukle_is(self, no, sarki_id, sr, yollar, oynatma):
        try:
            parcalar = {}
            for ad in sorted(yollar, key=lambda a: PARCA_SIRASI.index(a) if a in PARCA_SIRASI else 99):
                if no != self._yukleme_no:
                    return
                veri, _ = ses_oku(yollar[ad], sr)
                parcalar[ad] = veri
            n = max(len(v) for v in parcalar.values())
            for ad, v in parcalar.items():
                if len(v) < n:
                    parcalar[ad] = np.vstack([v, np.zeros((n - len(v), 2), np.float32)])
            karisim = sum(parcalar.values())
            dalga = self._dalga_hesapla(karisim)
            seviye = {ad: float(20 * np.log10(np.sqrt(np.mean(v[::16] ** 2)) + 1e-9))
                      for ad, v in parcalar.items()}
            del karisim
            with self._kilit:
                if no != self._yukleme_no:
                    return  # bu arada baska sarki acildi ya da ornek hizi degisti
                self._parcalar = parcalar
                self._adlar = list(parcalar)
                self._bekleyen_parca_ayar = dict(oynatma.get("parcalar") or {})
                self.uzunluk = n
                self.dalga = dalga
                self.parca_seviye = seviye
                p = {ad: {"ses": 1.0, "sessiz": False, "solo": False} for ad in parcalar}
                for ad, d in (oynatma.get("parcalar") or {}).items():
                    if ad in p:
                        p[ad].update(d)
                self.ayar = {"parcalar": p, "hiz": float(oynatma.get("hiz", 1.0)), "ton": int(oynatma.get("ton", 0)),
                             "ana": float(oynatma.get("ana", 0.8)),
                             "dongu": {"acik": False, "a": 0.0, "b": 0.0, **(oynatma.get("dongu") or {})}}
                self._imlec = 0.0
                self.calan_konum = 0.0
                self._g_onceki = None
                self._temizle()
                self.yukleniyor = False
            log.info("Sarki yuklendi: %s (%d parca, %.1f sn)", sarki_id, len(parcalar), n / sr)
            if self.yuklendi:
                self.yuklendi(sarki_id)
        except Exception as e:
            log.exception("Sarki yuklenemedi")
            with self._kilit:
                if no != self._yukleme_no:
                    return
                self.yukleniyor = False
                self.yukleme_hatasi = str(e)

    def _dalga_hesapla(self, x, kutu=1600):
        mono = np.abs(x).max(axis=1)
        if len(mono) < kutu:
            return mono.tolist()
        kes = len(mono) // kutu * kutu
        return np.round(mono[:kes].reshape(kutu, -1).max(axis=1), 3).tolist()

    def ek_parca(self, ad: str, veri, sarki_id=None):
        """Yuklu sarkiya sonradan bir parca ekler/degistirir (ornek: tab sesi).
        veri: (N, 2) ya da None (parcayi kaldir)."""
        with self._kilit:
            if not self._parcalar or self.yukleniyor or (sarki_id is not None and sarki_id != self.sarki_id):
                return False
            if veri is None:
                if ad in self._parcalar:
                    self._adlar = [a for a in self._adlar if a != ad]
                    self._parcalar = {k: v for k, v in self._parcalar.items() if k != ad}
                    self._g_onceki = None
                    self._tazele()
                return True
            v = np.zeros((self.uzunluk, 2), np.float32)
            n = min(self.uzunluk, len(veri))
            v[:n] = veri[:n]
            self._parcalar = {**self._parcalar, ad: v}     # kopya: uretici o an eskisini okuyor olabilir
            if ad not in self._adlar:
                self._adlar = self._adlar + [ad]
                self._g_onceki = None
            if ad not in self.ayar["parcalar"]:
                self.ayar["parcalar"][ad] = {"ses": 0.8, "sessiz": True, "solo": False,
                                             **self._bekleyen_parca_ayar.get(ad, {})}
            self._tazele()
            return True

    def sr_ayarla(self, sr):
        """Ses karti farkli ornek hiziyla acildiysa sarkiyi ona gore yeniden yukle."""
        if int(sr) == self.sr:
            return
        self.sr = int(sr)
        if self._yollar and self.sarki_id:
            oynatma = self._oynatma if self.yukleniyor else dict(self.ayar)
            self.yukle(self.sarki_id, self._yollar, oynatma)

    # ================= komutlar =================
    def _temizle(self):
        """Kuyrugu bosaltir; uretim duyulan yerden devam eder. (kilit icinde cagir)"""
        if self._kuyruk:
            self._imlec = self.calan_konum
        self._kuyruk.clear()
        self._kuyruk_ornek = 0
        self._kuyruk_eki = None
        self._giris = True
        self._son_uretildi = False
        self._akista = False  # baslangic boslugu kopma sayilmaz
        self._nesil += 1
        self._uyandir.set()

    def _tazele(self):
        """Konum degismeden ayar degisince: calmak uzere olan ilk ~10 ms'yi koru,
        gerisini yeni ayarla uret. Boylece kesinti/tik olmaz. (kilit icinde cagir)"""
        koru = KORU_ORNEK
        yeni, toplam, ek, ek_n = deque(), 0, [], 0
        for ses, konumlar in self._kuyruk:
            k = min(len(ses), koru - toplam)
            if k > 0:
                yeni.append((ses[:k], konumlar[:k]))
                toplam += k
            if k < len(ses) and ek_n < GECIS:
                ek.append(ses[max(k, 0):max(k, 0) + GECIS - ek_n])
                ek_n += len(ek[-1])
            if toplam >= koru and ek_n >= GECIS:
                break
        if ek:
            self._kuyruk_eki = np.vstack(ek)
        elif not self._kuyruk:
            self._kuyruk_eki = None
        if yeni:
            son = yeni[-1][1]
            adim = (son[-1] - son[-2]) if len(son) > 1 else self.ayar["hiz"]
            if adim <= 0:  # dongu basina donus noktasi
                adim = self.ayar["hiz"]
            self._imlec = float(son[-1] + adim)
        self._kuyruk = yeni
        self._kuyruk_ornek = toplam
        self._son_uretildi = False
        self._nesil += 1
        self._uyandir.set()

    def oynat(self, acik: bool = None):
        with self._kilit:
            if not self._parcalar or self.yukleniyor:
                return
            acik = (not self.caliyor) if acik is None else bool(acik)
            if acik and self.calan_konum >= self.uzunluk - 1:
                self.calan_konum = self._imlec = 0.0
            self.caliyor = acik
            self._temizle()

    def git(self, saniye: float):
        with self._kilit:
            k = float(np.clip(saniye * self.sr, 0, max(0, self.uzunluk - 1)))
            self._kuyruk.clear()
            self.calan_konum = self._imlec = k
            self._temizle()

    def ayarla(self, yeni: dict):
        """hiz, ton (yarim ses), ana, dongu {acik,a,b}, parcalar {ad: {ses, sessiz, solo}}"""
        with self._kilit:
            a = self.ayar
            if "hiz" in yeni:
                a["hiz"] = float(np.clip(float(yeni["hiz"]), 0.25, 1.5))
            if "ton" in yeni:
                a["ton"] = int(np.clip(int(yeni["ton"]), -7, 7))
            if "ana" in yeni:
                a["ana"] = float(np.clip(float(yeni["ana"]), 0.0, 1.5))
            if "dongu" in yeni:
                d = {**a["dongu"], **yeni["dongu"]}
                d["a"], d["b"] = sorted((max(0.0, float(d["a"])), max(0.0, float(d["b"]))))
                d["acik"] = bool(d["acik"]) and d["b"] - d["a"] >= 0.2
                a["dongu"] = d
            for ad, d in (yeni.get("parcalar") or {}).items():
                if ad in a["parcalar"]:
                    a["parcalar"][ad].update({k: (bool(v) if k != "ses" else float(v)) for k, v in d.items()})
            self._tazele()

    # ================= ses karti tarafi =================
    def oku(self, n: int) -> np.ndarray:
        """Ses karti geri cagrisindan cagrilir. (n, 2) dondurur."""
        cikis = np.zeros((n, 2), dtype=np.float32)
        if not self.caliyor:
            return cikis
        with self._kilit:
            i = 0
            bekle = False
            ds = self.durak * self.sr if self.durak is not None else None
            while i < n and self._kuyruk:
                ses, konumlar = self._kuyruk[0]
                k = min(n - i, len(ses))
                if ds is not None and self.calan_konum < ds:
                    ileri = np.nonzero(konumlar[:k] >= ds)[0]
                    if len(ileri):                      # durak bu parcanin icinde: oraya kadar cal, dur
                        k = int(ileri[0])
                        bekle = True
                        if k == 0:
                            break
                cikis[i:i + k] = ses[:k]
                self.calan_konum = float(konumlar[k - 1])
                if k == len(ses):
                    self._kuyruk.popleft()
                else:
                    self._kuyruk[0] = (ses[k:], konumlar[k:])
                i += k
                self._kuyruk_ornek -= k
                if bekle:
                    break
            if bekle:
                if not self.beklemede and i > 0:        # tik sesi olmasin: yumusak dur
                    m = min(i, 96)
                    cikis[i - m:i] *= np.linspace(1, 0, m, dtype=np.float32)[:, None]
                self.beklemede = True
            elif self.beklemede:
                self.beklemede = False
                m = min(i, 96)
                if m:
                    cikis[:m] *= np.linspace(0, 1, m, dtype=np.float32)[:, None]
            if bekle:
                pass
            elif i < n:
                if self._son_uretildi and not self._kuyruk:
                    self.caliyor = False  # sarki bitti
                elif self._akista:
                    self.eksik_blok += 1  # gercek kopma
            else:
                self._akista = True
        self._uyandir.set()
        return cikis

    # ================= uretici =================
    def _kazanclar(self, ayar):
        p = ayar["parcalar"]
        solo_var = any(d["solo"] for d in p.values())
        g = []
        for ad in self._adlar:
            d = p[ad]
            etkin = d["solo"] if solo_var else not d["sessiz"]
            g.append(d["ses"] * ayar["ana"] if etkin else 0.0)
        return np.array(g, dtype=np.float32)

    def _karisim(self, bas: int, son: int, g, g_onceki=None) -> np.ndarray:
        """Parcalari kazanclarla karistirir. g_onceki verilirse kazanc bu
        parca boyunca eskiden yeniye yumusakca gecer (tik sesi olmasin)."""
        n = son - bas
        cikis = np.zeros((n, 2), dtype=np.float32)
        parcalar, adlar, uzunluk = self._kaynak
        b, s = max(bas, 0), min(son, uzunluk)
        if s <= b:
            return cikis
        rampa = None
        if g_onceki is not None and not np.array_equal(g_onceki, g):
            rampa = np.linspace(0.0, 1.0, s - b, dtype=np.float32)[:, None]
        for i, (gi, ad) in enumerate(zip(g, adlar)):
            if rampa is not None:
                g0 = g_onceki[i]
                if g0 == 0.0 and gi == 0.0:
                    continue
                cikis[b - bas:s - bas] += parcalar[ad][b:s] * (g0 + (gi - g0) * rampa)
            elif gi != 0.0:
                cikis[b - bas:s - bas] += parcalar[ad][b:s] * gi
        return cikis

    def _uretici(self):
        kollar = [_Kol(4096, 512, False), _Kol(1024, 256, True)]
        pv_nesil = -1
        while not self._dur.is_set():
            with self._kilit:
                hedef = ON_TAMPON_SN * self.sr
                gerek = (self.caliyor and self._parcalar and not self._son_uretildi
                         and self._kuyruk_ornek < hedef)
                if gerek:
                    nesil = self._nesil
                    imlec = self._imlec
                    ayar = {"hiz": self.ayar["hiz"], "ton": self.ayar["ton"], "dongu": dict(self.ayar["dongu"])}
                    g = self._kazanclar(self.ayar)
                    self._kaynak = (self._parcalar, self._adlar, self.uzunluk)
            if not gerek:
                self._uyandir.wait(0.02)
                self._uyandir.clear()
                continue
            if nesil != pv_nesil:
                for kol in kollar:
                    kol.onceki = None
                pv_nesil = nesil
            try:
                if abs(ayar["hiz"] - 1.0) < 1e-3 and not ayar["ton"]:
                    ses, konumlar, yeni_imlec, bitti = self._uret_duz(imlec, ayar, g)
                else:
                    ses, konumlar, yeni_imlec, bitti = self._uret_pv(imlec, ayar, g, kollar)
            except Exception:
                log.exception("Oynatici uretim hatasi")
                with self._kilit:
                    self.caliyor = False
                continue
            with self._kilit:
                if nesil != self._nesil:
                    continue  # bu arada konum/ayar degisti, sonucu at
                if len(ses):
                    ses = ses.astype(np.float32)
                    ek, self._kuyruk_eki = self._kuyruk_eki, None
                    if ek is not None:               # eski ayarla uretilmis sesten yumusak gecis
                        m = min(len(ek), len(ses))
                        r = np.linspace(0, 1, m, dtype=np.float32)[:, None]
                        ses[:m] = ses[:m] * r + ek[:m] * (1 - r)
                    elif self._giris:
                        m = min(GIRIS, len(ses))
                        ses[:m] *= np.linspace(0, 1, m, dtype=np.float32)[:, None]
                    self._giris = False
                    self._kuyruk.append((ses, konumlar))
                    self._kuyruk_ornek += len(ses)
                self._imlec = yeni_imlec
                self._son_uretildi = bitti

    def _dongu_sinir(self, ayar):
        d = ayar["dongu"]
        if d["acik"]:
            a, b = int(d["a"] * self.sr), int(min(d["b"] * self.sr, self._kaynak[2]))
            if b - a >= PARCA_BOYU:          # sarki sonunun disinda kalan bozuk dongu yok sayilir
                return a, b
        return None, self._kaynak[2]

    def _uret_duz(self, imlec, ayar, g):
        a, b = self._dongu_sinir(ayar)
        konum = int(imlec)
        if a is not None and not (a <= konum < b):
            konum = a if konum >= b or konum < a else konum
        sesler, konumlar = [], []
        kalan = PARCA_BOYU
        bitti = False
        while kalan > 0:
            if konum >= b:
                if a is None:
                    bitti = True
                    break
                konum = a
            n = min(kalan, b - konum)
            g0 = self._g_onceki if (self._g_onceki is not None and len(self._g_onceki) == len(g)) else None
            parca = self._karisim(konum, konum + n, g, g0)
            self._g_onceki = g
            if a is not None:
                if konum == a and a > 0:  # donus sonrasi yumusak giris
                    k = min(GECIS, n)
                    parca[:k] *= np.linspace(0, 1, k)[:, None]
                if konum + n == b:       # donus oncesi yumusak cikis
                    k = min(GECIS, n)
                    parca[-k:] *= np.linspace(1, 0, k)[:, None]
            sesler.append(parca)
            konumlar.append(np.arange(konum, konum + n, dtype=np.float64))
            konum += n
            kalan -= n
        if not sesler:
            return np.zeros((0, 2)), np.zeros(0), float(konum), True
        return np.vstack(sesler), np.concatenate(konumlar), float(konum), bitti

    def _pencere(self, k, n, oran, g):
        """Sarkinin k anindan (ornek) baslayan n orneklik analiz penceresi. oran != 1 ise ses o
        oranda hizli okunur (yeniden ornekleme): vokoder sureyi geri uzatinca yalnizca ton kayar."""
        if oran == 1.0:
            k = int(round(k))
            return self._karisim(k, k + n, g), k
        bas = int(np.floor(k)) - 1
        yer = (k - bas) + oran * np.arange(n)
        i = yer.astype(np.int64)
        f = (yer - i).astype(np.float32)[:, None]
        x = self._karisim(bas, bas + int(i[-1]) + 3, g)
        a, b, c, d = x[i - 1], x[i], x[i + 1], x[i + 2]          # 4 noktali kubik (Catmull-Rom)
        return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a))), k

    def _kol_uret(self, kol, konum, hiz, g):
        """Bir vokoder kolundan (tonlu parcalar / davul) PARCA_BOYU ornek uretir.

        konum: o an DUYULAN sarki ani. Analiz penceresi bundan `kayma` kadar once baslar: pencerenin
        ortasi ust uste toplamada yer degistirmez, kenarlari hizla orantili kayar."""
        pv, oran = kol.pv, kol.oran
        bas = konum - pv.n / 2.0 * (oran - hiz)
        if kol.onceki is None:
            # Ust uste binecek onceki pencereleri doldur. Yapilmazsa ~85 ms'lik bir yavas acilma
            # olur ve basilan ilk nota duyulmaz.
            pv.sifirla()
            for j in range(pv.n // pv.hs - 1, 0, -1):
                x, k = self._pencere(bas - j * pv.hs * hiz, pv.n, oran, g)
                pv.cerceve(x, 0 if kol.onceki is None else (k - kol.onceki) / oran)
                kol.onceki = k
        cikis = []
        for j in range(PARCA_BOYU // pv.hs):
            x, k = self._pencere(bas + j * pv.hs * hiz, pv.n, oran, g)
            cikis.append(pv.cerceve(x, (k - kol.onceki) / oran))
            kol.onceki = k
        return np.vstack(cikis)

    def _uret_pv(self, imlec, ayar, g, kollar):
        """Yavaslatma ve ton kaydirma. Davul ayri ve kisa pencereyle islenir (vuruslar keskin kalir),
        tonu da kaydirilmaz; digerleri uzun pencereyle (akorlar bulanmaz)."""
        hiz = ayar["hiz"]
        a, b = self._dongu_sinir(ayar)
        self._g_onceki = g
        davul = np.array([ad == "drums" for ad in self._kaynak[1]], dtype=bool)
        aktif = []
        for kol in kollar:
            kol.oran = 1.0 if kol.davul else 2.0 ** (ayar["ton"] / 12.0)
            gk = np.where(davul == kol.davul, g, 0.0).astype(np.float32)
            if gk.any():
                aktif.append((kol, gk))
        konum = imlec
        eski = None
        if a is not None and (konum >= b or konum < a):
            suren = [kol for kol, _ in aktif if kol.onceki is not None]
            if suren:
                eski = sum(kol.pv.kalan(GECIS) for kol in suren)     # dongu sonundan basina yumusak gecis
            for kol in kollar:
                kol.onceki = None
            konum = float(a)
        if a is None and konum >= self._kaynak[2]:
            return np.zeros((0, 2)), np.zeros(0), konum, True
        ses = np.zeros((PARCA_BOYU, 2))
        for kol, gk in aktif:
            ses += self._kol_uret(kol, konum, hiz, gk)
        if eski is not None:
            m = min(len(eski), len(ses))
            r = np.linspace(0, 1, m)[:, None]
            ses[:m] = ses[:m] * r + eski[:m] * (1 - r)
        return ses, konum + np.arange(PARCA_BOYU, dtype=np.float64) * hiz, konum + PARCA_BOYU * hiz, False

    # ================= durum =================
    def durum(self):
        with self._kilit:
            return {
                "sarki_id": self.sarki_id,
                "yukleniyor": self.yukleniyor,
                "hata": self.yukleme_hatasi,
                "hazir": bool(self._parcalar) and not self.yukleniyor,
                "caliyor": self.caliyor,
                "beklemede": self.beklemede,
                "konum": self.calan_konum / self.sr,
                "uzunluk": self.uzunluk / self.sr,
                "hiz": self.ayar["hiz"],
                "ton": self.ayar["ton"],
                "dongu": self.ayar["dongu"],
                "eksik": self.eksik_blok,
                "karisim": {ad: [bool(d["sessiz"]), bool(d["solo"])] for ad, d in self.ayar["parcalar"].items()
                            if ad in self._parcalar},
            }

    def bilgi(self):
        with self._kilit:
            return {
                "dalga": self.dalga,
                "parcalar": [{"ad": ad, "tr": PARCA_TR.get(ad, ad), "seviye_db": round(self.parca_seviye.get(ad, -90), 1),
                              **self.ayar["parcalar"][ad]} for ad in self._adlar],
                "ayar": self.ayar,
                "uzunluk": self.uzunluk / self.sr,
            }

    def kapat(self):
        self._dur.set()
        self._uyandir.set()
