"""Asama 5 testleri: tur ozeti, sayim, kayit, istatistik.  python testler/test_pratik.py"""
import datetime
import os
import sys
import tempfile
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))

import pasaj as P  # noqa: E402
import test_hakem as TH  # noqa: E402
from motor.calar import Calar  # noqa: E402
from motor.dosya import ses_oku, ses_yaz  # noqa: E402
from motor.istatistik import Istatistik  # noqa: E402
from motor.metronom import Sayim  # noqa: E402
from motor.ses import Isleyici  # noqa: E402

SR, BLOK = 48000, 256
BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def test_tur_ozeti():
    print("Tur ozeti (puan gecmisi icin):")
    riff = P.riff()
    _, h, _ = TH.calistir(riff, riff)
    h.etiket = "sarki1"
    h.bitir()
    b = h.bitenleri_al()
    kontrol(len(b) == 1 and b[0]["toplam"] == 16 and b[0]["yuzde"] >= 94 and b[0]["etiket"] == "sarki1"
            and b[0]["grup_sayisi"] == 16 and sum(b[0]["sayac"].values()) == 16,
            f"tum sarki turu: {b[0] if b else None}")
    kontrol(h.bitenleri_al() == [], "ozet bir kez veriliyor")

    print("Dongude her tur ayri sayiliyor:")
    _, h, _ = TH.calistir(riff, riff, dongu=(0.2, 2.3), azami=7.4)
    b = h.bitenleri_al()
    kontrol(len(b) >= 2 and all(x["toplam"] == 8 for x in b) and all(x["yuzde"] >= 85 for x in b),
            f"{len(b)} tur, her birinde 8 nota: {[(x['toplam'], x['yuzde']) for x in b]}")


def sessiz_calar():
    yol = ses_yaz(os.path.join(tempfile.mkdtemp(), "sessiz"), np.zeros((SR * 4, 2), np.float32), SR)
    c = Calar(SR)
    c.yukle("t", {"tamami": yol})
    while c.yukleniyor:
        time.sleep(0.02)
    return c


def test_sayim():
    print("Sayim:")
    c = sessiz_calar()
    isl = Isleyici(SR, c)
    isl.dinle = False
    isl.sayim = Sayim(SR, 120, 4)
    cikti, basladi = [], None
    for k in range(int(2.6 * SR / BLOK)):
        cikti.append(isl.blok(np.zeros(BLOK, np.float32))[:, 0])
        if basladi is None and c.caliyor:
            basladi = (k + 1) * BLOK / SR
        time.sleep(BLOK / SR * 0.5)
    y = np.abs(np.concatenate(cikti))
    zarf = y > 0.05
    baslar = np.nonzero(zarf[1:] & ~zarf[:-1])[0] + 1
    baslar = baslar[np.insert(np.diff(baslar) > SR * 0.1, 0, True)]
    kontrol(len(baslar) == 4 and np.all(np.abs(np.diff(baslar) - SR // 2) <= 2), f"120 BPM'de 4 tik, 0.5 sn arayla ({len(baslar)})")
    kontrol(basladi is not None and abs(basladi - 2.0) < 0.02, f"sarki sayim bitince basladi ({basladi} sn, beklenen 2.0)")
    kontrol(isl.sayim is None, "sayim temizlendi")
    c.kapat()


def test_kayit():
    print("Kayit ve geri dinleme:")
    isl = Isleyici(SR, None)
    isl.amfi.ayarla({"acik": False, "seviye": 1.0})
    t = np.arange(SR * 2) / SR
    x = (np.sin(2 * np.pi * 330 * t) * 0.3).astype(np.float32)
    isl.kayit = []
    for i in range(0, len(x) - BLOK, BLOK):
        isl.blok(x[i:i + BLOK])
    bloklar, isl.kayit = isl.kayit, None
    veri = np.vstack(bloklar)
    yol = ses_yaz(os.path.join(tempfile.mkdtemp(), "kayit"), veri, SR)
    geri, sr = ses_oku(yol, SR)
    f = np.fft.rfftfreq(SR, 1 / SR)[np.argmax(np.abs(np.fft.rfft(geri[:SR, 0] * np.hanning(SR))))]
    kontrol(abs(len(geri) - len(veri)) <= 1 and abs(f - 330) < 2 and abs(len(veri) / SR - 2.0) < 0.02,
            f"duyulan ses kaydedildi ({len(veri) / SR:.2f} sn, {f:.0f} Hz)")
    isl.dinle = False
    isl.dinleti = [geri[:SR], 0, "kayit"]
    cikti = np.vstack([isl.blok(np.zeros(BLOK, np.float32)) for _ in range(int(1.2 * SR / BLOK))])
    kontrol(np.abs(cikti[:SR // 2]).max() > 0.1 and np.abs(cikti[-2000:]).max() == 0 and isl.dinleti is None,
            "kayit geri calindi ve bitince durdu")


def test_istatistik():
    print("Istatistik:")
    kok = tempfile.mkdtemp()
    os.makedirs(os.path.join(kok, "sarkilar", "s1"))
    ist = Istatistik(kok)
    dun = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    ist.gunler[dun] = 600
    ist.sure_ekle(90.0)
    temel = {"sayac": {}, "zorluk": "normal", "a": 0, "b": 10, "en_seri": 5}
    ist.tur_kaydet("s1", {**temel, "yuzde": 60, "toplam": 90, "isabet": 54, "mod": "akis", "hiz": 0.75, "grup_sayisi": 100})
    ist.tur_kaydet("s1", {**temel, "yuzde": 82, "toplam": 95, "isabet": 78, "mod": "akis", "hiz": 1.0, "grup_sayisi": 100})
    ist.tur_kaydet("s1", {**temel, "yuzde": 95, "toplam": 8, "isabet": 8, "mod": "akis", "hiz": 0.5, "grup_sayisi": 100})
    ist.tur_kaydet("s1", {**temel, "yuzde": 100, "toplam": 100, "isabet": 100, "mod": "bekleme", "hiz": 1.0, "grup_sayisi": 100})
    kontrol(ist.tur_kaydet("yok", {**temel, "yuzde": 1, "toplam": 5, "isabet": 0, "mod": "akis", "hiz": 1, "grup_sayisi": 5}) is None,
            "silinmis sarki icin kayit yazilmiyor")
    e = ist.en_iyi("s1")
    kontrol(e == {"tam": 82, "tam_gercek_hiz": 82, "bolum": 95}, f"en iyiler (bekleme modu sayilmaz): {e}")
    ist.kaydet()
    ist2 = Istatistik(kok)
    o = ist2.ozet([{"id": "s1", "ad": "Sarki"}, {"id": "s2", "ad": "Bos"}])
    kontrol(o["bugun_sn"] == 90 and o["hafta_sn"] == 690 and o["seri"] == 2 and len(o["gunler"]) == 14,
            f"sure diskten okundu: bugun {o['bugun_sn']} sn, hafta {o['hafta_sn']} sn, seri {o['seri']} gun")
    kontrol(len(o["sarkilar"]) == 1 and o["sarkilar"][0]["deneme"] == 4 and o["sarkilar"][0]["tam"] == 82
            and [g["yuzde"] for g in o["sarkilar"][0]["son"]] == [60, 82, 95, 100], "sarki gecmisi diskten okundu")


if __name__ == "__main__":
    test_tur_ozeti()
    test_sayim()
    test_kayit()
    test_istatistik()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
