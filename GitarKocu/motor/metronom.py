"""Ornek hassasiyetinde metronom (ses akisi icinde uretilir, kayma yapmaz)."""
import threading

import numpy as np


def _tik(sr, frekans, sure=0.03, ses=1.0):
    t = np.arange(int(sr * sure)) / sr
    zarf = np.exp(-t * 140.0)
    return (np.sin(2 * np.pi * frekans * t) * zarf * ses).astype(np.float64)


class Metronom:
    def __init__(self, sr):
        self.sr = sr
        self._kilit = threading.Lock()
        self.ayar = {"acik": False, "bpm": 90.0, "olcu": 4, "ses": 0.6, "vurgu": True}
        self._vurgulu = _tik(sr, 1600.0)
        self._normal = _tik(sr, 1000.0, ses=0.7)
        self._sayac = 0            # toplam islenen ornek
        self._sonraki = 0.0        # sonraki vurusun ornek konumu
        self._vurus_no = 0
        self._caliyor = []         # (dizi, konum) - bloklar arasina tasan tikler
        self.son_vurus = -1        # arayuz icin: son calan vurusun olcu ici sirasi
        self.son_vurus_ornek = 0

    def ayarla(self, yeni: dict):
        with self._kilit:
            acilis = (not self.ayar["acik"]) and bool(yeni.get("acik", False))
            for k, v in yeni.items():
                if k in self.ayar:
                    self.ayar[k] = type(self.ayar[k])(v)
            self.ayar["bpm"] = float(min(300.0, max(20.0, self.ayar["bpm"])))
            self.ayar["olcu"] = int(min(12, max(1, self.ayar["olcu"])))
            if acilis:
                self._sonraki = float(self._sayac)
                self._vurus_no = 0

    def uret(self, n: int) -> np.ndarray:
        cikis = np.zeros(n)
        with self._kilit:
            a = self.ayar
            yeni = []
            for dizi, konum in self._caliyor:
                k = min(n, len(dizi) - konum)
                cikis[:k] += dizi[konum:konum + k]
                if konum + k < len(dizi):
                    yeni.append((dizi, konum + k))
            if a["acik"]:
                aralik = self.sr * 60.0 / a["bpm"]
                while self._sonraki < self._sayac + n:
                    off = int(round(self._sonraki - self._sayac))
                    off = min(max(off, 0), n - 1)
                    olcu_ici = self._vurus_no % a["olcu"]
                    dizi = self._vurgulu if (olcu_ici == 0 and a["vurgu"]) else self._normal
                    k = min(n - off, len(dizi))
                    cikis[off:off + k] += dizi[:k]
                    if k < len(dizi):
                        yeni.append((dizi, k))
                    self.son_vurus = olcu_ici
                    self.son_vurus_ornek = self._sayac + off
                    self._vurus_no += 1
                    self._sonraki += aralik
            self._caliyor = yeni
            self._sayac += n
            return cikis * a["ses"]


class Sayim:
    """Sarki baslamadan once tempoda sayim tikleri (1-2-3-4)."""

    def __init__(self, sr, bpm, adet=4):
        bpm = float(min(240.0, max(40.0, bpm)))
        self.adet = int(max(1, adet))
        self.aralik = int(sr * 60.0 / bpm)
        self._iz = np.zeros(self.adet * self.aralik)
        for k in range(self.adet):
            tik = _tik(sr, 1600.0 if k == 0 else 1000.0, ses=0.8 if k == 0 else 0.6)
            m = min(len(tik), self.aralik)
            self._iz[k * self.aralik:k * self.aralik + m] += tik[:m]
        self._p = 0
        self.bitti = False

    @property
    def kalan(self):
        return max(0, self.adet - self._p // self.aralik)

    def uret(self, n):
        parca = self._iz[self._p:self._p + n]
        self._p += n
        if self._p >= len(self._iz):
            self.bitti = True
        return parca if len(parca) == n else np.concatenate([parca, np.zeros(n - len(parca))])
