"""Uygulama ici guncelleme: siteden yeni surumu indirir, dogrular ve uygulamanin uzerine kopyalar.

Sarkilar, kayitlar, ayarlar, puan gecmisi, kendi kabin dosyalarin ve logon pakette yoktur; dokunulmaz.
"""
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
import urllib.request
import zipfile

from .surum import SURUM

log = logging.getLogger("gitarkocu")
ADRES = "https://mustafagunes2763.github.io/gitar-kocu/"
PAKET_KOK = "GitarKocu/"
AZAMI_BOYUT = 60 * 1024 * 1024
KORUNAN = {".venv", "sarkilar", "kayitlar", "kabinler", "onceki_surum", "ayarlar.json", "istatistik.json", "hata_kaydi.txt"}


def _sayi(s):
    return tuple(int(p) if p.isdigit() else 0 for p in str(s).split("."))


def _indir(url, sure=20):
    istek = urllib.request.Request(url, headers={"User-Agent": "GitarKocu/" + SURUM, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(istek, timeout=sure) as y:
        veri = y.read(AZAMI_BOYUT + 1)
    if len(veri) > AZAMI_BOYUT:
        raise ValueError("Güncelleme dosyası beklenenden büyük, indirilmedi.")
    return veri


def kontrol(adres=ADRES):
    """Sitedeki surum bilgisi. Donus: {"var": yeni surum var mi, "surum", "notlar", ...}"""
    b = json.loads(_indir(f"{adres}surum.json?t={int(time.time())}", 8).decode("utf-8"))
    return {**b, "var": _sayi(b["surum"]) > _sayi(SURUM), "kurulu": SURUM}


def kur(kok, adres=ADRES):
    """Indir, dogrula, kopyala. Yarida hata olursa eski dosyalari geri koyar. Donus: yeni surum bilgisi"""
    b = kontrol(adres)
    veri = _indir(f"{adres}{os.path.basename(b['zip'])}?v={b['surum']}", 120)
    if hashlib.sha256(veri).hexdigest() != b["sha256"]:
        raise ValueError("İndirilen güncelleme bozuk. Birkaç dakika sonra tekrar dene.")
    gecici = tempfile.mkdtemp(prefix="gitarkocu_")
    yedek = os.path.join(kok, "onceki_surum")
    yazilan = []
    try:
        yol = os.path.join(gecici, "p.zip")
        with open(yol, "wb") as f:
            f.write(veri)
        with zipfile.ZipFile(yol) as z:
            dosyalar = [n for n in z.namelist() if n.startswith(PAKET_KOK) and not n.endswith("/")]
            for n in dosyalar:
                p = n[len(PAKET_KOK):].split("/")
                if ".." in p or os.path.isabs(n) or p[0] in KORUNAN or ":" in n or "\\" in n:
                    raise ValueError("Güncelleme paketi beklenmeyen dosyalar içeriyor, kurulmadı.")
            if PAKET_KOK + "app.py" not in dosyalar:
                raise ValueError("Güncelleme paketi eksik, kurulmadı.")
            for n in dosyalar:                        # bozuk Python dosyasi uygulamayi acilmaz hale getirmesin
                if n.endswith(".py"):
                    compile(z.read(n), n, "exec")
            shutil.rmtree(yedek, ignore_errors=True)
            for n in dosyalar:
                goreli = n[len(PAKET_KOK):]
                hedef = os.path.join(kok, *goreli.split("/"))
                eski = os.path.isfile(hedef)
                if eski:
                    os.makedirs(os.path.dirname(os.path.join(yedek, goreli)), exist_ok=True)
                    shutil.copy2(hedef, os.path.join(yedek, goreli))
                yazilan.append((hedef, os.path.join(yedek, goreli) if eski else None))
                os.makedirs(os.path.dirname(hedef), exist_ok=True)
                with open(hedef, "wb") as f:
                    f.write(z.read(n))
        log.info("Guncellendi: %s -> %s (%d dosya)", SURUM, b["surum"], len(yazilan))
        return b
    except Exception:
        for hedef, eski in reversed(yazilan):
            try:
                if eski:
                    shutil.copy2(eski, hedef)
                elif os.path.exists(hedef):
                    os.remove(hedef)
            except OSError:
                log.exception("Geri alinamadi: %s", hedef)
        raise
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
