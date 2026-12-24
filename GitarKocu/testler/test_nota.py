"""Nota cikarma, tempo, tel/perde secimi testleri.  python testler/test_nota.py"""
import os
import sys

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))

import pasaj as P  # noqa: E402
from motor import transkripsiyon as T  # noqa: E402
from motor.parmak import tel_ata  # noqa: E402
from motor.tabses import tab_sesi  # noqa: E402
from motor.tempo import vurus_bul  # noqa: E402

BASARISIZ = []
STANDART = [40, 45, 50, 55, 59, 64]


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def test_yedek_motor():
    print("Yedek algilayici (sentetik gitar):")
    for dist in (0.0, 6.0):
        x, dogru = P.pasaj(P.riff(), distorsiyon=dist)
        n, motor, _ = T.cikar(x, 22050, motor="kendi")
        p, r, f = P.skor(n, dogru)
        kontrol(f >= 0.9, f"riff, distorsiyon {dist:.0f}: F1 {f:.2f} (kesinlik {p:.2f}, duyarlilik {r:.2f})")
    x, dogru = P.pasaj(P.power_akorlar(), distorsiyon=6.0)
    n, _, _ = T.cikar(x, 22050, motor="kendi")
    p, r, f = P.skor(n, P.kokler(dogru))
    kontrol(r >= 0.7, f"distorsiyonlu power akor: kok notalarin %{r * 100:.0f}'i bulundu")
    n, _, _ = T.cikar(np.zeros(22050 * 2, np.float32), 22050, motor="kendi")
    kontrol(n == [], "sessizlikte nota uydurmuyor")


class SahteOturum:
    """Basic Pitch ONNX modelini taklit eder: sesteki her darbeyi bir nota sayar."""

    class _Ad:
        def __init__(self, name):
            self.name = name

    def get_inputs(self):
        return [self._Ad("serving_default_input_2:0")]

    def get_outputs(self):
        return [self._Ad(f"StatefulPartitionedCall:{i}") for i in range(3)]

    def run(self, _, girdi):
        x = list(girdi.values())[0]
        assert x.shape == (1, T.BP_PENCERE, 1) and x.dtype == np.float32
        nota = np.zeros((1, T.BP_KARE, 88), np.float32)
        onset = np.zeros((1, T.BP_KARE, 88), np.float32)
        for s in np.nonzero(x[0, :, 0] > 0.5)[0]:
            j = int(round(s / T.HOP))
            if j < T.BP_KARE:
                onset[0, j, 40 - 21] = 1.0
                nota[0, j:j + 25, 40 - 21] = 0.9
        return [np.zeros((1, T.BP_KARE, 264), np.float32), nota, onset]


def test_basic_pitch_pencereleme():
    print("Basic Pitch pencereleme / zaman hizasi (sahte model):")
    sr = T.SR
    x = np.zeros(sr * 95, np.float32)
    dogru = np.arange(0.5, 94.0, 0.73)
    for t in dogru:
        x[int(round(t * sr))] = 1.0
    na, oa, z = T.basic_pitch_calistir(x, oturum=SahteOturum())
    kontrol(na.shape == oa.shape and na.shape[1] == 88 and len(z) == len(na), f"cikti bicimi dogru {na.shape}")
    kontrol(abs(z[-1] - 95.0) < 0.05, f"zaman ekseni sarkinin sonuna ulasiyor ({z[-1]:.2f} sn)")
    notalar = T.gitar_temizle(T.notalar_olustur(na, oa, z, midi_alt=40), z)
    bulunan = np.array([n["t"] for n in notalar])
    hata = np.array([np.min(np.abs(bulunan - t)) for t in dogru]) if len(bulunan) else np.array([9.0])
    kontrol(len(notalar) == len(dogru), f"{len(dogru)} notanin hepsi bir kez bulundu ({len(notalar)})")
    kontrol(hata.max() < 0.02, f"95 saniye boyunca zaman kaymasi yok (en buyuk hata {hata.max() * 1000:.1f} ms)")


def test_gercek_basic_pitch():
    print("Gercek Basic Pitch modeli:")
    if not T.bp_model_yolu():
        print("  --   model kurulu degil, atlandi (uygulama yedek algilayiciyi kullanir)")
        return
    try:
        x, dogru = P.pasaj(P.riff())
        n, _, _ = T.cikar(x, 22050, motor="basic_pitch")
        p, r, f = P.skor(n, dogru)
        kontrol(f >= 0.6, f"riff: F1 {f:.2f} (kesinlik {p:.2f}, duyarlilik {r:.2f}, {len(n)} nota)")
        x, dogru = P.pasaj(P.power_akorlar(), distorsiyon=6.0)
        n, _, _ = T.cikar(x, 22050, motor="basic_pitch")
        p, r, f = P.skor(n, dogru)
        kontrol(r >= 0.4, f"distorsiyonlu power akorlar: notalarin %{r * 100:.0f}'i bulundu (kesinlik {p:.2f}, {len(n)} nota)")
    except Exception as e:
        kontrol(False, f"model calistirilamadi: {type(e).__name__}: {e}")


