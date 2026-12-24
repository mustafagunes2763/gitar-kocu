"""Oynatici testleri (ses karti gerekmez).  Calistir: python testler/test_calar.py"""
import os
import sys
import tempfile
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from motor.calar import Calar  # noqa: E402
from motor.dosya import ses_yaz  # noqa: E402

SR_DOSYA, SR_KART, BLOK = 44100, 48000, 256
BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def baskin_frekans(x, sr):
    x = x[:, 0] if x.ndim == 2 else x
    S = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.fft.rfftfreq(len(x), 1 / sr)[np.argmax(S)]


def calis(c, saniye, kaydet=True):
    """Ses kartini taklit eder: gercek zamanda blok blok okur."""
    cikti, konumlar = [], []
    for _ in range(int(saniye * SR_KART / BLOK)):
        cikti.append(c.oku(BLOK))
        konumlar.append(c.calan_konum / SR_KART)
        time.sleep(BLOK / SR_KART * 0.9)
    return np.vstack(cikti), np.array(konumlar)


def hazirla():
    klasor = tempfile.mkdtemp()
    t = np.arange(SR_DOSYA * 6) / SR_DOSYA
    yollar = {
        "guitar": ses_yaz(os.path.join(klasor, "guitar"), np.stack([np.sin(2 * np.pi * 440 * t) * 0.3] * 2, 1), SR_DOSYA),
        "bass": ses_yaz(os.path.join(klasor, "bass"), np.stack([np.sin(2 * np.pi * 220 * t) * 0.3] * 2, 1), SR_DOSYA),
    }
    c = Calar(SR_KART)
    c.yukle("test", yollar)
    for _ in range(200):
        if not c.yukleniyor:
            break
        time.sleep(0.02)
    return c


def test():
    c = hazirla()
    d = c.durum()
    kontrol(d["hazir"] and abs(d["uzunluk"] - 6.0) < 0.01, f"yuklendi, 44.1k -> 48k donusturuldu, uzunluk {d['uzunluk']:.3f} sn")
    kontrol(len(c.bilgi()["dalga"]) > 100, "dalga formu hesaplandi")

    print("Mikser:")
    c.ayarla({"parcalar": {"bass": {"sessiz": True}}})
    c.oynat(True)
    x, _ = calis(c, 0.6)
    kontrol(abs(baskin_frekans(x[4800:], SR_KART) - 440) < 3, "bas sessizde: sadece 440 Hz (gitar) duyuluyor")
    c.ayarla({"parcalar": {"bass": {"sessiz": False, "solo": True}}})
    x, _ = calis(c, 0.6)
    kontrol(abs(baskin_frekans(x[9600:], SR_KART) - 220) < 3, "bas solo: sadece 220 Hz duyuluyor")
    c.ayarla({"parcalar": {"bass": {"solo": False}, "guitar": {"sessiz": True}}})
    kontrol(c.eksik_blok == 0, f"ses kopmasi yok ({c.eksik_blok})")

    print("Hiz:")
    c.git(1.0)
    c.ayarla({"hiz": 0.5})
    x, k = calis(c, 1.0)
    ilerleme = k[-1] - k[len(k) // 5]
    beklenen = (len(k) - len(k) // 5) * BLOK / SR_KART * 0.5
    kontrol(abs(ilerleme - beklenen) < 0.03, f"%50 hizda sarki yarim hizla ilerliyor ({ilerleme:.3f} / {beklenen:.3f} sn)")
    kontrol(abs(baskin_frekans(x[SR_KART // 4:], SR_KART) - 220) < 3, "%50 hizda ton ayni kaldi (220 Hz)")
    kontrol(c.eksik_blok == 0, f"yavaslatirken ses kopmasi yok ({c.eksik_blok})")

    print("A-B dongusu:")
    for hiz in (1.0, 0.75):
        c.ayarla({"hiz": hiz, "dongu": {"acik": True, "a": 2.0, "b": 2.5}})
        c.git(2.0)
        x, k = calis(c, 1.6)
        k = k[len(k) // 10:]
        donus = int(np.sum(np.diff(k) < -0.2))
        kontrol(k.min() >= 1.99 and k.max() <= 2.51 and donus >= 2,
                f"hiz {hiz}: konum hep 2.0-2.5 sn arasinda, {donus} kez basa dondu")
    c.ayarla({"dongu": {"acik": False}, "hiz": 1.0})

    print("Sarma ve sarki sonu:")
    c.git(5.7)
    time.sleep(0.05)
    calis(c, 0.15)
    kontrol(5.69 < c.calan_konum / SR_KART < 6.0, f"5.7 sn'ye gidildi ({c.calan_konum / SR_KART:.2f})")
    calis(c, 0.5)
    kontrol(not c.caliyor, "sarki bitince durdu")
    c.oynat(True)
    calis(c, 0.2)
    kontrol(c.calan_konum / SR_KART < 0.3, "bittikten sonra oynat: bastan basladi")

    print("Ornek hizi degisimi:")
    c.sr_ayarla(44100)
    for _ in range(200):
        if not c.yukleniyor:
            break
        time.sleep(0.02)
    kontrol(abs(c.durum()["uzunluk"] - 6.0) < 0.01 and c.uzunluk == 6 * 44100, "kart 44.1k'ya gecince sarki yeniden hazirlandi")
    c.kapat()


if __name__ == "__main__":
    test()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
