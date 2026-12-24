"""Sarkinin tonunu (anahtarini), gitarin akordunu ve genel frekans kaymasini bulur."""
import numpy as np

from .notalar import NOTA_EN, NOTA_TR

SR = 22050
# Krumhansl-Kessler anahtar profilleri (C major / C minor)
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def frekans_kaymasi(x, sr=SR, azami_sn=90.0):
    """Sarki 440 Hz'e gore kac cent tiz/pes? Donus: (cent -50..50, guven 0..1).
    Spektrum tepelerinin en yakin yarim sese uzakliklarinin dairesel ortalamasi."""
    n = 8192
    if len(x) < n * 4:
        return 0.0, 0.0
    if len(x) > azami_sn * sr:                      # ortadan bir parca yeter
        b = int((len(x) - azami_sn * sr) / 2)
        x = x[b:b + int(azami_sn * sr)]
    pen = np.hanning(n)
    lo, hi = int(110 * n / sr), int(1400 * n / sr)
    toplam, agirlik = 0j, 0.0
    for b in range(0, len(x) - n, n // 2):
        S = np.abs(np.fft.rfft(x[b:b + n] * pen))
        ref = S[lo:hi].max()
        if ref < 1e-3:
            continue
        k = np.arange(lo, hi)
        t = k[(S[k] > S[k - 1]) & (S[k] >= S[k + 1]) & (S[k] > 0.1 * ref)]
        if not len(t):
            continue
        a, m, c = np.log(S[t - 1] + 1e-9), np.log(S[t] + 1e-9), np.log(S[t + 1] + 1e-9)
        f = (t + 0.5 * (a - c) / (a - 2 * m + c - 1e-12)) * sr / n
        midi = 69 + 12 * np.log2(f / 440.0)
        w = np.sqrt(S[t] / ref)
        toplam += (w * np.exp(2j * np.pi * midi)).sum()
        agirlik += w.sum()
    if agirlik <= 0:
        return 0.0, 0.0
    return float(np.angle(toplam) / (2 * np.pi) * 100.0), float(abs(toplam) / agirlik)


def _gruplar(notalar, pencere=0.035):
    g = []
    for n in sorted(notalar, key=lambda n: n["t"]):
        if g and n["t"] - g[-1][0]["t"] < pencere:
            g[-1].append(n)
        else:
            g.append([n])
    return g


def anahtar_bul(notalar):
    """Donus: {"kok": 0-11, "minor": bool, "ad": "La minör (Am)", "guven": 0..1} ya da None."""
    if len(notalar) < 12:
        return None
    w = np.zeros(12)
    for grup in _gruplar(notalar):
        pes = min(n["midi"] for n in grup)
        for n in grup:
            g = min(1.5, n.get("sure", 0.2)) * n.get("guven", 1.0)
            w[n["midi"] % 12] += g * (1.6 if n["midi"] == pes else 1.0)     # bas ses kok notayi tasir
    if w.sum() <= 0:
        return None
    puan = []
    for minor, profil in ((False, _MAJOR), (True, _MINOR)):
        for kok in range(12):
            r = float(np.corrcoef(w, np.roll(profil, kok))[0, 1])
            puan.append((r + 0.06 * float(w[kok] / w.max()), kok, minor))
    puan.sort(reverse=True)
    r, kok, minor = puan[0]
    return {"kok": int(kok), "minor": bool(minor), "ad": f"{NOTA_TR[kok]} {'minör' if minor else 'majör'} ({NOTA_EN[kok]}{'m' if minor else ''})",
            "guven": round(float(np.clip((r - puan[1][0]) * 8 + max(0.0, r - 0.5), 0, 1)), 2)}


def akort_tahmin(notalar):
    """Cikarilan notalarin en pesine bakarak akordu tahmin eder.
    Donus: {"akort": anahtar, "guven": 0..1, "en_pes": midi, "kaydir": standart/drop D ile calmak icin yarim ses}"""
    gruplar = _gruplar(notalar)
    if len(gruplar) < 12:
        return None
    say = {}
    for g in gruplar:
        p = min(g, key=lambda n: n["midi"])
        say[p["midi"]] = say.get(p["midi"], 0) + (1.0 if p.get("guven", 1.0) >= 0.35 else 0.4)
    esik = max(4.0, 0.012 * len(gruplar))
    pesler = [m for m in sorted(say) if say[m] >= esik]
    if not pesler:
        return None
    m = pesler[0]
    destek = min(1.0, say[m] / (3.0 * esik))
    if m >= 40:
        return {"akort": "standart", "guven": round(0.55 + 0.4 * destek if m == 40 else 0.5, 2), "en_pes": m, "kaydir": 0}
    if m == 39:
        return {"akort": "yarim_asagi", "guven": round(0.45 + 0.4 * destek, 2), "en_pes": m, "kaydir": 1}
    if m == 38:
        # Drop D: kalin telde Re, ama 5. tel La (45) bos. Bir ton asagi: kalin tel Re, 5. tel Sol (43).
        beslik = sum(1 for g in gruplar if {38, 45} <= {n["midi"] for n in g})
        d = say.get(45, 0) + beslik >= say.get(43, 0)
        return {"akort": "drop_d" if d else "bir_ton_asagi", "guven": round(0.4 + 0.3 * destek, 2), "en_pes": m, "kaydir": 0 if d else 2}
    if m == 37:
        return {"akort": "drop_c_diyez", "guven": round(0.4 + 0.35 * destek, 2), "en_pes": m, "kaydir": 1}
    if m == 36:
        return {"akort": "drop_c", "guven": round(0.4 + 0.35 * destek, 2), "en_pes": m, "kaydir": 2}
    return {"akort": "drop_c", "guven": 0.2, "en_pes": m, "kaydir": 0}


def analiz(x22k, notalar):
    """Tek cagri: arayuzde gosterilecek ozet."""
    cent, guven = frekans_kaymasi(x22k)
    return {"anahtar": anahtar_bul(notalar), "akort": akort_tahmin(notalar),
            "cent": round(cent, 1), "cent_guven": round(guven, 2)}
