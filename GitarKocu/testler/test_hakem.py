"""Calma modu (hakem) testleri: gercek zamanli, sentetik gitarla.  python testler/test_hakem.py"""
import os
import sys
import tempfile
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))

import pasaj as P  # noqa: E402
from motor.calar import Calar  # noqa: E402
from motor.dosya import ses_yaz  # noqa: E402
from motor.hakem import Hakem, Kalibrasyon  # noqa: E402
from motor.ses import Analizci, Isleyici  # noqa: E402

SR, BLOK, GECIKME = 48000, 256, 0.040
BASARISIZ = []
_SESSIZ = None


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def hedefler(olaylar):
    notalar, k = [], 1
    for t, s, midiler in olaylar:
        for j, m in enumerate(midiler):
            notalar.append({"id": k, "t": t + j * 0.004, "sure": s, "midi": m})
            k += 1
    return notalar


def calistir(hedef_olay, calinan_olay, zorluk="normal", mod="akis", sure=None, gercek_zamanli_calan=False,
             dongu=None, azami=None):
    """Sessiz bir 'sarki' calarken sentetik gitari besler. Donus: (sonuclar, hakem, calar)"""
    global _SESSIZ
    if _SESSIZ is None:
        _SESSIZ = ses_yaz(os.path.join(tempfile.mkdtemp(), "sessiz"), np.zeros((SR * 8, 2), np.float32), SR)
    c = Calar(SR)
    c.yukle("t", {"tamami": _SESSIZ})
    while c.yukleniyor:
        time.sleep(0.02)
    isl = Isleyici(SR, c)
    isl.dinle = False
    h = Hakem(durak_ayarla=lambda t: setattr(c, "durak", t))
    h.hedef_yukle(hedefler(hedef_olay))
    h.ayarla(acik=True, mod=mod, zorluk=zorluk, gecikme_ms=GECIKME * 1000)
    an = Analizci(isl, SR, h)
    an.start()
    gitar, _ = P.pasaj(calinan_olay, sr=SR)
    sure = sure or (max(t + s for t, s, _ in hedef_olay) + 0.8)
    sonuclar = []
    if dongu:
        c.ayarla({"dongu": {"acik": True, "a": dongu[0], "b": dongu[1]}})
    c.oynat(True)
    t0 = time.perf_counter()
    k = 0
    while True:
        gercek = k * BLOK / SR
        if gercek > (azami or sure + 3) or (not gercek_zamanli_calan and c.calan_konum / SR >= sure - 0.3):
            break
        if gercek_zamanli_calan:
            i = int(gercek * SR)                               # calan kendi saatine gore caliyor
        else:
            i = int((c.calan_konum / SR + BLOK / SR - GECIKME) * SR) if c.calan_konum > 0 else -10 ** 9
        x = gitar[i:i + BLOK] if 0 <= i and i + BLOK <= len(gitar) else np.zeros(BLOK, np.float32)
        isl.blok(x)
        k += 1
        bekle = t0 + k * BLOK / SR - time.perf_counter()
        if bekle > 0:
            time.sleep(bekle)
        if k % 20 == 0:
            sonuclar += h.durum()["yeni"]
    time.sleep(0.2)
    sonuclar += h.durum()["yeni"]
    an.durdur()
    c.kapat()
    return sonuclar, h, c


