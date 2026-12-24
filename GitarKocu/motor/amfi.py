"""Gitar amfisi: gurultu kapisi -> drive (4 kat ornekleme) -> ton -> kabin (IR) -> koro, delay, reverb.

Temiz sinyal algilamaya gider; bu efekt sadece kulakliktan duydugun ses icindir.
"""
import math
import threading

import numpy as np
from scipy.signal import sosfilt

from .efekt import AsiriOrnek, Delay, Kabin, Koro, Yanki, kabin_yukle


# ---- RBJ biquad tasarimlari (sos satiri dondurur) ----
def _norm(b0, b1, b2, a0, a1, a2):
    return [b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]


def alcak_geciren(f, sr, q=0.707):
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _norm((1 - c) / 2, 1 - c, (1 - c) / 2, 1 + al, -2 * c, 1 - al)


def yuksek_geciren(f, sr, q=0.707):
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _norm((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al)


def tepe(f, sr, db, q=0.9):
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _norm(1 + al * A, -2 * c, 1 - al * A, 1 + al / A, -2 * c, 1 - al / A)


def alcak_raf(f, sr, db):
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / sr
    c, s = math.cos(w), math.sin(w)
    al = s / 2 * math.sqrt(2)
    k = 2 * math.sqrt(A) * al
    return _norm(A * ((A + 1) - (A - 1) * c + k), 2 * A * ((A - 1) - (A + 1) * c),
                 A * ((A + 1) - (A - 1) * c - k), (A + 1) + (A - 1) * c + k,
                 -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - k)


def yuksek_raf(f, sr, db):
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / sr
    c, s = math.cos(w), math.sin(w)
    al = s / 2 * math.sqrt(2)
    k = 2 * math.sqrt(A) * al
    return _norm(A * ((A + 1) + (A - 1) * c + k), -2 * A * ((A - 1) + (A + 1) * c),
                 A * ((A + 1) + (A - 1) * c - k), (A + 1) - (A - 1) * c + k,
                 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - k)


class _Filtre:
    """Durumu (state) bloklar arasinda koruyan sos filtre."""

    def __init__(self, satirlar):
        self.sos = np.array(satirlar, dtype=np.float64)
        self.zi = np.zeros((len(satirlar), 2))

    def guncelle(self, satirlar):
        yeni = np.array(satirlar, dtype=np.float64)
        if yeni.shape != self.sos.shape:
            self.zi = np.zeros((len(satirlar), 2))
        self.sos = yeni

    def isle(self, x):
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y


MODLAR = {
    # on_kazanc_db: (min, max) -> "gain" dugmesi bu araligi tarar
    "temiz": {"on_kazanc": (0.0, 14.0), "hpf": 60.0, "orta_itki": 0.0},
    "crunch": {"on_kazanc": (12.0, 32.0), "hpf": 90.0, "orta_itki": 4.0},
    "distorsiyon": {"on_kazanc": (24.0, 48.0), "hpf": 110.0, "orta_itki": 6.0},
}

VARSAYILAN = {
    "acik": True, "mod": "distorsiyon", "gain": 0.6,
    "bas": 0.0, "orta": 0.0, "tiz": 0.0, "seviye": 0.7,
    "kapi_acik": True, "kapi_esik_db": -60.0,
    "kabin": "4x12", "koro": 0.0,
    "delay": 0.0, "delay_ms": 380.0, "delay_tekrar": 0.35,
    "yanki": 0.0, "yanki_tur": "oda",
}

# Hazir tonlar: listede olmayan degerler varsayilana doner
HAZIR_TONLAR = {
    "Temiz": {"mod": "temiz", "gain": 0.4, "kabin": "1x12", "tiz": 1.0, "yanki": 0.18},
    "Temiz, geniş (koro)": {"mod": "temiz", "gain": 0.35, "kabin": "1x12", "koro": 0.45, "yanki": 0.25, "yanki_tur": "plak"},
    "Blues": {"mod": "crunch", "gain": 0.25, "kabin": "1x12", "orta": 2.0, "yanki": 0.2, "yanki_tur": "plak"},
    "Klasik rock": {"mod": "crunch", "gain": 0.6, "kabin": "2x12", "orta": 2.0, "tiz": 1.0, "yanki": 0.12},
    "Punk rock": {"mod": "crunch", "gain": 0.9, "kabin": "4x12", "bas": 1.0, "orta": 1.0, "tiz": 2.0, "yanki": 0.05},
    "Metal": {"mod": "distorsiyon", "gain": 0.7, "kabin": "4x12", "bas": 3.0, "orta": -3.0, "tiz": 2.0, "kapi_esik_db": -52.0},
    "Solo": {"mod": "distorsiyon", "gain": 0.6, "kabin": "4x12", "orta": 4.0, "delay": 0.28, "delay_ms": 380.0,
             "delay_tekrar": 0.35, "yanki": 0.22, "yanki_tur": "salon"},
}


class Amfi:
    def __init__(self, sr, kabin_klasoru=None):
        self.sr = sr
        self.kabin_klasoru = kabin_klasoru
        self._kilit = threading.Lock()
        self.ayar = dict(VARSAYILAN)
        self._kapi_kazanc = 0.0
        self._kapi_bekle = 0
        self._zarf = 0.0
        self._ust = AsiriOrnek()
        self._koro, self._delay = Koro(sr), Delay(sr)
        self._yanki = None
        self._yanki_tur = None
        self._kabin, self._kabin_ad = None, None
        self._hazirla(self.ayar)
        self._kur()

    def ayarla(self, yeni: dict):
        a = dict(self.ayar)
        for k, v in yeni.items():
            if k in a:
                a[k] = type(VARSAYILAN[k])(v)
        self._hazirla(a)                     # agir hazirlik kilit disinda: ses kesilmesin
        with self._kilit:
            self.ayar = a
            self._kur()

    def _hazirla(self, a):
        if a["kabin"] != self._kabin_ad:
            try:
                h = kabin_yukle(a["kabin"], self.sr, self.kabin_klasoru)
            except Exception:                # dosya silinmis / bozuk
                a["kabin"] = "4x12"
                h = kabin_yukle("4x12", self.sr)
            yeni = Kabin(h) if h is not None else None
            with self._kilit:
                self._kabin, self._kabin_ad = yeni, a["kabin"]
        if a["yanki"] > 0 and a["yanki_tur"] != self._yanki_tur:
            y = Yanki(self.sr, a["yanki_tur"])
            with self._kilit:
                self._yanki, self._yanki_tur = y, a["yanki_tur"]

    def _kur(self):
        sr = self.sr
        m = MODLAR.get(self.ayar["mod"], MODLAR["temiz"])
        a = self.ayar
        lo, hi = m["on_kazanc"]
        self._on_kazanc = 10 ** ((lo + (hi - lo) * a["gain"]) / 20)
        self._mod = a["mod"]
        on = [yuksek_geciren(m["hpf"], sr), alcak_geciren(7500.0, sr)]
        if m["orta_itki"]:
            on.append(tepe(800.0, sr, m["orta_itki"], 0.7))
        ton = [yuksek_geciren(30.0, sr), alcak_raf(120.0, sr, a["bas"]), tepe(700.0, sr, a["orta"], 0.8),
               yuksek_raf(3000.0, sr, a["tiz"])]
        if not hasattr(self, "_f_on"):
            self._f_on, self._f_ton = _Filtre(on), _Filtre(ton)
        else:
            self._f_on.guncelle(on)
            self._f_ton.guncelle(ton)
        # Mod degisince ses siddeti sicramasin
        self._telafi = {"temiz": 1.0, "crunch": 0.42, "distorsiyon": 0.30}.get(a["mod"], 1.0)

    def _kapi(self, x):
        """Gurultu kapisi: sessizken hiss/vizildamayi keser."""
        a = self.ayar
        if not a["kapi_acik"]:
            return x
        tepe_d = float(np.max(np.abs(x))) if len(x) else 0.0
        # Zarf: hizli atak, yavas birakma
        self._zarf = max(tepe_d, self._zarf * 0.85)
        esik = 10 ** (a["kapi_esik_db"] / 20)
        if self._zarf > esik:
            hedef = 1.0
            self._kapi_bekle = int(0.08 * self.sr)
        elif self._kapi_bekle > 0:
            hedef = 1.0
            self._kapi_bekle -= len(x)
        else:
            hedef = 0.0
        rampa = np.linspace(self._kapi_kazanc, hedef, len(x), endpoint=False)
        self._kapi_kazanc = hedef
        return x * rampa

    def _govde(self, x):
        """Kapi, on kat, bozulma, ton, kabin (mono). (kilit icinde cagir)"""
        a = self.ayar
        y = self._f_on.isle(self._kapi(x)) * self._on_kazanc
        if self._mod == "temiz":
            y = self._ust.isle(y, lambda u: np.tanh(u * 0.8) / 0.8)
        elif self._mod == "crunch":
            y = self._ust.isle(y, lambda u: np.tanh(u + 0.15) - math.tanh(0.15))
        else:
            # Asimetrik iki kademeli kirpma: daha "tupsu" ve dolgun
            y = self._ust.isle(y, lambda u: np.tanh(2.0 * (np.tanh(u + 0.2) - math.tanh(0.2))))
        y = self._f_ton.isle(y)
        if self._kabin is not None:
            y = self._kabin.isle(y)
        return y * self._telafi * a["seviye"]

    def isle(self, x: np.ndarray) -> np.ndarray:
        """Efektsiz mono cikis."""
        with self._kilit:
            x = x.astype(np.float64)
            return self._govde(x) if self.ayar["acik"] else x * self.ayar["seviye"]

    def isle_stereo(self, x: np.ndarray) -> np.ndarray:
        """Amfi + koro + delay + reverb. Donus: (n, 2)"""
        with self._kilit:
            a = self.ayar
            x = x.astype(np.float64)
            if not a["acik"]:
                return np.repeat((x * a["seviye"])[:, None], 2, axis=1)
            y = self._govde(x)
            cikis = np.repeat(y[:, None], 2, axis=1)
            if a["koro"] > 0:
                cikis = cikis * (1 - 0.35 * a["koro"]) + self._koro.isle(y) * a["koro"]
            islak = y
            if a["delay"] > 0:
                d = self._delay.isle(y, min(1200.0, max(40.0, a["delay_ms"])), min(0.85, a["delay_tekrar"]))
                cikis += (d * a["delay"])[:, None]
                islak = y + d * a["delay"]
            if a["yanki"] > 0 and self._yanki is not None:
                cikis += self._yanki.isle(islak) * a["yanki"] * 0.9
            return cikis
