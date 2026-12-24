"""Alistirma, gunluk plan, ton kaydirma, teknikler, amfi efektleri ve PDF testleri.  python testler/test_yenilikler.py"""
import datetime
import os
import re
import sys
import tempfile
import time
import zlib

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))

import pasaj as P  # noqa: E402
from motor import alistirma as A, iceaktar as I, plan, ton  # noqa: E402
from motor.amfi import HAZIR_TONLAR, VARSAYILAN, Amfi  # noqa: E402
from motor.calar import Calar  # noqa: E402
from motor.dosya import ses_yaz  # noqa: E402
from motor.hakem import Hakem  # noqa: E402
from motor.pdf import tab_pdf  # noqa: E402
from motor.tabses import tab_sesi  # noqa: E402

SR, BLOK = 48000, 256
BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def ac(parcalar):
    d = tempfile.mkdtemp()
    c = Calar(SR)
    c.yukle("s", {ad: ses_yaz(os.path.join(d, ad), x.astype(np.float32), SR) for ad, x in parcalar.items()})
    while c.yukleniyor:
        time.sleep(0.01)
    return c


def dinle(c, sure):
    ses = []
    for _ in range(int(sure * SR / BLOK)):
        for _ in range(400):
            if c._kuyruk_ornek >= 4 * BLOK or not c.caliyor or c._son_uretildi:
                break
            time.sleep(0.0005)
        ses.append(c.oku(BLOK)[:, 0].copy())
    return np.concatenate(ses)


def tepe_hz(y, lo, hi):
    S = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    f = np.fft.rfftfreq(len(y), 1 / SR)
    m = (f > lo) & (f < hi)
    return float(f[m][np.argmax(S[m])])


