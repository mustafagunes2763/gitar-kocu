"""Ses kartina gerek olmadan motoru test eder.  Calistir: python testler/test_motor.py"""
import os
import sys
import threading
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))

from motor.algilama import YinAlgilayici  # noqa: E402
from motor.amfi import Amfi  # noqa: E402
from motor.metronom import Metronom  # noqa: E402
from motor.notalar import frekans_midi, midi_frekans  # noqa: E402
from motor.ses import Analizci, Isleyici  # noqa: E402
from sentetik import gitar_notasi  # noqa: E402

SR = 48000
BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def test_algilama():
    print("Perde algilama (tam akortlu harmonik ses, 37-88 MIDI):")
    y = YinAlgilayici(SR)
    t = np.arange(y.pencere) / SR
    hatalar = []
    for m in range(37, 89):
        f = midi_frekans(m)
        s = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * t + k) for k in range(8)) * 0.2
        fr, _, _ = y.algila(s)
        hatalar.append(abs(frekans_midi(fr) - m) * 100 if fr else 9999)
    kontrol(max(hatalar) < 1.0, f"en buyuk hata {max(hatalar):.2f} cent (< 1)")
    fr, _, _ = y.algila(np.random.default_rng(0).normal(0, 1e-4, y.pencere))
    kontrol(fr is None, "sessizlikte nota uydurmuyor")


def test_amfi():
    print("Amfi:")
    x = gitar_notasi(110.0, 1.0, SR)
    for mod in ("temiz", "crunch", "distorsiyon"):
        a = Amfi(SR)
        a.ayarla({"mod": mod, "gain": 1.0, "bas": 6, "tiz": 6})
        cikis = np.concatenate([a.isle(x[i:i + 128]) for i in range(0, len(x), 128)])
        kontrol(np.all(np.isfinite(cikis)) and np.max(np.abs(cikis)) < 2.0,
                f"{mod}: cikis sonlu ve makul (tepe {np.max(np.abs(cikis)):.2f})")
    a = Amfi(SR)
    t0 = time.perf_counter()
    for _ in range(1000):
        a.isle(x[:256])
    ms = (time.perf_counter() - t0)
    kontrol(ms / 1000 * 1000 < 1.5, f"256 orneklik blok {ms:.3f} ms'de islendi (blok suresi 5.3 ms)")


def test_metronom():
    print("Metronom:")
    m = Metronom(SR)
    m.ayarla({"acik": True, "bpm": 120, "olcu": 4})
    sinyal = np.concatenate([m.uret(256) for _ in range(int(SR * 4 / 256))])
    zarf = np.abs(sinyal) > 0.05
    baslar = np.nonzero(zarf[1:] & ~zarf[:-1])[0] + 1
    baslar = baslar[np.insert(np.diff(baslar) > SR * 0.1, 0, True)]
    araliklar = np.diff(baslar)
    kontrol(len(baslar) == 8, f"4 saniyede 8 vurus ({len(baslar)})")
    kontrol(np.all(np.abs(araliklar - SR / 2) <= 2), "vurus araliklari ornek hassasiyetinde (0.5 sn)")


def test_canli_akis():
    print("Canli akis (blok blok besleme + arka plan analiz):")
    isl = Isleyici(SR)
    an = Analizci(isl, SR)
    an.start()
    sonuclar = {}
    for midi in (40, 45, 50, 55, 59, 64):
        x = gitar_notasi(midi_frekans(midi), 0.8, SR, tohum=midi)
        bulunan = []
        for i in range(0, len(x), 256):
            isl.blok(x[i:i + 256])
            time.sleep(256 / SR)
            b = an.son_bilgi()
            if b and b.get("var"):
                bulunan.append(b["midi"])
        sonuclar[midi] = max(set(bulunan), key=bulunan.count) if bulunan else None
        isl.blok(np.zeros(SR // 2))
        time.sleep(0.5)
    an.durdur()
    kontrol(all(k == v for k, v in sonuclar.items()), f"6 bos tel dogru taniniyor {sonuclar}")


def test_intonasyon():
    print("Intonasyon olcumu (12. perde 15 cent tiz):")
    isl = Isleyici(SR)
    an = Analizci(isl, SR)
    an.start()
    hedef = 52  # D telinin 12. perdesi
    gercek_f = midi_frekans(hedef) * 2 ** (15 / 1200)
    sonuc = {}

    def olc():
        sonuc.update(an.olc(hedef, sure=1.0, zaman_asimi=6))

    th = threading.Thread(target=olc)
    th.start()
    t = np.arange(int(SR * 2.5)) / SR
    x = sum(np.sin(2 * np.pi * gercek_f * k * t) / k for k in range(1, 6)) * 0.2 * np.exp(-t * 0.8)
    for i in range(0, len(x), 256):
        isl.blok(x[i:i + 256])
        time.sleep(256 / SR)
        if not th.is_alive():
            break
    th.join()
    an.durdur()
    kontrol(sonuc.get("ok") and abs(sonuc["cent"] - 15) < 1.5,
            f"olculen sapma {sonuc.get('cent', float('nan')):+.1f} cent (beklenen +15)")


if __name__ == "__main__":
    test_algilama()
    test_amfi()
    test_metronom()
    test_canli_akis()
    test_intonasyon()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
