"""Test icin sentetik gitar pasajlari (dogru cevaplariyla birlikte)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sentetik import gitar_notasi  # noqa: E402


def pasaj(olaylar, sr=22050, distorsiyon=0.0, tohum=0):
    """olaylar: [(zaman, sure, [midi,...])]. Donus: (ses, [(zaman, midi)])"""
    toplam = max(t + s for t, s, _ in olaylar) + 0.5
    x = np.zeros(int(toplam * sr))
    dogru = []
    for k, (t, s, midiler) in enumerate(olaylar):
        for j, m in enumerate(midiler):
            f = 440.0 * 2 ** ((m - 69) / 12)
            nota = gitar_notasi(f, s, sr, tohum=tohum + k * 7 + j)
            nota[-int(0.02 * sr):] *= np.linspace(1, 0, int(0.02 * sr))
            b = int((t + j * 0.004) * sr)          # akorlarda hafif tarama
            x[b:b + len(nota)] += nota * 0.5
            dogru.append((t + j * 0.004, m))
    if distorsiyon > 0:
        x = np.tanh(x * distorsiyon) * 0.5
    x += np.random.default_rng(tohum).normal(0, 0.001, len(x))
    return x.astype(np.float32), dogru


def riff():
    notalar = [40, 43, 45, 40, 47, 45, 43, 40, 52, 55, 57, 59, 64, 62, 59, 57]
    return [(0.3 + i * 0.25, 0.24, [m]) for i, m in enumerate(notalar)]


def power_akorlar():
    kokler = [40, 40, 43, 45, 45, 43, 40, 38 + 12]
    return [(0.3 + i * 0.5, 0.45, [k, k + 7, k + 12]) for i, k in enumerate(kokler)]


def acik_akorlar():
    em, g, d = [40, 47, 52, 55, 59, 64], [43, 47, 50, 55, 59, 67], [50, 57, 62, 66]
    return [(0.3 + i * 0.8, 0.75, a) for i, a in enumerate([em, g, d, em])]


def kokler(dogru):
    """Akor pasajlarinda her vurusun en kalin notasi (yedek motorun hedefi)."""
    sonuc, son_t = [], -9
    for t, m in sorted(dogru):
        if t - son_t > 0.05:
            sonuc.append((t, m))
            son_t = t
    return sonuc


def skor(bulunan, dogru, tolerans=0.07):
    """bulunan: [{"t","midi"}]. Donus: (kesinlik, duyarlilik, F1)"""
    kullanildi = [False] * len(bulunan)
    tp = 0
    for t, m in dogru:
        for i, b in enumerate(bulunan):
            if not kullanildi[i] and b["midi"] == m and abs(b["t"] - t) <= tolerans:
                kullanildi[i] = True
                tp += 1
                break
    p = tp / max(1, len(bulunan))
    r = tp / max(1, len(dogru))
    return p, r, 2 * p * r / max(1e-9, p + r)
