"""Test icin sentetik gitar sesi (Karplus-Strong tel modeli)."""
import numpy as np


def gitar_notasi(frekans, sure=1.0, sr=48000, parlaklik=0.5, tohum=0, pozisyon=0.2):
    rng = np.random.default_rng(tohum)
    N = int(sr / frekans)
    kesir = sr / frekans - N
    tampon = rng.uniform(-1, 1, N)
    # Pena pozisyonu etkisi (comb filtre) -> gercekci harmonik dagilimi
    k = max(1, int(N * pozisyon))
    tampon = tampon - np.roll(tampon, k)
    cikis = np.zeros(int(sure * sr))
    s = 0.5 + 0.49 * parlaklik
    onceki = 0.0
    idx = 0
    # Kesirli gecikme icin all-pass
    C = (1 - kesir) / (1 + kesir)
    ap_x = ap_y = 0.0
    for i in range(len(cikis)):
        v = tampon[idx]
        yeni = s * v + (1 - s) * onceki
        onceki = v
        # all-pass ile ince akort
        ap_out = C * yeni + ap_x - C * ap_y
        ap_x, ap_y = yeni, ap_out
        tampon[idx] = ap_out * 0.996
        cikis[i] = v
        idx = (idx + 1) % N
    return cikis / (np.max(np.abs(cikis)) + 1e-9) * 0.5
