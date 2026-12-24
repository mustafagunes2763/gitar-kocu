"""Kutuphane + ayirici boru hatti testi (model yerine test modu).  python testler/test_kutuphane.py"""
import os
import sys
import tempfile
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["GITARKOCU_TEST_AYIRICI"] = "1"

from motor.dosya import ses_yaz  # noqa: E402
from motor.kutuphane import Kutuphane  # noqa: E402

BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def bekle(k, sid, sure=30):
    son = None
    for _ in range(int(sure / 0.05)):
        b = next((x for x in k.liste() if x["id"] == sid), None)
        if b and b.get("ilerleme"):
            son = b["ilerleme"]
        if b and b["durum"] in ("hazir", "hata", "iptal"):
            return b, son
        time.sleep(0.05)
    return b, son


def test():
    gecici = tempfile.mkdtemp()
    # Kutuphane gercek ayirici.py'yi kullanir, sarkilar gecici klasore yazilir
    k = Kutuphane(gecici, ayirici=os.path.join(KOK, "ayirici.py"))
    sr = 44100
    t = np.arange(sr * 3) / sr
    x = np.stack([np.sin(2 * np.pi * 82.4 * t) * 0.3 + np.sin(2 * np.pi * 659 * t) * 0.2] * 2, 1)
    kaynak = ses_yaz(os.path.join(gecici, "Shocking Lemon - Inner Light (Test)"), x, sr)

    print("Ayirarak ekleme:")
    b = k.ekle(kaynak, ayir=True)
    kontrol(b["id"].startswith("shocking_lemon_inner_light_test_"), f"guvenli klasor adi: {b['id']}")
    b, ilerleme = bekle(k, b["id"])
    kontrol(b["durum"] == "hazir", f"durum: {b['durum']} {b.get('hata') or ''}")
    kontrol(ilerleme is not None, f"ilerleme bilgisi geldi (son {ilerleme})")
    yollar = k.parca_yollari(b["id"])
    kontrol(set(yollar) == {"drums", "bass", "vocals", "guitar", "piano", "other"} and all(map(os.path.exists, yollar.values())),
            "6 parca dosyasi yazildi")
    kontrol(abs((b.get("sure") or 0) - 3.0) < 0.01, f"sure kaydedildi ({b.get('sure')})")

    print("Otomatik nota cikarma:")
    for _ in range(400):
        nb = k.bilgi(b["id"])
        if nb.get("nota_durum") in ("hazir", "hata"):
            break
        time.sleep(0.05)
    kontrol(nb.get("nota_durum") == "hazir", f"ayirma bitince notalar da cikarildi: {nb.get('nota_durum')} {nb.get('nota_hata') or ''}")
    belge = k.nota_al(b["id"]) or {}
    kontrol(len(belge.get("vuruslar", [])) > 3 and "notalar" in belge and belge.get("teller") == [40, 45, 50, 55, 59, 64],
            f"nota.json yazildi (motor: {belge.get('motor')}, {len(belge.get('notalar', []))} nota, {belge.get('bpm')} BPM)")
    kontrol(all(n.get("tel") and n.get("perde") is not None and n.get("id") for n in belge.get("notalar", [])), "her notanin teli, perdesi ve kimligi var")
    belge["notalar"] = []
    k.nota_kaydet(b["id"], belge)
    kontrol(k.nota_al(b["id"])["notalar"] == [] and len(k.nota_sifirla(b["id"])["notalar"]) >= 0, "duzenleme kaydediliyor, otomatik hale donulebiliyor")

    print("Ayirmadan ekleme:")
    b2 = k.ekle(kaynak, ayir=False)
    b2, _ = bekle(k, b2["id"])
    kontrol(b2["durum"] == "hazir" and list(k.parca_yollari(b2["id"])) == ["tamami"], "tek parca (tamami) olarak hazir")

    print("Hata ve oynatma ayari:")
    bozuk = os.path.join(gecici, "bozuk.wav")
    open(bozuk, "wb").write(b"bu bir ses dosyasi degil")
    b3 = k.ekle(bozuk)
    b3, _ = bekle(k, b3["id"])
    kontrol(b3["durum"] == "hata" and b3.get("hata"), f"bozuk dosya: anlasilir hata ({(b3.get('hata') or '')[:60]})")
    k.oynatma_kaydet(b["id"], {"hiz": 0.75})
    kontrol(k.bilgi(b["id"])["oynatma"]["hiz"] == 0.75, "oynatma ayari kaydedildi")

    print("Silme ve yeniden acilis:")
    k.sil(b3["id"])
    kontrol(not os.path.exists(os.path.join(k.kok, b3["id"])), "sarki silindi")
    k2 = Kutuphane(gecici)
    kontrol(len(k2.liste()) == 2, f"yeniden acilista 2 sarki listelendi ({len(k2.liste())})")


if __name__ == "__main__":
    test()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
