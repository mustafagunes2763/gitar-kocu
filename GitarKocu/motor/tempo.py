"""Tempo ve vurus (beat) bulma. Ellis (2007) dinamik programlama yontemi."""
import numpy as np

from .transkripsiyon import HOP, SR, _stft_gen

FPS = SR / HOP


def vurus_zarfi(x: np.ndarray) -> np.ndarray:
    """22050 Hz mono sesten vurus gucu zarfi (kare basina bir deger)."""
    X = _stft_gen(x, 1024, 1024)
    L = np.log1p(X * 50.0)
    fark = np.maximum(0.0, L[1:] - L[:-1])
    n = int(0.4 * FPS) | 1
    zarf = np.zeros(len(L))
    # Bantlari ayri ayri normalize et: bas davul (kick) trampetin golgesinde kalmasin
    for lo, hi in ((1, 10), (10, 37), (37, 149), (149, 513)):
        aki = np.concatenate([[0.0], fark[:, lo:hi].sum(axis=1)])
        yerel = np.convolve(aki, np.ones(n) / n, mode="same")
        b = np.maximum(0.0, aki - yerel)
        zarf += b / (b.std() + 1e-9)
    return zarf / (zarf.std() + 1e-9)


def tempo_bul(zarf: np.ndarray, bpm_alt=55.0, bpm_ust=220.0, merkez=115.0) -> float:
    """Zarfin otokorelasyonundan periyot (kare cinsinden, kesirli)."""
    n = len(zarf)
    f = np.fft.rfft(zarf - zarf.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac /= ac[0] + 1e-9
    lag_alt = int(np.floor(60.0 / bpm_ust * FPS))
    lag_ust = min(int(np.ceil(60.0 / bpm_alt * FPS)), n // 3)
    if lag_ust <= lag_alt + 2:
        return 60.0 / merkez * FPS
    laglar = np.arange(lag_alt, lag_ust + 1)
    bpm = 60.0 * FPS / laglar
    onsel = np.exp(-0.5 * (np.log2(bpm / merkez) / 0.75) ** 2)
    skor = ac[laglar] * onsel
    i = int(np.argmax(skor))
    # Rock/pop'ta trampet 2 ve 4'te vurur: iki vurusluk periyot daha guclu cikabilir.
    # Tempo cok yavas bulunduysa ve yari periyot da belirginse onu sec.
    yari = int(round(laglar[i] / 2))
    if 60.0 * FPS / laglar[i] < 85.0 and yari >= lag_alt:
        y_idx = yari - lag_alt
        cevre = slice(max(0, y_idx - 2), min(len(laglar), y_idx + 3))
        j = cevre.start + int(np.argmax(ac[laglar[cevre]]))
        if ac[laglar[j]] >= 0.5 * ac[laglar[i]]:
            i = j
    lag = float(laglar[i])
    if 0 < i < len(laglar) - 1:  # parabolik ince ayar (otokorelasyonun kendisinde)
        a, b, c = ac[laglar[i] - 1], ac[laglar[i]], ac[laglar[i] + 1]
        payda = a - 2 * b + c
        if abs(payda) > 1e-12:
            lag += float(np.clip(0.5 * (a - c) / payda, -0.5, 0.5))
    return lag


def vuruslari_izle(zarf: np.ndarray, periyot: float, sikilik: float = 100.0) -> np.ndarray:
    """Dinamik programlama ile vurus kareleri."""
    n = len(zarf)
    sigma = max(1.0, periyot / 32.0)
    k = np.arange(-int(3 * sigma), int(3 * sigma) + 1)
    cekirdek = np.exp(-0.5 * (k / sigma) ** 2)
    yerel = np.convolve(zarf, cekirdek / cekirdek.sum(), mode="same")
    pencere = np.arange(-int(round(2 * periyot)), -int(round(periyot / 2)) + 1)
    gecis = -sikilik * np.log(-pencere / periyot) ** 2
    toplam = np.zeros(n)
    geri = np.full(n, -1, dtype=int)
    ilk = True
    esik = 0.01 * yerel.max()
    for i in range(n):
        idx = i + pencere
        gecerli = idx >= 0
        if gecerli.any():
            aday = toplam[idx[gecerli]] + gecis[gecerli]
            j = int(np.argmax(aday))
            en_iyi = aday[j]
            toplam[i] = yerel[i] + en_iyi
            if ilk and yerel[i] < esik:
                geri[i] = -1
            else:
                geri[i] = idx[gecerli][j]
                ilk = False
        else:
            toplam[i] = yerel[i]
    # Son vurus: sondaki yeterince guclu yerel tepe
    tepe = np.nonzero((toplam[1:-1] > toplam[:-2]) & (toplam[1:-1] >= toplam[2:]))[0] + 1
    if len(tepe) == 0:
        return np.array([], dtype=int)
    esik2 = 0.5 * np.median(toplam[tepe])
    guclu = tepe[toplam[tepe] > esik2]
    i = int(guclu[-1]) if len(guclu) else int(tepe[-1])
    vurus = [i]
    while geri[i] >= 0:
        i = int(geri[i])
        vurus.append(i)
    return np.array(vurus[::-1], dtype=int)


def vurus_bul(x: np.ndarray, sure: float = None) -> dict:
    """x: 22050 Hz mono. Donus: {"bpm", "vuruslar": [sn, ...]} (tum sarkiyi kaplar)."""
    sure = sure if sure is not None else len(x) / SR
    zarf = vurus_zarfi(x)
    if len(zarf) < FPS * 4 or zarf.max() <= 0:
        return {"bpm": 120.0, "vuruslar": _izgara(0.0, 0.5, sure), "guven": 0.0}
    periyot = tempo_bul(zarf)
    kareler = vuruslari_izle(zarf, periyot)
    if len(kareler) < 4:
        p = periyot / FPS
        return {"bpm": round(60.0 / p, 2), "vuruslar": _izgara(0.0, p, sure), "guven": 0.0}
    t = kareler / FPS
    araliklar = np.diff(t)
    p = float(np.median(araliklar))
    # Bastaki ve sondaki sessiz kisimlari ayni tempoyla doldur
    bas_p = float(np.median(araliklar[:8]))
    son_p = float(np.median(araliklar[-8:]))
    one = []
    k = t[0] - bas_p
    while k > -bas_p * 0.5:
        one.append(max(0.0, k))
        k -= bas_p
    arkaya = []
    k = t[-1] + son_p
    while k < sure + son_p * 0.5:
        arkaya.append(k)
        k += son_p
    tum = np.concatenate([one[::-1], t, arkaya])
    tum = tum[np.concatenate([[True], np.diff(tum) > p * 0.3])]
    duzen = float(np.clip(1.0 - np.std(araliklar) / p * 4.0, 0.0, 1.0))
    return {"bpm": round(60.0 / p, 2), "vuruslar": [round(float(v), 4) for v in tum], "guven": round(duzen, 2)}


def _izgara(bas, periyot, sure):
    return [round(float(v), 4) for v in np.arange(bas, sure + periyot, periyot)]
