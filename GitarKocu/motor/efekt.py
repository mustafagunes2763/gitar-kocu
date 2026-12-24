"""Amfi icin yardimci ses isleme: hoparlor kabini (IR), asiri ornekleme, koro, delay, reverb.

Hepsi blok blok calisir, blok boyu degisebilir. Reverb disinda hicbiri gecikme eklemez.
"""
import math
import os

import numpy as np
from scipy.signal import cheby2, sosfilt

# ---------------------------------------------------------------- hoparlor kabinleri
# (frekans Hz, kazanc dB): mikrofonlanmis tipik kabinlerin genel frekans egrisi
KABINLER = {
    "4x12": ("4x12 kapalı kabin (rock, metal)", [(30, -30), (60, -9), (85, 0), (120, 2.5), (200, 1), (350, -2), (600, -3.5), (1000, -2),
             (1700, 1), (2500, 4), (3300, 4.5), (4200, 1), (5000, -8), (6200, -20), (8500, -36), (14000, -60)]),
    "2x12": ("2x12 açık kabin (crunch, punk)", [(30, -34), (70, -10), (110, 0), (180, 1.5), (300, 0), (600, -2), (1100, -1), (1800, 1.5),
             (2700, 4), (3800, 4), (4800, 0), (5800, -10), (7200, -22), (10000, -38), (14000, -56)]),
    "1x12": ("1x12 combo (temiz, blues)", [(30, -36), (80, -10), (120, 0), (220, 2), (450, 0), (900, -1.5), (1600, 0), (2600, 2.5),
             (3800, 3), (5000, 0.5), (6200, -8), (8000, -18), (11000, -32), (16000, -50)]),
    "yok": ("Kabin yok (ham)", None),
}
_onbellek = {}


