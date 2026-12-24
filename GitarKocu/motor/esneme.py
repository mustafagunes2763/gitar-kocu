"""Ton bozmadan hiz degistirme: faz kilitli (identity phase locking) vokoder.

Laroche & Dolson (1999) yontemi. Akis halinde calisir: her cagrida bir analiz
penceresi alir, `hs` orneklik cikti verir. Stereo iki kanal ayni tepe
atamasiyla islenir, boylece stereo goruntu dagilmaz.
"""
import numpy as np


class FazVokoder:
    def __init__(self, n_fft: int = 4096, hs: int = 512, kanal: int = 2):
        self.n = n_fft
        self.hs = hs
        self.kanal = kanal
        self.pencere = np.hanning(n_fft + 1)[:-1].astype(np.float64)
        # Hann^2 ile hs adimli ust uste toplama kazanci
        toplam = np.zeros(n_fft)
        for k in range(0, n_fft, hs):
            toplam += np.roll(self.pencere ** 2, k)
        self.normal = 1.0 / float(np.mean(toplam))
        self.omega = 2 * np.pi * np.arange(n_fft // 2 + 1) / n_fft
        self.sifirla()

    def sifirla(self):
        self._onceki_faz = None
        self._sentez_faz = None
        self._tampon = np.zeros((self.n, self.kanal))

    def cerceve(self, x: np.ndarray, ha: int) -> np.ndarray:
        """x: (n_fft, kanal) analiz penceresi, ha: onceki pencereden bu yana adim.
        Donus: (hs, kanal) cikti."""
        X = np.fft.rfft(x * self.pencere[:, None], axis=0)
        mag = np.abs(X)
        faz = np.angle(X)
        if self._onceki_faz is None or ha <= 0:
            sentez = faz.copy()
        else:
            # Tepe noktalari (iki kanalin ortalama genligiyle ortak)
            m = mag.mean(axis=1)
            tepe = np.nonzero((m[1:-1] > m[:-2]) & (m[1:-1] >= m[2:]))[0] + 1
            if len(tepe) == 0:
                tepe = np.array([int(np.argmax(m))])
            sinir = (tepe[:-1] + tepe[1:]) // 2
            atama = tepe[np.searchsorted(sinir, np.arange(len(m)), side="right")]
            # Tepe noktalarinda anlik frekans -> yeni faz
            om = self.omega[tepe][:, None]
            dfi = faz[tepe] - self._onceki_faz[tepe] - om * ha
            dfi = (dfi + np.pi) % (2 * np.pi) - np.pi
            anlik = om + dfi / ha
            tepe_faz = self._sentez_faz[tepe] + anlik * self.hs
            tum = np.empty_like(faz)
            tum[tepe] = tepe_faz
            # Kilitleme: her bin, ait oldugu tepenin fazini kendi faz farkiyla izler
            sentez = tum[atama] + (faz - faz[atama])
        self._onceki_faz = faz
        self._sentez_faz = sentez
        y = np.fft.irfft(mag * np.exp(1j * sentez), self.n, axis=0)
        y *= self.pencere[:, None] * self.normal
        self._tampon += y
        cikis = self._tampon[:self.hs].copy()
        self._tampon = np.roll(self._tampon, -self.hs, axis=0)
        self._tampon[-self.hs:] = 0.0
        return cikis

    def kalan(self, m):
        """Tampondaki, henuz cikmamis sesin ilk m ornegi (yumusak gecisler icin)."""
        return self._tampon[:m].copy()


def esnet(x: np.ndarray, hiz: float, n_fft: int = 4096, hs: int = 512) -> np.ndarray:
    """Test/yardimci: tum sinyali tek seferde esnetir. x: (N, kanal)"""
    pv = FazVokoder(n_fft, hs, x.shape[1])
    pad = np.vstack([np.zeros((n_fft, x.shape[1])), x, np.zeros((n_fft * 2, x.shape[1]))])
    cikti = []
    konum = 0.0
    onceki = None
    while int(round(konum)) + n_fft <= len(pad):
        k = int(round(konum))
        cikti.append(pv.cerceve(pad[k:k + n_fft], 0 if onceki is None else k - onceki))
        onceki = k
        konum += hs * hiz
    y = np.vstack(cikti)
    # Basa eklenen sessizlik + pencere gecikmesi kadar kirp
    bas = int(n_fft / hiz) - n_fft // 2 + hs
    return y[max(0, bas - hs): max(0, bas - hs) + int(len(x) / hiz)]