def test_akis():
    riff = P.riff()
    print("Akis modu, kusursuz calma:")
    s, h, _ = calistir(riff, riff)
    isabet = [r for r in s if r["tip"] in ("tam", "erken", "gec")]
    hatalar = [abs(r["hata_ms"]) for r in isabet if r["hata_ms"] is not None]
    kontrol(len(isabet) >= 15, f"16 notanin {len(isabet)}'i dogru sayildi")
    kontrol(len(hatalar) > 0 and np.median(hatalar) < 25, f"zamanlama olcumu dogru (ortanca sapma {np.median(hatalar) if hatalar else -1:.0f} ms)")
    kontrol(sum(r["tip"] == "tam" for r in s) >= 14, f"{sum(r['tip'] == 'tam' for r in s)} nota 'tam zamaninda'")

    print("Akis modu, hatali calma:")
    calinan = [list(o) for o in riff]
    calinan[3][2] = [riff[3][2][0] + 2]            # yanlis nota
    del calinan[7]                                  # calinmayan nota
    calinan[9][0] += 0.13                           # gec (asil dizide 10. nota)
    s, h, _ = calistir(riff, [tuple(o) for o in calinan])
    d = {r["g"]: r for r in s}
    kontrol(d.get(3, {}).get("tip") == "yanlis" and d[3].get("duyulan") == riff[3][2][0] + 2,
            f"yanlis nota yakalandi: beklenen {riff[3][2][0]}, duyulan {d.get(3, {}).get('duyulan')}")
    kontrol(d.get(7, {}).get("tip") == "kacti", f"calinmayan nota: {d.get(7, {}).get('tip')}")
    kontrol(d.get(10, {}).get("tip") in ("kacti", "yanlis"), f"130 ms gec calinan nota Normal'de sayilmadi: {d.get(10, {}).get('tip')}")
    diger = [d[g]["tip"] for g in d if g not in (3, 7, 10)]
    kontrol(sum(t in ("tam", "erken", "gec") for t in diger) >= 12, f"geri kalan {len(diger)} notanin {sum(t in ('tam', 'erken', 'gec') for t in diger)}'i dogru")

    print("Zorluk: Kolay, 130 ms gec calma:")
    s, _, _ = calistir(riff, [tuple(o) for o in calinan[:9] + [calinan[9]] + calinan[10:]][:], zorluk="kolay")
    d = {r["g"]: r for r in s}
    kontrol(d.get(10, {}).get("tip") == "gec", f"Kolay'da 'gec' olarak kabul edildi: {d.get(10, {}).get('tip')} ({d.get(10, {}).get('hata_ms')} ms)")

    print("Power akorlar:")
    akor = P.power_akorlar()
    s, _, _ = calistir(akor, akor)
    n = sum(r["tip"] in ("tam", "erken", "gec") for r in s)
    kontrol(n >= 7, f"8 akorun {n}'i dogru sayildi")
    yanlis = [(t, su, [m + 3 for m in mid]) for t, su, mid in akor]
    s, _, _ = calistir(akor, yanlis)
    n = sum(r["tip"] in ("tam", "erken", "gec") for r in s)
    kontrol(n <= 1, f"yanlis akorlar calininca yalnizca {n} tanesi dogru sayildi")


def test_bekleme():
    print("Bekleme modu:")
    riff = P.riff()[:10]
    # Calan agir: her notayi 0.5 sn arayla caliyor; 5. notadan once bir de yanlis nota basiyor
    calinan = []
    for i, (_, s, m) in enumerate(riff):
        if i == 5:
            calinan.append((0.8 + i * 0.5 - 0.22, 0.15, [m[0] + 1]))
        calinan.append((0.8 + i * 0.5, s, m))
    t0 = time.perf_counter()
    s, h, c = calistir(riff, calinan, mod="bekleme", sure=0.8 + 10 * 0.5 + 0.5, gercek_zamanli_calan=True)
    gecen = time.perf_counter() - t0
    n = sum(r["tip"] == "tam" for r in s)
    kontrol(n == 10, f"10 notanin {n}'u dogru calininca gecildi")
    kontrol(c.calan_konum / SR >= riff[-1][0] - 0.01, f"sarki son notaya kadar ilerledi ({c.calan_konum / SR:.2f} sn)")
    kontrol(gecen > 5.0, f"sarki calani bekledi: 2.5 sn'lik bolum {gecen:.1f} sn surdu")

    print("Bekleme modu, hic calmayinca:")
    s, h, c = calistir(riff, [(0.1, 0.1, [90])], mod="bekleme", sure=2.0, gercek_zamanli_calan=True)
    kontrol(abs(c.calan_konum / SR - riff[0][0]) < 0.01 and c.beklemede and not s,
            f"sarki ilk notada durup bekliyor ({c.calan_konum / SR:.3f} sn, ilk nota {riff[0][0]} sn)")


def test_kalibrasyon():
    print("Gecikme kalibrasyonu:")
    k = Kalibrasyon(SR)
    for i in range(int(7.5 * SR / BLOK)):
        k.uret(i * BLOK, BLOK)
        if not k.aktif:
            break
    for o in list(k._ofsetler)[:7]:
        k._vuruslar.append(o + int(0.055 * SR) + int(np.random.default_rng(o).normal(0, 0.004) * SR))
    k.aktif = True
    k._bitir()
    kontrol(k.sonuc["ok"] and abs(k.sonuc["gecikme_ms"] - 55) < 6, f"55 ms'lik gecikme {k.sonuc.get('gecikme_ms')} ms olarak olculdu")


if __name__ == "__main__":
    test_akis()
    test_bekleme()
    test_kalibrasyon()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
