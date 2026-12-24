"""Siteyi yayina hazirlar: GitarKocu.zip, surum.json ve demo.html dosyalarini uretir.

  python araclar/yayinla.py "Yenilik 1" "Yenilik 2"

Surum numarasi GitarKocu/motor/surum.py dosyasindan okunur; yeni surumde once onu degistir.
Sonra degisiklikleri main dalina gonder: site ve uygulama ici guncelleme kendiliginden yenilenir.
"""
import base64
import datetime
import hashlib
import json
import os
import sys
import zipfile

DEPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UYG = os.path.join(DEPO, "GitarKocu")
sys.path.insert(0, UYG)
sys.dont_write_bytecode = True

from motor import alistirma as A, dersler, plan  # noqa: E402
from motor.amfi import HAZIR_TONLAR, VARSAYILAN  # noqa: E402
from motor.efekt import KABINLER, YANKILAR  # noqa: E402
from motor.surum import SURUM  # noqa: E402

ATLA = {"__pycache__", ".venv", "sarkilar", "kayitlar", "kabinler", "onceki_surum"}
ATLA_DOSYA = {"ayarlar.json", "istatistik.json", "hata_kaydi.txt", "ses_testi.txt"}


def paket():
    yol = os.path.join(DEPO, "GitarKocu.zip")
    with zipfile.ZipFile(yol, "w", zipfile.ZIP_DEFLATED) as z:
        for kok, klasorler, dosyalar in os.walk(UYG):
            klasorler[:] = sorted(k for k in klasorler if k not in ATLA)
            for ad in sorted(dosyalar):
                if ad in ATLA_DOSYA or ad.endswith(".pyc"):
                    continue
                tam = os.path.join(kok, ad)
                bilgi = zipfile.ZipInfo("GitarKocu/" + os.path.relpath(tam, UYG).replace(os.sep, "/"), datetime.datetime.now().timetuple()[:6])
                bilgi.compress_type = zipfile.ZIP_DEFLATED
                bilgi.external_attr = 0o644 << 16
                with open(tam, "rb") as f:
                    z.writestr(bilgi, f.read())
    return yol


def demo():
    """Arayuzun tarayicida calisan, ornek verili hali."""
    def oku(ad):
        with open(os.path.join(UYG, "arayuz", ad), encoding="utf-8") as f:
            return f.read()
    s, t = oku("index.html"), oku("tab.js")
    ornek = {}
    for k in A.KATALOG + [{"id": "ders_" + d, "hedef": x["bpm"] + 20} for d, x in dersler.ALISTIRMALAR.items()]:
        u = A.olustur(k["id"], {}, k["hedef"])
        ornek[k["id"]] = {"ad": u["ad"], "belge": u["belge"], "dongu": u["dongu"]}
    belge = {**ornek["punk"]["belge"], "vuruslar": [0.4 + i * 60 / 126 for i in range(500)], "olcu_bas": 0}
    olculer = {"11": {"d": 12, "h": 7}, "12": {"d": 12, "h": 6}, "30": {"d": 10, "h": 3}}
    p = plan.olustur(datetime.date(2026, 12, 24), 15, 1, {"id": "inner", "ad": "Örnek Grup - Örnek Şarkı", "belge": belge, "olculer": olculer}, lambda k, v: v)
    veri = {"baslangic": {"surum": SURUM, "tonlar": HAZIR_TONLAR, "amfi_varsayilan": VARSAYILAN, "yankilar": {k: v[0] for k, v in YANKILAR.items()},
                          "kabinler": [{"id": k, "ad": v[0]} for k, v in KABINLER.items()], "alistirma": A.secenekler(), "ders": dersler.icerik()}, "ornek": ornek, "plan": p}
    logo = os.path.join(UYG, "arayuz", "logo_varsayilan.png")
    with open(logo, "rb") as f:
        logo64 = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    etiket = '<script src="tab.js"></script>'
    assert s.count(etiket) == 1 and s.count('src="logo.png"') == 1
    s = s.replace(etiket, "<script>window.ONIZLEME = true; window.ONIZLEME_VERI = " + json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")
                  + ";</script>\n<script>\n" + t + "\n</script>")
    s = s.replace('src="logo.png"', f'src="{logo64}"')
    for a, b in (("Shocking Lemon - Inner Light", "Örnek Grup - Örnek Şarkı"), ("inner_light", "ornek_sarki"), ('"Inner Light"', '"Örnek Şarkı"'),
                 ("ÖNİZLEME: Python bağlı değil, değerler sahte.", "Deneme: ses yok, notalar ve puanlar örnek.")):
        s = s.replace(a, b)
    with open(os.path.join(DEPO, "demo.html"), "w", encoding="utf-8") as f:
        f.write(s)


def main():
    yol = paket()
    with open(yol, "rb") as f:
        veri = f.read()
    demo()
    bilgi = {"surum": SURUM, "zip": "GitarKocu.zip", "sha256": hashlib.sha256(veri).hexdigest(), "boyut": len(veri),
             "kur_gerekli": False, "notlar": sys.argv[1:]}
    with open(os.path.join(DEPO, "surum.json"), "w", encoding="utf-8") as f:
        json.dump(bilgi, f, ensure_ascii=False, indent=2)
    print(f"Surum {SURUM}: {len(veri) // 1024} KB, {bilgi['sha256'][:12]}")


if __name__ == "__main__":
    main()
