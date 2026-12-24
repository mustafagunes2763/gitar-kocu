"""Tek nota (monofonik) perde algilama.

YIN algoritmasi (de Cheveigne & Kawahara, 2002), FFT ile hizlandirilmis.
Temiz gitar sinyalinde 60 Hz (dusuk akortlu kalin tel) ile ~1400 Hz
(ince tel 24. perde) arasini kapsar.
"""
import numpy as np


class YinAlgilayici:
    def __init__(self, ornek_hizi: int, fmin: float = 60.0, fmax: float = 1400.0,
                 esik: float = 0.15, sessizlik_db: float = -55.0):
        self.sr = int(ornek_hizi)
        self.fmin = fmin
        self.fmax = fmax
        self.esik = esik
        self.sessizlik_db = sessizlik_db
        self.tau_min = max(2, int(self.sr / fmax))
        self.tau_max = int(np.ceil(self.sr / fmin)) + 2
        # En dusuk notanin en az ~2.5 periyodunu gorecek pencere (2'nin kuvveti)
        hedef = int(self.tau_max * 2.5)
        self.pencere = 1 << int(np.ceil(np.log2(hedef)))
        self.W = self.pencere - self.tau_max
        self.nfft = 1 << int(np.ceil(np.log2(self.pencere + self.W)))
        self._hann = None

    def algila(self, x: np.ndarray):
        """x: son `self.pencere` ornek. Donus: (frekans | None, netlik 0..1, rms_db)."""
        x = np.asarray(x, dtype=np.float64)
        if len(x) < self.pencere:
            return None, 0.0, -120.0
        x = x[-self.pencere:]
        x = x - x.mean()
        rms = float(np.sqrt(np.mean(x * x)) + 1e-12)
        rms_db = 20.0 * np.log10(rms)
        if rms_db < self.sessizlik_db:
            return None, 0.0, rms_db

        W = self.W
        tmax = self.tau_max
        # Capraz korelasyon: c[tau] = sum_j x[j] * x[j+tau], j = 0..W-1
        X = np.fft.rfft(x, self.nfft)
        Y = np.fft.rfft(x[:W], self.nfft)
        c = np.fft.irfft(X * np.conj(Y), self.nfft)[:tmax + 1]
        kare = np.concatenate(([0.0], np.cumsum(x * x)))
        e0 = kare[W] - kare[0]
        taus = np.arange(tmax + 1)
        e_tau = kare[taus + W] - kare[taus]
        d = e0 + e_tau - 2.0 * c
        d[0] = 0.0
        d = np.maximum(d, 0.0)

        # Birikimli ortalama ile normalize edilmis fark (CMND)
        cmnd = np.ones_like(d)
        toplam = np.cumsum(d[1:])
        toplam[toplam == 0] = 1e-12
        cmnd[1:] = d[1:] * np.arange(1, tmax + 1) / toplam

        aralik = cmnd[self.tau_min:tmax]
        adaylar = np.nonzero(aralik < self.esik)[0]
        if len(adaylar):
            tau = adaylar[0] + self.tau_min
            # Yerel minimuma kadar ilerle
            while tau + 1 < tmax and cmnd[tau + 1] < cmnd[tau]:
                tau += 1
        else:
            tau = int(np.argmin(aralik)) + self.tau_min
            if cmnd[tau] > 0.35:  # periyodik degil (gurultu, pena sesi vb.)
                return None, float(max(0.0, 1.0 - cmnd[tau])), rms_db

        # Parabolik interpolasyon ile kesirli tau
        if 1 <= tau < tmax:
            a, b, cc = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]
            payda = a - 2 * b + cc
            kayma = 0.5 * (a - cc) / payda if abs(payda) > 1e-12 else 0.0
            kayma = float(np.clip(kayma, -1.0, 1.0))
        else:
            kayma = 0.0
        tau_k = tau + kayma
        frekans = self.sr / tau_k
        netlik = float(np.clip(1.0 - cmnd[tau], 0.0, 1.0))
        if not (self.fmin * 0.9 <= frekans <= self.fmax * 1.1):
            return None, netlik, rms_db
        return float(frekans), netlik, rms_db