def test_tempo():
    print("Tempo ve vurus:")
    sr, bpm, kayma, sure = 22050, 140.0, 0.37, 40.0
    rng = np.random.default_rng(1)
    x = rng.normal(0, 0.002, int(sr * sure))
    vurus = np.arange(kayma, sure - 0.5, 60.0 / bpm)
    tk = np.arange(int(0.09 * sr)) / sr
    kick = np.sin(2 * np.pi * 60 * tk) * np.exp(-tk * 40)
    for i, t in enumerate(vurus):
        b = int(t * sr)
        x[b:b + len(kick)] += kick * 0.8
        if i % 2 == 1:
            x[b:b + 1500] += rng.normal(0, 0.3, 1500) * np.exp(-np.arange(1500) / 300)
        b2 = int((t + 30.0 / bpm) * sr)
        x[b2:b2 + 400] += rng.normal(0, 0.08, 400) * np.exp(-np.arange(400) / 100)
    s = vurus_bul(x.astype(np.float32))
    kontrol(abs(s["bpm"] - bpm) / bpm < 0.01, f"BPM {s['bpm']} (gercek {bpm})")
    v = np.array(s["vuruslar"])
    ic = v[(v > 2) & (v < sure - 2)]
    hata = np.array([np.min(np.abs(vurus - t)) for t in ic])
    kontrol(np.mean(hata < 0.03) > 0.95, f"vuruslarin %{np.mean(hata < 0.03) * 100:.0f}'i 30 ms icinde hizali")
    kontrol(v[0] < 60 / bpm and v[-1] > sure - 60 / bpm, "izgara sarkinin basindan sonuna kadar uzaniyor")


def test_parmak():
    print("Tel / perde secimi:")
    def n(t, m, **k):
        return {"t": t, "sure": 0.2, "midi": m, "guven": 0.8, **k}
    s, atilan = tel_ata([n(0, 40), n(0.002, 47), n(0.004, 52)], STANDART)
    yer = sorted((x["tel"], x["perde"]) for x in s)
    kontrol(yer == [(4, 2), (5, 2), (6, 0)], f"E5 power akor: {yer}")
    riff = [n(i * 0.2, m) for i, m in enumerate([40, 43, 45, 47, 45, 43, 40])]
    s, _ = tel_ata(riff, STANDART)
    kontrol(all(STANDART[6 - x["tel"]] + x["perde"] == x["midi"] for x in s) and max(x["perde"] for x in s) <= 7,
            f"kalin tel riffi alt pozisyonda: {[(x['tel'], x['perde']) for x in s]}")
    penta = [n(i * 0.12, m) for i, m in enumerate([57, 60, 62, 64, 67, 69, 67, 64, 62, 60, 57])]
    s, _ = tel_ata(penta, STANDART)
    basili = [x["perde"] for x in s if x["perde"] > 0]
    kontrol(max(basili) - min(basili) <= 4, f"hizli pentatonik tek pozisyonda kaliyor (perdeler {min(basili)}-{max(basili)})")
    s, _ = tel_ata([n(0, 57, tel=5, perde=12, sabit=True), n(0.3, 60)], STANDART)
    kontrol((s[0]["tel"], s[0]["perde"]) == (5, 12) and abs(s[1]["perde"] - 12) <= 4,
            f"elle sabitlenen nota korunuyor, sonraki ona yakin: {[(x['tel'], x['perde']) for x in s]}")
    s, atilan = tel_ata([n(0, 40, guven=0.9), n(0, 41, guven=0.3)], STANDART)
    kontrol(len(s) == 1 and atilan == 1 and s[0]["midi"] == 40, "calinamayan akordan zayif nota atiliyor")
    s, _ = tel_ata([n(0, 38), n(0.002, 45), n(0.004, 50)], [38, 45, 50, 55, 59, 64])
    kontrol(sorted((x["tel"], x["perde"]) for x in s) == [(4, 0), (5, 0), (6, 0)], "Drop D akortta D5 = uc bos tel")


def test_tab_sesi():
    print("Tab seslendirme:")
    y = tab_sesi([{"t": 0.5, "sure": 0.5, "midi": 57}], 48000, 96000)
    S = np.abs(np.fft.rfft(y[24000:48000, 0] * np.hanning(24000)))
    f = np.fft.rfftfreq(24000, 1 / 48000)[np.argmax(S)]
    kontrol(y.shape == (96000, 2) and abs(f - 220) < 3 and np.abs(y[:23000]).max() == 0, f"La notasi 220 Hz ({f:.0f}), dogru zamanda")


if __name__ == "__main__":
    test_yedek_motor()
    test_basic_pitch_pencereleme()
    test_gercek_basic_pitch()
    test_tempo()
    test_parmak()
    test_tab_sesi()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
