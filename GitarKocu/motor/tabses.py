"""Tab notalarini seslendirir: cikarilan notalarin dogru olup olmadigini kulakla
kontrol etmek icin. Basit toplamsal sentez (tel benzeri sonumlenen harmonikler)."""
import numpy as np


def tab_sesi(notalar: list, sr: int, uzunluk: int) -> np.ndarray:
    """Donus: (uzunluk, 2) float32."""
    cikis = np.zeros(uzunluk, dtype=np.float32)
    atak = max(1, int(0.004 * sr))
    birakma = max(1, int(0.03 * sr))
    for n in notalar:
        bas = int(n["t"] * sr)
        if bas >= uzunluk or bas < 0:
            continue
        m = int(min(n["sure"] + 0.05, 4.0) * sr)
        m = min(m, uzunluk - bas)
        if m <= atak + birakma:
            continue
        f = 440.0 * 2 ** ((n["midi"] - 69) / 12)
        tk = n.get("tk") or {}
        t = np.arange(m, dtype=np.float32) / sr
        if tk.get("b") or tk.get("v"):               # bend: perde yukselir, vibrato: titrer
            kayma = np.zeros(m, dtype=np.float32)
            if tk.get("b"):
                kayma += float(tk["b"]) * np.clip((t - 0.06) / 0.16, 0, 1)
            if tk.get("v"):
                kayma += 0.25 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.1) / 0.1, 0, 1)
            faz = 2 * np.pi * np.cumsum(f * 2 ** (kayma / 12)) / sr
        else:
            faz = 2 * np.pi * f * t
        sonum = 5.0 if tk.get("m") else 1.0          # palm mute: kisa ve bogulmus
        dalga = np.zeros(m, dtype=np.float32)
        harmonikler = ((2, 1.0), (4, 0.3)) if tk.get("r") else ((1, 1.0), (2, 0.5), (3, 0.33), (4, 0.2), (5, 0.12))
        for h, genlik in harmonikler:
            if h * f > 6000:
                break
            dalga += genlik * np.sin(h * faz) * np.exp(-t * (1.5 + 1.2 * h) * sonum)
        if tk.get("h") or tk.get("p"):
            dalga *= 0.7
        dalga[:atak] *= np.linspace(0, 1, atak, dtype=np.float32)
        dalga[-birakma:] *= np.linspace(1, 0, birakma, dtype=np.float32)
        cikis[bas:bas + m] += dalga * 0.22
    np.clip(cikis, -1.0, 1.0, out=cikis)
    return np.stack([cikis, cikis], axis=1)
