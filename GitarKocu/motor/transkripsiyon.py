"""Sesten nota cikarma (gitar icin ayarli).

Iki on uc (ikisi de "hangi karede hangi nota ne kadar aktif" matrisi uretir):
  - basic_pitch_calistir : Spotify Basic Pitch (ONNX). Asil motor, polifonik.
  - kendi_calistir       : Yedek motor. Tek sesli YIN perde takibi (riff/solo ve
                           akorlarin baskin notasi). Model kurulamadiysa kullanilir.
Sonra ortak arka uc: notalar_olustur() + gitara ozel temizlik.
"""
import importlib.util
import math
import os

import numpy as np

SR = 22050
HOP = 256
MIDI_ALT = 21          # matrisin 0. sutunu = MIDI 21 (A0), 88 sutun
N_NOTA = 88


def mono_22k(x: np.ndarray, sr: int) -> np.ndarray:
    from scipy.signal import resample_poly
    if x.ndim == 2:
        x = x.mean(axis=1)
    x = x.astype(np.float32)
    if sr != SR:
        g = math.gcd(int(sr), SR)
        x = resample_poly(x, SR // g, int(sr) // g).astype(np.float32)
    return x


# =====================================================================
#  On uc 1: Basic Pitch (ONNX)
# =====================================================================
BP_PENCERE = 43844            # 2 sn - 256 ornek
BP_KARE = 172                 # pencere basina cikti karesi
BP_BINDIRME_KARE = 30
BP_BINDIRME = BP_BINDIRME_KARE * HOP          # 7680 ornek
BP_ADIM = BP_PENCERE - BP_BINDIRME            # 36164 ornek
BP_KALAN = BP_KARE - BP_BINDIRME_KARE         # pencere basina kullanilan 142 kare


def bp_model_yolu():
    """Kurulu basic-pitch paketinin icindeki nmp.onnx dosyasi (paketi import etmeden)."""
    ozel = os.environ.get("GITARKOCU_BP_MODEL")
    if ozel and os.path.isfile(ozel):
        return ozel
    try:
        spec = importlib.util.find_spec("basic_pitch")
    except (ImportError, ValueError):
        spec = None
    if spec and spec.submodule_search_locations:
        for kok in spec.submodule_search_locations:
            yol = os.path.join(kok, "saved_models", "icassp_2022", "nmp.onnx")
            if os.path.isfile(yol):
                return yol
    return None


def _bp_ciktilari_ayir(adlar, ciktilar):
    """Model ciktilarindan (nota, onset) matrislerini bulur. Isimlere, olmazsa
    sekle ve yogunluga bakar (onset matrisi daha seyrektir)."""
    seksen_sekiz = [(ad, c) for ad, c in zip(adlar, ciktilar) if c.shape[-1] == N_NOTA]
    if len(seksen_sekiz) < 2:
        raise RuntimeError(f"Beklenmeyen model ciktilari: {[c.shape for c in ciktilar]}")
    by_ad = {ad: c for ad, c in seksen_sekiz}
    if "StatefulPartitionedCall:1" in by_ad and "StatefulPartitionedCall:2" in by_ad:
        return by_ad["StatefulPartitionedCall:1"], by_ad["StatefulPartitionedCall:2"]
    for ad, c in seksen_sekiz:
        if "onset" in ad.lower():
            diger = [x for a, x in seksen_sekiz if a != ad][0]
            return diger, c
    a, b = seksen_sekiz[0][1], seksen_sekiz[1][1]
    return (a, b) if a.mean() >= b.mean() else (b, a)


def basic_pitch_calistir(ses: np.ndarray, ilerleme=None, oturum=None):
    """ses: 22050 Hz mono. Donus: (nota_akt (K,88), onset_akt (K,88), zamanlar (K,))"""
    if oturum is None:
        import onnxruntime as ort
        yol = bp_model_yolu()
        if not yol:
            raise FileNotFoundError("Basic Pitch modeli (nmp.onnx) bulunamadi.")
        sec = ort.SessionOptions()
        sec.log_severity_level = 3
        oturum = ort.InferenceSession(yol, sec, providers=["CPUExecutionProvider"])
    giris_adi = oturum.get_inputs()[0].name
    cikis_adlari = [c.name for c in oturum.get_outputs()]

    n_ornek = len(ses)
    dolgulu = np.concatenate([np.zeros(BP_BINDIRME // 2, np.float32), ses.astype(np.float32)])
    n_pencere = max(1, int(np.ceil(len(dolgulu) / BP_ADIM)))
    nota_p, onset_p = [], []
    for w in range(n_pencere):
        parca = dolgulu[w * BP_ADIM: w * BP_ADIM + BP_PENCERE]
        if len(parca) < BP_PENCERE:
            parca = np.concatenate([parca, np.zeros(BP_PENCERE - len(parca), np.float32)])
        cikti = oturum.run(None, {giris_adi: parca[None, :, None]})
        nota, onset = _bp_ciktilari_ayir(cikis_adlari, cikti)
        yari = BP_BINDIRME_KARE // 2
        nota_p.append(np.asarray(nota)[0, yari:-yari])
        onset_p.append(np.asarray(onset)[0, yari:-yari])
        if ilerleme:
            ilerleme((w + 1) / n_pencere)
    nota_akt = np.vstack(nota_p)
    onset_akt = np.vstack(onset_p)
    i = np.arange(len(nota_akt))
    # Her pencere 142 kare ilerletir ama 36164 ornek = 141.27 kare kayar: duzelt
    zamanlar = (i * HOP - (BP_KALAN * HOP - BP_ADIM) * (i // BP_KALAN)) / SR
    n_kare = int(np.searchsorted(zamanlar, n_ornek / SR, side="right"))
    return nota_akt[:n_kare], onset_akt[:n_kare], zamanlar[:n_kare]


# =====================================================================
#  On uc 2: kendi algilayicimiz (yedek)
# =====================================================================
def _stft_gen(x, n_pencere, n_fft, parca=2000):
    """Merkezlenmis STFT genligi, bellek dostu parcalar halinde. Donus: (K, n_fft/2+1)"""
    yari = n_pencere // 2
    xp = np.concatenate([np.zeros(yari, np.float32), x, np.zeros(yari + HOP, np.float32)])
    n_kare = 1 + len(x) // HOP
    pen = np.hanning(n_pencere + 1)[:-1].astype(np.float32)
    cikti = np.empty((n_kare, n_fft // 2 + 1), np.float32)
    idx = np.arange(n_pencere)[None, :]
    for b in range(0, n_kare, parca):
        s = min(n_kare, b + parca)
        kareler = xp[(np.arange(b, s) * HOP)[:, None] + idx] * pen
        cikti[b:s] = np.abs(np.fft.rfft(kareler, n_fft, axis=1))
    return cikti


def _spektral_aki(x):
    """Genis bantli vurus (onset) gucu, 0..1 arasi normalize. (K,)"""
    X = _stft_gen(x, 1024, 1024)
    L = np.log1p(X * 50.0)
    aki = np.maximum(0.0, L[1:] - L[:-1]).sum(axis=1)
    aki = np.concatenate([[0.0], aki])
    # Alt sinir: hic vurus olmayan (duz/sessiz) seste gurultuyu vurus sanmasin
    ref = max(float(np.percentile(aki, 98)), 10.0)
    return np.clip(aki / ref, 0.0, 1.0)


def kendi_calistir(ses: np.ndarray, ilerleme=None):
    """Yedek algilayici: tek sesli (monofonik) perde takibi, YIN ile.
    Riff ve sololari, akorlarda ise baskin (genelde kok) notayi verir.
    Donus Basic Pitch ile ayni bicimde: (nota_akt, onset_akt, zamanlar)."""
    from .algilama import YinAlgilayici
    yin = YinAlgilayici(SR, fmin=60.0, fmax=1400.0, esik=0.15, sessizlik_db=-80.0)
    P = yin.pencere
    K = 1 + len(ses) // HOP
    xp = np.concatenate([np.zeros(P // 2, np.float32), ses, np.zeros(P, np.float32)])
    frek = np.zeros(K)
    netlik = np.zeros(K)
    db = np.full(K, -120.0)
    for k in range(K):
        f, n, d = yin.algila(xp[k * HOP: k * HOP + P])
        frek[k], netlik[k], db[k] = (f or 0.0), n, d
        if ilerleme and k % 500 == 0:
            ilerleme(k / K)
    # Sarkinin kendi ses seviyesine gore sessizlik kapisi
    ref_db = np.percentile(db[db > -100], 95) if (db > -100).any() else -20.0
    sesli = (frek > 0) & (db > ref_db - 38.0) & (netlik > 0.55)
    midi = np.zeros(K, dtype=int)
    midi[sesli] = np.round(69 + 12 * np.log2(frek[sesli] / 440.0)).astype(int)
    # 5 karelik medyan: tek karelik oktav/komsu nota siciramalarini at
    dolgu = np.pad(midi, 2, mode="edge")
    pencereler = np.stack([dolgu[i:i + K] for i in range(5)])
    medyan = np.median(pencereler, axis=0).astype(int)
    midi = np.where(sesli, medyan, 0)
    sesli &= (midi >= MIDI_ALT) & (midi < MIDI_ALT + N_NOTA)

    nota_akt = np.zeros((K, N_NOTA), np.float32)
    g = np.nonzero(sesli)[0]
    nota_akt[g, midi[g] - MIDI_ALT] = np.clip((netlik[g] - 0.45) / 0.4, 0.35, 1.0)

    # Onset: genis bantli vurus + nota suruyor  |  perde degisti
    aki = _spektral_aki(ses)[:K]
    aki = np.pad(aki, (0, K - len(aki)))
    ileri = np.pad(nota_akt, ((0, 8), (0, 0)))
    gelecek = np.max(np.stack([ileri[i:i + K] for i in range(0, 8)]), axis=0)
    gecmis = np.pad(nota_akt, ((4, 0), (0, 0)))[:K]
    yeni_nota = np.clip(gelecek - gecmis * 2.0, 0.0, 1.0)      # bu perde az once yoktu
    onset_akt = np.maximum((np.clip(aki * 2.0, 0, 1) ** 0.7)[:, None] * gelecek,
                           yeni_nota * 0.8)
    zamanlar = np.arange(K) * HOP / SR
    return nota_akt, onset_akt.astype(np.float32), zamanlar


# =====================================================================
#  Arka uc: aktivasyon matrislerinden nota olaylari
# =====================================================================
HASSASIYET = {
    # onset esigi, kare esigi, en kisa nota (sn)
    "dusuk": (0.60, 0.40, 0.090),
    "orta": (0.50, 0.30, 0.058),
    "yuksek": (0.40, 0.25, 0.046),
}


def notalar_olustur(nota_akt, onset_akt, zamanlar, onset_esik=0.5, kare_esik=0.3,
                    min_sure=0.058, midi_alt=40, midi_ust=88, tolerans=11):
    """Basic Pitch'in nota olusturma mantigi (geriye dogru onset taramasi).
    Donus: [(bas_kare, bit_kare, midi, guc)]"""
    K = len(nota_akt)
    kare_sn = float(np.median(np.diff(zamanlar))) if K > 1 else HOP / SR
    min_kare = max(2, int(round(min_sure / kare_sn)))
    na = nota_akt.astype(np.float32).copy()
    lo, hi = midi_alt - MIDI_ALT, midi_ust - MIDI_ALT
    na[:, :max(0, lo)] = 0
    na[:, hi + 1:] = 0
    oa = onset_akt.astype(np.float32).copy()
    # Onset matrisinde olmayan ama aktivasyonun sert yukseldigi yerleri de onset say
    fark = np.zeros_like(na)
    fark[2:] = na[2:] - na[:-2]
    fark = np.clip(fark, 0, None)
    if fark.max() > 0:
        oa = np.maximum(oa, fark * (oa.max() / fark.max()) * 0.9)
    tepe = np.zeros_like(oa, dtype=bool)
    tepe[1:-1] = (oa[1:-1] > oa[:-2]) & (oa[1:-1] >= oa[2:]) & (oa[1:-1] >= onset_esik)
    tepe[:, :max(0, lo)] = False
    tepe[:, hi + 1:] = False
    ts, ps = np.nonzero(tepe)
    # Ayni perdede ~45 ms icindeki cift tepelerden guclu olani tut
    if len(ts):
        guc = oa[ts, ps]
        tut = np.ones(len(ts), bool)
        for i in np.argsort(-guc, kind="stable"):
            if not tut[i]:
                continue
            yakin = (ps == ps[i]) & (np.abs(ts - ts[i]) <= 4) & tut
            yakin[i] = False
            tut[yakin] = False
        ts, ps = ts[tut], ps[tut]
    sira = np.argsort(-ts, kind="stable")
    kalan = na.copy()
    notalar = []

    def uzat(t, p):
        i, bos = t + 1, 0
        while i < K - 1 and bos < tolerans:
            bos = bos + 1 if kalan[i, p] < kare_esik else 0
            i += 1
        return i - bos

    for j in sira:
        t, p = int(ts[j]), int(ps[j])
        son = uzat(t, p)
        if son - t <= min_kare:
            continue
        guc = float(na[t:son, p].mean())
        kalan[t:son, p] = 0
        if p > 0:
            kalan[t:son, p - 1] = 0
        if p < N_NOTA - 1:
            kalan[t:son, p + 1] = 0
        notalar.append((t, son, p + MIDI_ALT, guc))

    # Onseti yakalanamamis ama guclu suren notalar ("melodia" numarasi)
    esik2 = max(kare_esik, 0.5)
    for _ in range(4000):
        t, p = np.unravel_index(int(np.argmax(kalan)), kalan.shape)
        if kalan[t, p] <= esik2:
            break
        kalan[t, p] = 0
        i, bos = t + 1, 0
        while i < K - 1 and bos < tolerans:
            bos = bos + 1 if kalan[i, p] < kare_esik else 0
            kalan[i, p] = 0
            i += 1
        son = i - 1 - bos
        i, bos = t - 1, 0
        while i > 0 and bos < tolerans:
            bos = bos + 1 if kalan[i, p] < kare_esik else 0
            kalan[i, p] = 0
            i -= 1
        bas = i + 1 + bos
        if son - bas > max(min_kare, 8):
            notalar.append((bas, son, p + MIDI_ALT, float(na[bas:son, p].mean())))
    notalar.sort()
    return notalar


# Ust nota, alttaki notanin harmonigi olabilir: yari ton farki -> en az bu guc orani yoksa sil
_HAYALET_USTU = {12: 0.55, 19: 0.85, 24: 0.85, 28: 1.0, 31: 1.0, 34: 1.0, 36: 1.0}


def gitar_temizle(notalar, zamanlar, max_ses=6):
    """Harmonik hayaletlerini, alt-oktav hatalarini ve fazla sesleri ayiklar.
    Donus: [{"t","sure","midi","guven"}] zamana gore sirali."""
    if not notalar:
        return []
    z = np.asarray(zamanlar)
    n = len(z)
    olay = [{"b": z[min(b, n - 1)], "s": z[min(s, n - 1)], "midi": m, "g": g}
            for b, s, m, g in notalar]
    olay.sort(key=lambda o: (o["b"], o["midi"]))
    sil = [False] * len(olay)
    for i, u in enumerate(olay):
        for j in range(len(olay)):
            if i == j or sil[j]:
                continue
            a = olay[j]
            if a["b"] > u["b"] + 0.06:
                break
            if a["s"] <= u["b"]:
                continue
            fark = u["midi"] - a["midi"]
            ortak = min(a["s"], u["s"]) - max(a["b"], u["b"])
            if ortak < 0.5 * (u["s"] - u["b"]):
                continue
            # u, alttaki a'nin harmonigi mi?
            if fark in _HAYALET_USTU and abs(a["b"] - u["b"]) < 0.06 and u["g"] < _HAYALET_USTU[fark] * a["g"]:
                sil[i] = True
                break
            # u, ustteki a'nin zayif alt oktavi mi? (yanlis algilanmis alt harmonik)
            if fark in (-12, -24) and abs(a["b"] - u["b"]) < 0.06 and u["g"] < 0.45 * a["g"]:
                sil[i] = True
                break
    olay = [o for o, s in zip(olay, sil) if not s]
    # Ayni anda en fazla max_ses nota: gucluden zayifa yerlestir
    kabul = []
    for o in sorted(olay, key=lambda o: -o["g"]):
        es = sum(1 for k in kabul if k["b"] <= o["b"] + 0.02 and k["s"] > o["b"] + 0.02)
        if es < max_ses:
            kabul.append(o)
    kabul.sort(key=lambda o: (o["b"], o["midi"]))
    return [{"t": round(float(o["b"]), 4), "sure": round(float(max(0.03, o["s"] - o["b"])), 4),
             "midi": int(o["midi"]), "guven": round(float(min(1.0, o["g"])), 3)} for o in kabul]


def cikar(ses: np.ndarray, sr: int, hassasiyet="orta", midi_alt=40, midi_ust=88,
          motor="oto", ilerleme=None, bildir=None):
    """Tam boru hatti. Donus: (notalar, kullanilan_motor, uyari)"""
    x = mono_22k(ses, sr)
    tepe = float(np.max(np.abs(x))) if len(x) else 0.0
    if tepe > 0:
        x = x / tepe * 0.9
    onset_esik, kare_esik, min_sure = HASSASIYET.get(hassasiyet, HASSASIYET["orta"])
    uyari = None
    kullanilan = None
    if motor in ("oto", "basic_pitch"):
        try:
            na, oa, z = basic_pitch_calistir(x, ilerleme)
            kullanilan = "basic_pitch"
        except Exception as e:
            if motor == "basic_pitch":
                raise
            uyari = f"Basic Pitch çalıştırılamadı ({type(e).__name__}: {e}); yedek algılayıcı kullanıldı."
            if bildir:
                bildir(uyari)
    if kullanilan is None:
        na, oa, z = kendi_calistir(x, ilerleme)
        kullanilan = "kendi"
        min_sure = max(min_sure, 0.07)
    ham = notalar_olustur(na, oa, z, onset_esik, kare_esik, min_sure, midi_alt, midi_ust)
    notalar = gitar_temizle(ham, z)
    if kullanilan == "kendi":
        notalar = _vuruslara_cek(notalar, _spektral_aki(x), z)
    return notalar, kullanilan, uyari


def _vuruslara_cek(notalar, aki, zamanlar):
    """Yedek motor akorlarda perdeyi gec kilitler: nota baslangicini, hemen
    oncesindeki guclu vurusa (pena darbesi) geri ceker."""
    K = min(len(aki), len(zamanlar))
    tepe = np.zeros(K, bool)
    tepe[1:-1] = (aki[1:K - 1] > aki[:K - 2]) & (aki[1:K - 1] >= aki[2:K]) & (aki[1:K - 1] > 0.3)
    tz = np.asarray(zamanlar)[:K][tepe]
    onceki_bas = -1.0
    for n in notalar:
        aday = tz[(tz >= n["t"] - 0.25) & (tz < n["t"] - 0.015) & (tz > onceki_bas + 0.05)]
        if len(aday):
            yeni = float(aday[np.argmax(aki[:K][tepe][np.isin(tz, aday)])])
            n["sure"] = round(n["sure"] + (n["t"] - yeni), 4)
            n["t"] = round(yeni, 4)
        onceki_bas = n["t"]
    # Ust uste binen ayni perdeli notalari duzelt
    notalar.sort(key=lambda n: (n["t"], n["midi"]))
    for a, b in zip(notalar, notalar[1:]):
        if a["t"] + a["sure"] > b["t"]:
            a["sure"] = round(max(0.03, b["t"] - a["t"]), 4)
    return notalar