def _en_kucuk_faz(db_hz, sr, n=8192, uzunluk=1024, tohum=0):
    """Genlik egrisinden en kucuk fazli durtu yaniti (kepstrum yontemi): gecikmesiz kabin."""
    f = np.fft.rfftfreq(n, 1 / sr)
    x, y = np.log2([p[0] for p in db_hz]), np.array([p[1] for p in db_hz], float)
    lf = np.log2(np.maximum(f, 20.0))
    db = np.interp(lf, x, y)
    # Gercek kabinlerdeki kucuk tarak girinti/cikintilari (hep ayni: sabit tohum)
    r = np.random.default_rng(tohum + 7)
    yer = np.linspace(math.log2(500), math.log2(6500), 26)
    db += np.interp(lf, yer, r.normal(0, 1.4, len(yer)), left=0, right=0)
    log_m = np.maximum(db, -90) * math.log(10) / 20
    c = np.fft.irfft(log_m, n)
    w = np.zeros(n)
    w[0] = w[n // 2] = 1
    w[1:n // 2] = 2
    h = np.fft.irfft(np.exp(np.fft.rfft(c * w)), n)[:uzunluk]
    h[-uzunluk // 4:] *= np.linspace(1, 0, uzunluk // 4)
    return h


def _ses_esitle(h, sr):
    """Kabin degisince ses siddeti sicramasin: 100-4000 Hz ortalama kazanci 0 dB yap."""
    H = np.abs(np.fft.rfft(h, 8192))
    f = np.fft.rfftfreq(8192, 1 / sr)
    m = (f > 100) & (f < 4000)
    return h / max(1e-9, float(np.sqrt(np.mean(H[m] ** 2))))


def kabin_yukle(ad, sr, klasor=None):
    """ad: KABINLER anahtari ya da "dosya:<ad>.wav". Donus: durtu yaniti ya da None (kabin yok)."""
    if ad == "yok":
        return None
    if ad.startswith("dosya:") and klasor:
        yol = os.path.join(klasor, os.path.basename(ad[6:]))
        anahtar = (ad, sr, os.path.getmtime(yol) if os.path.isfile(yol) else 0)
        if anahtar not in _onbellek:
            from .dosya import ses_oku
            x = ses_oku(yol, sr)[0].mean(axis=1).astype(float)
            tepe = int(np.argmax(np.abs(x)))
            h = x[max(0, tepe - 24):][:4096].copy()
            m = min(len(h), 512)
            h[-m:] *= np.linspace(1, 0, m)
            if not np.abs(h).max() > 0:
                raise ValueError("Kabin dosyası boş.")
            _onbellek[anahtar] = _ses_esitle(h, sr)
        return _onbellek[anahtar]
    if ad not in KABINLER:
        ad = "4x12"
    if (ad, sr) not in _onbellek:
        _onbellek[(ad, sr)] = _ses_esitle(_en_kucuk_faz(KABINLER[ad][1], sr, tohum=len(ad) + ord(ad[0])), sr)
    return _onbellek[(ad, sr)]


class Kabin:
    """Durtu yanitiyla gecikmesiz evrisim (overlap-save, tek FFT)."""

    def __init__(self, h):
        self.h = np.asarray(h, float)
        self.gecmis = np.zeros(len(self.h) - 1)
        self._H = {}

    def isle(self, x):
        n, L = len(x), len(self.h)
        N = 1 << int(math.ceil(math.log2(L - 1 + n)))
        if N not in self._H:
            self._H[N] = np.fft.rfft(self.h, N)
        tum = np.concatenate([self.gecmis, x])
        y = np.fft.irfft(np.fft.rfft(tum, N) * self._H[N], N)[L - 1:L - 1 + n]
        self.gecmis = tum[-(L - 1):]
        return y


class AsiriOrnek:
    """Bozulmayi 4 kat ornek hiziyla hesaplar: yuksek gain'de metalik katlanma (aliasing) olmaz."""

    def __init__(self, kat=4):
        self.kat = kat
        self.sos = cheby2(8, 60, 1.0 / kat * 1.05, output="sos")
        self.z1 = np.zeros((self.sos.shape[0], 2))
        self.z2 = np.zeros((self.sos.shape[0], 2))

    def isle(self, x, fn):
        u = np.zeros(len(x) * self.kat)
        u[::self.kat] = x * self.kat
        u, self.z1 = sosfilt(self.sos, u, zi=self.z1)
        y, self.z2 = sosfilt(self.sos, fn(u), zi=self.z2)
        return y[::self.kat]


class _Halka:
    """Gecikme hatti."""

    def __init__(self, n):
        self.v = np.zeros(n)
        self.p = 0

    def yaz(self, x):
        i = (self.p + np.arange(len(x))) % len(self.v)
        self.v[i] = x
        self.p = (self.p + len(x)) % len(self.v)

    def oku(self, gecikme, n):
        """Simdi yazilacak n ornekten `gecikme` ornek oncesi (gecikme >= n)."""
        return self.v[(self.p - gecikme + np.arange(n)) % len(self.v)]


class Koro:
    """Hafif perde oynatilmis kopya: temiz tona genislik."""

    def __init__(self, sr):
        self.sr, self.faz = sr, 0.0
        self.h = _Halka(int(0.05 * sr) + 4096)

    def isle(self, x):
        n = len(x)
        self.h.yaz(x)
        t = self.faz + np.arange(n) / self.sr
        self.faz = (self.faz + n / self.sr) % 1000.0
        cikis = []
        for k in (0.0, 0.5):                       # sol / sag ters fazda
            d = (0.011 + 0.0028 * np.sin(2 * np.pi * (0.7 * t + k))) * self.sr
            yer = self.h.p - n + np.arange(n) - d
            i = np.floor(yer).astype(int)
            f = yer - i
            L = len(self.h.v)
            cikis.append(self.h.v[i % L] * (1 - f) + self.h.v[(i + 1) % L] * f)
        return np.stack(cikis, 1)


class Delay:
    """Tekrarlari giderek koyulasan yanki."""

    def __init__(self, sr):
        self.sr = sr
        self.h = _Halka(int(1.3 * sr) + 4096)
        self.sos = cheby2(2, 24, 6500 / (sr / 2), output="sos")
        self.zi = np.zeros((self.sos.shape[0], 2))

    def isle(self, x, ms, tekrar):
        d = int(ms / 1000 * self.sr)
        cikis = np.zeros(len(x))
        i = 0
        while i < len(x):                          # gecikme bloktan kisaysa parca parca
            n = min(len(x) - i, d)
            y = self.h.oku(d, n)
            y, self.zi = sosfilt(self.sos, y, zi=self.zi)
            cikis[i:i + n] = y
            self.h.yaz(x[i:i + n] + tekrar * y)
            i += n
        return cikis


YANKILAR = {"oda": ("Oda", 0.45, 0.35), "plak": ("Plaka", 1.2, 0.75), "salon": ("Salon", 2.0, 0.55)}   # ad, sure sn, parlaklik


def _yanki_ir(tur, sr):
    if ("yanki", tur, sr) in _onbellek:
        return _onbellek[("yanki", tur, sr)]
    _, sure, parlak = YANKILAR.get(tur, YANKILAR["oda"])
    n = int(sure * 1.1 * sr)
    t = np.arange(n) / sr
    r = np.random.default_rng(3)
    h = np.zeros((n, 2))
    f = np.fft.rfftfreq(n, 1 / sr)
    for lo, hi, carpan in ((120, 700, 1.0), (700, 2500, 0.85), (2500, 7000, 0.35 + 0.5 * parlak)):    # tizler daha cabuk soner
        for k in (0, 1):
            S = np.fft.rfft(r.normal(0, 1, n))
            S[(f < lo) | (f >= hi)] = 0
            h[:, k] += np.fft.irfft(S, n) * 10 ** (-3 * t / (sure * carpan))
    m = int(0.004 * sr)
    h[:m] *= np.linspace(0, 1, m)[:, None]
    h /= np.sqrt((h ** 2).sum(axis=0, keepdims=True))
    _onbellek[("yanki", tur, sr)] = h
    return h


class Yanki:
    """Uzun durtu yanitli stereo reverb: bolmeli evrisim. ~21 ms on gecikmesi vardir (reverbde dogaldir)."""
    P = 1024

    def __init__(self, sr, tur="oda"):
        h = _yanki_ir(tur, sr)
        P = self.P
        K = int(math.ceil(len(h) / P))
        h = np.vstack([h, np.zeros((K * P - len(h), 2))]).reshape(K, P, 2)
        self.H = np.fft.rfft(h, 2 * P, axis=1)                    # (K, P+1, 2)
        self.X = np.zeros((K, P + 1), complex)
        self.i = 0
        self.giris = np.zeros(0)
        self.onceki = np.zeros(P)
        self.cikis = np.zeros((P, 2))

    def isle(self, x):
        P = self.P
        self.giris = np.concatenate([self.giris, x])
        while len(self.giris) >= P:
            blok, self.giris = self.giris[:P], self.giris[P:]
            K = len(self.X)
            self.i = (self.i - 1) % K
            self.X[self.i] = np.fft.rfft(np.concatenate([self.onceki, blok]))
            self.onceki = blok
            X = np.concatenate([self.X[self.i:], self.X[:self.i]])
            Y = np.einsum("kf,kfc->fc", X, self.H)
            self.cikis = np.vstack([self.cikis, np.fft.irfft(Y, 2 * P, axis=0)[P:]])
        y, self.cikis = self.cikis[:len(x)], self.cikis[len(x):]
        return y