def test_ton_kaydirma():
    print("Ton kaydirma ve net davul:")
    t = np.arange(SR * 6) / SR
    ses = lambda f: np.stack([0.3 * np.sin(2 * np.pi * f * t)] * 2, 1)  # noqa: E731
    c = ac({"guitar": ses(220), "drums": ses(1000)})
    for hiz, yarim in ((1.0, 2), (0.5, -3), (0.75, 1)):
        c.ayarla({"hiz": hiz, "ton": yarim})
        c.git(1.0)
        c.oynat(True)
        p0 = c.calan_konum
        y = dinle(c, 1.2)
        ilerleme = (c.calan_konum - p0) / SR / 1.2
        y = y[SR // 5:]
        g, d = tepe_hz(y, 100, 500), tepe_hz(y, 700, 1400)
        kontrol(abs(g / (220 * 2 ** (yarim / 12)) - 1) < 0.004 and abs(d - 1000) < 5 and abs(ilerleme - hiz) < 0.02,
                f"hiz %{hiz * 100:.0f}, {yarim:+d} yarim ses: gitar {g:.1f} Hz, davul {d:.0f} Hz (ayni), ilerleme {ilerleme:.2f}")
    c.kapat()
    r = np.random.default_rng(0)
    n = int(0.12 * SR)
    vurus = np.zeros(SR * 5)
    for k in range(8):
        b = int((0.4 + 0.5 * k) * SR)
        vurus[b:b + n] += r.normal(0, 0.4, n) * np.exp(-np.arange(n) / SR * 45)
    onceki = {}
    for ad in ("drums", "other"):                       # ayni ses: davul koluyla ve normal kolla
        c = ac({ad: np.stack([vurus, vurus], 1)})
        c.ayarla({"hiz": 0.5})
        c.oynat(True)
        y = np.abs(dinle(c, 7.0))
        oran = []
        for k in range(1, 6):
            i = int((0.4 + 0.5 * k) / 0.5 * SR)
            e = y[i - int(0.06 * SR):i + int(0.12 * SR)] ** 2
            oran.append(e[:int(0.05 * SR)].sum() / e.sum())
        onceki[ad] = 100 * float(np.mean(oran))
        c.kapat()
    kontrol(onceki["drums"] < 0.6 and onceki["other"] > 3 * onceki["drums"],
            f"%50 hizda davul vurusundan once sizan ses %{onceki['drums']:.2f} (eski yontemle %{onceki['other']:.1f})")
    h = Hakem()
    h.ton = 2
    h.hedef_yukle([{"id": i, "t": 1.0 + i, "midi": 45} for i in range(4)], "s")
    h.ayarla(acik=True, mod="akis")
    for k in range(700):
        s = k * 0.01
        h.konum(s, True, 1.0)
        if k in (100, 200, 300, 400):
            h.vurus(s)
        h.kare(s, 47 if s >= 1 else None, -20.0)
    d = h.durum()
    kontrol(d["isabet"] == 4 and d["yeni"][0]["beklenen"] == [47], f"sarki +2 kaydirilinca puanlama da kayiyor ({d['isabet']}/4)")


def test_ton_bulma():
    print("Ton ve akort bulma:")
    def notalar(kokler, kay):
        n, t = [], 0.0
        for i in range(48):
            k = kokler[i % len(kokler)] + kay
            n += [{"t": t, "sure": 0.3, "midi": m, "guven": 0.8} for m in (k, k + 7, k + 12)]
            t += 0.3
        return n
    for ad, kokler, kay, akort in (("Mi minör", [40, 43, 45, 47], 0, "standart"), ("Re# minör", [40, 43, 45, 47], -1, "yarim_asagi"),
                                   ("Re minör", [38, 41, 43, 45], 0, "drop_d")):
        n = notalar(kokler, kay)
        a, k = ton.anahtar_bul(n), ton.akort_tahmin(n)
        kontrol(a["ad"].startswith(ad) and k["akort"] == akort, f"{a['ad']}, akort: {k['akort']}")
    t = np.arange(22050 * 12) / 22050
    x = sum(0.2 * np.sin(2 * np.pi * 220 * h * 2 ** (30 / 1200) * t) for h in (1, 2, 4)).astype(np.float32)
    cent, _ = ton.frekans_kaymasi(x)
    kontrol(abs(cent - 30) < 3, f"30 cent tiz kayit {cent:+.0f} cent olarak olculdu")


def test_alistirma():
    print("Alistirmalar:")
    hata = []
    for gam, (_, adimlar) in A.GAMLAR.items():
        for kok in range(12):
            for kutu in range(1, len(adimlar) + 1):
                y = A._gam_yerlesimi(gam, kok, kutu)
                m, p = [A._acik(t) + q for t, q in y], [q for _, q in y]
                gam_ici = [q for q in range(m[0], m[-1] + 1) if (q - kok) % 12 in adimlar]
                if m != gam_ici or min(p) < 0 or max(p) - min(p) > 5:
                    hata.append((gam, kok, kutu))
    kontrol(not hata, f"5 gam x 12 ton, butun pozisyonlar eksiksiz ve elde calinabilir {hata[:2]}")
    sorun = []
    for k in A.KATALOG:
        u = A.olustur(k["id"], {}, k["hedef"])
        b = u["belge"]
        a, son = u["dongu"]
        if not (b["notalar"] and all(n["midi"] == A._acik(n["tel"]) + n["perde"] for n in b["notalar"])
                and all(a - 0.01 <= n["t"] < son for n in b["notalar"]) and all(np.abs(x).max() <= 1.2 for x in u["parcalar"].values())):
            sorun.append(k["id"])
    kontrol(not sorun, f"{len(A.KATALOG)} alistirmanin tabi, sesi ve dongusu tutarli {sorun}")


def test_plan():
    print("Gunluk calisma:")
    gun, bpm = datetime.date(2026, 12, 24), lambda k, v: v
    belge = A.olustur("punk", {}, 120)["belge"]
    olculer = {"3": {"d": 10, "h": 6}, "4": {"d": 10, "h": 5}, "7": {"d": 9, "h": 4}, "1": {"d": 9, "h": 0}}
    p = plan.olustur(gun, 15, 1, {"id": "x", "ad": "Sarki", "belge": belge, "olculer": olculer}, bpm)
    zor = [x for x in p["adimlar"] if x["tur"] == "dongu"]
    toplam = sum(x["sn"] for x in p["adimlar"])
    kontrol([x["ad"] for x in zor][:1] == ["Sarki: ölçü 4-5"] and p["adimlar"][-1]["tur"] == "sarki" and abs(toplam - 900) <= 60,
            f"en cok hata yapilan yer basta: {[x['ad'] for x in zor]}, toplam {toplam / 60:.1f} dk")
    hepsi = {x["alistirma"]["id"] for g in range(30) for x in plan.olustur(gun + datetime.timedelta(g), 15, 1, None, bpm)["adimlar"]}
    kolay = {k["id"] for k in A.KATALOG if k["seviye"] == 1}
    kontrol(hepsi == kolay, f"sarki yokken yalnizca baslangic alistirmalari donuyor ({len(hepsi)} cesit)")


def test_teknikler():
    print("Teknikler:")
    try:
        import guitarpro as gp
        from guitarpro import models as M
    except ImportError:
        print("  ATLANDI (PyGuitarPro yok)")
    else:
        s = gp.Song()
        ses = s.tracks[0].measures[0].voices[0]
        for tel, perde, e in ((3, 5, {"hammer": True}), (3, 7, {"hammer": True}), (3, 5, {}), (3, 7, {"bend": M.BendEffect(M.BendType.bend, 100, [M.BendPoint(0, 0), M.BendPoint(6, 4)])}),
                              (2, 5, {"slides": [M.SlideType.shiftSlideTo]}), (2, 8, {"vibrato": True}), (6, 0, {"palmMute": True}), (6, 3, {})):
            v = M.Beat(ses, duration=M.Duration(8), status=M.BeatStatus.normal)
            n = M.Note(v, value=perde, string=tel, type=M.NoteType.normal)
            for k, d in e.items():
                setattr(n.effect, k, d)
            v.notes.append(n)
            ses.beats.append(v)
        yol = os.path.join(tempfile.mkdtemp(), "t.gp5")
        gp.write(s, yol)
        tk = [o.get("tk") for o in I.oku(yol)["parcalar"][0]["olaylar"]]
        kontrol(tk == [None, {"h": 1}, {"p": 1}, {"b": 2.0}, {"s": 1}, {"v": 1}, {"m": 1}, None], f"Guitar Pro dosyasindan okundu: {tk}")
    N = [{"id": 1, "t": 1.0, "midi": 57, "tel": 3, "perde": 2}, {"id": 2, "t": 1.5, "midi": 59, "tel": 3, "perde": 4, "tk": {"h": 1}},
         {"id": 3, "t": 2.5, "midi": 62, "tel": 3, "perde": 7, "tk": {"b": 2}}]
    h = Hakem()
    h.hedef_yukle(N, "s")
    h.ayarla(acik=True, mod="akis")
    for k in range(400):
        t = k * 0.01
        h.konum(t, True, 1.0)
        if k in (100, 250):                              # cekicte pena vurusu yok
            h.vurus(t)
        h.kare(t, None if t < 1 else 57 if t < 1.5 else 59 if t < 2.5 else min(64, 62 + int((t - 2.5) / 0.03)), -20.0)
    d = h.durum()
    kontrol(d["isabet"] == 3, f"vurussuz cekic ve yukselen bend dogru sayiliyor ({d['isabet']}/3)")
    ses = tab_sesi([{"t": 0, "sure": 1.0, "midi": 57, "tk": {"b": 2}}], SR, SR)[:, 0]
    kontrol(abs(tepe_hz(ses[SR // 2:], 150, 400) / 246.9 - 1) < 0.02, "tab sesinde bend tam ses yukseliyor")


def test_amfi():
    print("Amfi:")
    x = P.pasaj(P.riff(), SR)[0]
    x = x / np.abs(x).max() * 0.4
    seviye, yavas = {}, 0.0
    for ad, t in HAZIR_TONLAR.items():
        a = Amfi(SR)
        a.ayarla({**VARSAYILAN, **t})
        t0 = time.perf_counter()
        y = np.vstack([a.isle_stereo(x[i:i + BLOK]) for i in range(0, len(x) - BLOK, BLOK)])
        yavas = max(yavas, (time.perf_counter() - t0) / (len(y) / SR))
        seviye[ad] = 20 * np.log10(np.sqrt((y ** 2).mean()))
        if not np.isfinite(y).all() or np.abs(y).max() > 1.2:
            seviye[ad] = 99
    kontrol(max(seviye.values()) < -10 and max(seviye.values()) - min(seviye.values()) < 12, f"{len(seviye)} hazir ton, ses siddetleri yakin ({min(seviye.values()):.0f}..{max(seviye.values()):.0f} dB)")
    kontrol(yavas < 0.5, f"en agir ton, sesin suresinin %{yavas * 100:.0f} kadarinda isleniyor")

    def cal(blok):
        a = Amfi(SR)
        a.ayarla({**VARSAYILAN, **HAZIR_TONLAR["Solo"], "koro": 0.4, "kapi_acik": False})
        return np.vstack([a.isle_stereo(x[i:i + blok]) for i in range(0, 48000, blok)])[:47000]
    kontrol(np.abs(cal(96) - cal(1024)).max() < 1e-9, "tampon boyu sesi degistirmiyor")
    a = Amfi(SR, tempfile.mkdtemp())
    a.ayarla({"kabin": "dosya:olmayan.wav", "yanki": 0.5, "yanki_tur": "salon"})
    kontrol(a.ayar["kabin"] == "4x12", "silinmis kabin dosyasi yerine hazir kabin kullaniliyor")


def test_pdf():
    print("PDF:")
    b = A.olustur("legato", {}, 90)["belge"]
    v = tab_pdf(b, "Çekiç ve çekme", "Öğün Işığı")
    metin = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", v, re.S))
    kontrol(v.startswith(b"%PDF-1.4") and v.rstrip().endswith(b"%%EOF") and metin.count(b"Tj") > len(b["notalar"]), f"gecerli PDF ({len(v) // 1024 + 1} KB)")
    kontrol(len(tab_pdf(b, "x", a=5, b=9)) < len(v), "yalnizca A-B arasi yazilabiliyor")
    try:
        tab_pdf(b, "x", a=0, b=0.5)
        kontrol(False, "bos aralik hata vermeliydi")
    except ValueError as e:
        kontrol("nota" in str(e), "bos aralikta anlasilir hata")


def test_guncelleme():
    print("Uygulama ici guncelleme:")
    import functools
    import hashlib
    import http.server
    import json
    import threading
    import zipfile
    from motor import guncelle
    site, kok = tempfile.mkdtemp(), tempfile.mkdtemp()

    class Sessiz(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Sessiz, directory=site))
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    adres = f"http://127.0.0.1:{sunucu.server_port}/"

    def yayinla(surum, dosyalar, bozuk=False):
        with zipfile.ZipFile(os.path.join(site, "G.zip"), "w") as z:
            for ad, icerik in dosyalar.items():
                z.writestr("GitarKocu/" + ad, icerik)
        with open(os.path.join(site, "G.zip"), "rb") as f:
            ozet = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(site, "surum.json"), "w", encoding="utf-8") as f:
            json.dump({"surum": surum, "zip": "G.zip", "sha256": "0" * 64 if bozuk else ozet, "notlar": []}, f)

    def oku(ad):
        with open(os.path.join(kok, ad), encoding="utf-8") as f:
            return f.read()
    os.makedirs(os.path.join(kok, "motor"))
    for ad, m in (("app.py", "x = 1"), ("motor/a.py", "y = 1"), ("ayarlar.json", "benim")):
        with open(os.path.join(kok, ad), "w", encoding="utf-8") as f:
            f.write(m)
    yayinla("2020.1.1", {"app.py": "x = 2"})
    kontrol(not guncelle.kontrol(adres)["var"], "eski surum yeni sayilmiyor")
    yayinla("2099.1.1", {"app.py": "x = 2", "motor/a.py": "y = 2", "motor/yeni.py": "z = 1"})
    guncelle.kur(kok, adres)
    kontrol(guncelle.kontrol(adres)["var"] and oku("app.py") == "x = 2" and oku("motor/yeni.py") == "z = 1" and oku("ayarlar.json") == "benim"
            and oku("onceki_surum/app.py") == "x = 1", "yeni surum kuruldu, ayarlara dokunulmadi, eskisi yedeklendi")
    for aciklama, dosyalar, bozuk in (("bozuk indirme", {"app.py": "x = 3"}, True), ("hatali kod", {"app.py": "x = 3", "motor/a.py": "def ("}, False),
                                      ("ayar ezen paket", {"app.py": "x = 3", "ayarlar.json": "kotu"}, False), ("klasor disina yazan paket", {"app.py": "x = 3", "../kotu.py": "1"}, False)):
        yayinla("2099.1.2", dosyalar, bozuk)
        try:
            guncelle.kur(kok, adres)
            kontrol(False, aciklama + " reddedilmeliydi")
        except (ValueError, SyntaxError):
            kontrol(oku("app.py") == "x = 2" and oku("ayarlar.json") == "benim", aciklama + " kurulmadi, uygulama bozulmadi")
    sunucu.shutdown()


if __name__ == "__main__":
    test_ton_kaydirma()
    test_ton_bulma()
    test_alistirma()
    test_plan()
    test_teknikler()
    test_amfi()
    test_pdf()
    test_guncelleme()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
