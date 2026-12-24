"""21 gunluk ders programinin testleri.  python testler/test_dersler.py"""
import json
import os
import re
import sys

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from motor import alistirma as A, dersler as D  # noqa: E402
from motor.amfi import HAZIR_TONLAR  # noqa: E402
from motor.ses import SesMotoru  # noqa: E402

BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def test_icerik():
    print("Program:")
    kontrol(len(D.GUNLER) == 22 and len(D.HAFTALAR) == 3, "kurulum + 21 gun, 3 hafta")
    with open(os.path.join(KOK, "arayuz", "index.html"), encoding="utf-8") as f:
        ekranlar = set(re.findall(r'<button data-sekme="(\w+)"', f.read()))
    adimlar = [b for g in D.GUNLER for b in g["b"]]
    metinler = [b["t"] for b in adimlar] + [m for _, m in D.SORUNLAR]
    yok = {e for m in metinler for e in re.findall(r"\{(\w+)\|", m)} - ekranlar
    kontrol(not yok and not any(re.search(r"[{}]", re.sub(r"\{\w+\|[^{}]+\}", "", m)) for m in metinler), f"metindeki baglantilarin hepsi gercek bir ekrana gidiyor {yok}")
    kontrol(all(b["v"][0] in D.VIDEO for b in adimlar if "v" in b) and all(b["x"] in D.ALISTIRMALAR for b in adimlar if "x" in b)
            and all(a in D.AKORLAR for b in adimlar for a in b.get("c", [])), "video, alistirma ve akor adlari tanimli")
    kontrol({b["x"] for b in adimlar if "x" in b} == set(D.ALISTIRMALAR), "her alistirma en az bir gunde var")
    kontrol(all(20 <= sum(b["dk"] for b in g["b"]) <= 45 for g in D.GUNLER[1:]), "gunler 20-45 dakika")
    kontrol(all(x["ton"] in HAZIR_TONLAR for x in D.ALISTIRMALAR.values()), "onerilen tonlar amfide var")
    kontrol(json.loads(json.dumps(D.icerik()))["gunler"][1]["h"] == "Gitarla tanış", "icerik arayuze gonderilebiliyor")


def test_alistirmalar():
    print("Ders alistirmalari:")
    sorun = []
    for k, x in D.ALISTIRMALAR.items():
        if any(sum(s for _, s, _ in o) != 8 for o in x["olculer"]):
            sorun.append((k, "olcu"))
        u = A.olustur("ders_" + k, {}, x["bpm"])
        a, son = u["dongu"]
        n = u["belge"]["notalar"]
        if not (n and all(q["midi"] == A._acik(q["tel"]) + q["perde"] for q in n) and all(a - 0.01 <= q["t"] < son for q in n)):
            sorun.append((k, "nota"))
        if abs((son - a) - max(1, 8 // len(x["olculer"])) * len(x["olculer"]) * 4 * 60 / x["bpm"]) > 0.01:
            sorun.append((k, "sure"))
    kontrol(not sorun, f"{len(D.ALISTIRMALAR)} alistirmanin olculeri, notalari ve dongusu tutarli {sorun}")
    kontrol(not any(k["id"].startswith("ders_") for k in A.KATALOG), "ders alistirmalari Alistirma listesine karismiyor")


def test_dinleti():
    print("Dinle:")
    m = SesMotoru()
    try:
        m.dinleti_ver(np.zeros((100, 2), np.float32), 44100, "x")
        kontrol(False, "ses kapaliyken uyarmali")
    except RuntimeError as e:
        kontrol("ses" in str(e).lower(), "ses kapaliyken anlasilir uyari")


if __name__ == "__main__":
    test_icerik()
    test_alistirmalar()
    test_dinleti()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
